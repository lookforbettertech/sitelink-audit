"""Offline static-site link and affiliate disclosure auditor."""
from __future__ import annotations
import argparse
import dataclasses
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

VERSION = "0.1.0"
MARKERS = {"aff", "aff_id", "affiliate", "affiliate_id", "affiliateid", "bta", "referral", "referral_id"}
DISCLOSURE_RE = re.compile(r"\b(?:affiliate (?:links?|disclosure|commission)|(?:earn|receive) (?:an? |a small )?commission|commission (?:on|from) (?:qualifying )?(?:purchases|sales))\b", re.I)
SPANISH_DISCLOSURE_RE = re.compile(r"\b(?:enlaces? (?:de afiliad[oa]s?|afiliad[oa]s?|[^.!?]{0,40}\bson de afiliad[oa]s?)|(?:recibir|ganar|obtener) (?:una |pequeña )?comisi[oó]n)\b", re.I)
SKIP = {"script", "style", "template", "noscript", "head"}

@dataclasses.dataclass
class Link:
    href: str
    rel: set[str]
    line: int

@dataclasses.dataclass
class Finding:
    file: str
    line: int
    code: str
    message: str

class Document(HTMLParser):
    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.links: list[Link] = []
        self.anchors: set[str] = set()
        self.text: list[str] = []
        self.hidden: list[str] = []
        self.base = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and a.get("href"):
            self.base = True
        if tag in SKIP:
            self.hidden.append(tag)
        if self.hidden:
            return
        if a.get("id"):
            self.anchors.add(a["id"])
        if tag == "a" and a.get("name"):
            self.anchors.add(a["name"])
        if tag == "a" and "href" in a:
            self.links.append(Link(a["href"] or "", set((a.get("rel") or "").lower().split()), self.getpos()[0]))

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)

def inside(root: Path, p: Path) -> bool:
    try:
        return p.resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return False

def resolve_local(root: Path, source: Path, path: str) -> Path | None:
    if not path:
        return source
    value = unquote(path)
    if "\\" in value or "\x00" in value:
        return None
    candidate = root / value.lstrip("/") if value.startswith("/") else source.parent / value
    if not inside(root, candidate):
        return None
    candidate = candidate.resolve()
    if candidate.is_dir():
        candidate = candidate / "index.html"
    if not inside(root, candidate):
        return None
    return candidate if candidate.is_file() else None

def audit(root: Path, affiliate_hosts: set[str] | None = None) -> dict:
    root = root.resolve()
    hosts = {h.lower().rstrip(".") for h in (affiliate_hosts or set())}
    pages: dict[Path, Document] = {}
    findings: list[Finding] = []
    def add(p, line, code, message):
        findings.append(Finding(p.relative_to(root).as_posix(), line, code, message))
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in {".html", ".htm"} or p.is_symlink() or not p.is_file() or not inside(root, p):
            continue
        try:
            pages[p.resolve()] = Document(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            add(p, 0, "UNREADABLE_PAGE", type(exc).__name__)
    link_count = affiliate_count = external_count = 0
    for p, doc in pages.items():
        affiliate_lines = []
        if doc.base:
            add(p, 0, "BASE_UNSUPPORTED", "A base URL is present; local link checks are skipped on this page.")
        for link in doc.links:
            link_count += 1
            href = link.href.strip()
            if not href:
                add(p, link.line, "EMPTY_HREF", "Link has no destination.")
                continue
            try:
                u = urlsplit(href)
                hostname = (u.hostname or "").lower().rstrip(".")
            except ValueError:
                add(p, link.line, "INVALID_URL", "Malformed link URL.")
                continue
            if u.scheme.lower() in {"mailto", "tel", "sms", "data", "javascript"}:
                continue
            if u.scheme.lower() not in {"http", "https", ""}:
                continue
            if u.scheme or u.netloc:
                external_count += 1
                if not hostname:
                    add(p, link.line, "INVALID_URL", "HTTP(S) URL is missing a hostname.")
                    continue
                keys = {k.lower() for k, _ in parse_qsl(u.query, keep_blank_values=True)}
                keys |= {k.lower() for k, _ in parse_qsl(u.fragment, keep_blank_values=True)}
                flagged = bool(keys & MARKERS) or "sponsored" in link.rel or any(hostname == h or hostname.endswith("." + h) for h in hosts)
                if flagged:
                    affiliate_count += 1
                    affiliate_lines.append(link.line)
                    if "sponsored" not in link.rel:
                        add(p, link.line, "MISSING_SPONSORED", "Possible affiliate link lacks rel=sponsored.")
                continue
            if doc.base:
                continue
            target = resolve_local(root, p, u.path)
            if target is None:
                add(p, link.line, "BROKEN_INTERNAL", "Local destination is missing or outside the site root.")
                continue
            if u.fragment and target in pages and unquote(u.fragment) not in pages[target].anchors:
                add(p, link.line, "MISSING_ANCHOR", "Fragment does not match an id or named anchor in the destination.")
        visible_text = " ".join(doc.text)
        if affiliate_lines and not (DISCLOSURE_RE.search(visible_text) or SPANISH_DISCLOSURE_RE.search(visible_text)):
            add(p, affiliate_lines[0], "DISCLOSURE_REVIEW", "Possible affiliate links but no common disclosure wording found; review manually.")
    return {"version": VERSION, "pages_scanned": len(pages), "links_scanned": link_count,
            "external_links_not_fetched": external_count, "possible_affiliate_links": affiliate_count,
            "findings": [dataclasses.asdict(f) for f in findings]}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local directory containing exported HTML pages.")
    parser.add_argument("--affiliate-host", action="append", default=[], metavar="HOST", help="Treat links to this host (and subdomains) as possible affiliate links.")
    parser.add_argument("--json", action="store_true", help="Emit JSON for automation.")
    parser.add_argument("--fail-on-findings", action="store_true", help="Exit 1 if review findings exist.")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    if not args.directory.is_dir():
        parser.error("directory must exist")
    result = audit(args.directory, set(args.affiliate_host))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"SiteLink Audit {VERSION} | {result['pages_scanned']} pages | {result['links_scanned']} links | {result['possible_affiliate_links']} possible affiliate links")
        for f in result["findings"]:
            print(f"{f['file']}:{f['line']} [{f['code']}] {f['message']}")
        print(f"{len(result['findings'])} findings; {result['external_links_not_fetched']} external URLs not fetched.")
    if not result["pages_scanned"]:
        return 2
    return int(args.fail_on_findings and bool(result["findings"]))

if __name__ == "__main__":
    sys.exit(main())
