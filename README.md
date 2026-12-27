# SiteLink Audit

A small, dependency-free Python tool that inspects exported static HTML sites for broken local links and possible affiliate disclosure issues. It operates **offline**, never opens outbound URLs, and never sends data anywhere. It is intended for independent website publishers and maintainers who want a quick pre-publish check without creating artificial affiliate clicks.

## Quick start

Requires Python 3.10 or newer. Download the project, then run from its directory:

```sh
python sitelink_audit.py examples
python sitelink_audit.py /path/to/exported-site --affiliate-host example.com --json --fail-on-findings
```

On Windows, use `py` instead of `python` if required. To run tests:

```sh
python -m unittest discover -s tests -v
```

## What it checks
- Missing internal files, directory index pages, and missing HTML fragment anchors.
- Empty, malformed HTTP link destinations.
- Potential affiliate links identified by common tracking parameter names, configured affiliate hosts, or existing sponsored tags.
- Missing `rel=sponsored` on possible affiliate links and lack of common English or Spanish disclosure wording. Reports omit URLs and query strings to avoid leaking tracking IDs into build logs.
- JSON output for continuous integration, with optional failure exit code 1; exit 2 when no HTML pages are scanned.

## Limits and safety

This is a static HTML linter, not a legal compliance certification or a network availability tester. External destinations and redirects are never fetched or verified. Server routing, JavaScript-generated links, personalization, non-UTF-8 documents, and base URL resolution are not fully supported. English and Spanish disclosure detection is heuristic, not comprehensive for all languages: review false positives/negatives and disclosure placement manually. A present disclosure phrase is not proof of legal compliance. Only audit a directory you are authorized to inspect. The tool avoids following symlinked HTML or reading outside the selected root.

## Contributing

Ideas and bug reports are welcome. Include a small synthetic HTML example and expected behavior. Do not share actual affiliate tracking IDs, personal data, access tokens, or proprietary source files. Add regression tests for bug fixes and keep the tool dependency-free unless there is a compelling reason.

## Status

Version 0.1.0, initial preview. No adoption or production usage is claimed.

## License

[MIT](LICENSE).
