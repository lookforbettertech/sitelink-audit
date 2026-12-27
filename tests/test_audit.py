import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from sitelink_audit import audit

class TestAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def page(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    def codes(self, hosts=None):
        return [f["code"] for f in audit(self.root, hosts)["findings"]]
    def test_valid_internal_links(self):
        self.page("index.html", '<a href="/guide/">Read</a><a href="#x">Jump</a><div id="x"></div>')
        self.page("guide/index.html", '<a href="../index.html#x">Back</a>')
        self.assertEqual(self.codes(), [])
    def test_missing_local_and_anchor(self):
        self.page("index.html", '<a href="missing.html">Missing</a><a href="#missing">Jump</a>')
        self.assertEqual(self.codes(), ["BROKEN_INTERNAL", "MISSING_ANCHOR"])
    def test_sponsored_disclosed(self):
        self.page("index.html", '<p>We may earn a commission.</p><a rel="sponsored noopener" href="https://example.com/?aff_id=test">Try</a>')
        self.assertEqual(self.codes(), [])
        self.assertEqual(audit(self.root)["external_links_not_fetched"], 1)
    def test_spanish_sponsored_disclosed(self):
        self.page("index.html", '<p>Podemos recibir una comisión por compras elegibles.</p><a rel="sponsored" href="https://example.com/?aff_id=test">Ver</a>')
        self.assertEqual(self.codes(), [])
    def test_spanish_link_disclosure(self):
        self.page("index.html", '<p>Algunos enlaces de esta guía son de afiliado.</p><a rel="sponsored" href="https://example.com/?aff_id=test">Ver</a>')
        self.assertEqual(self.codes(), [])
    def test_spanish_hidden_or_missing_disclosure(self):
        self.page("index.html", '<p>Compara los productos.</p><script>Podemos recibir una comisión.</script><a rel="sponsored" href="https://example.com/?aff_id=test">Ver</a>')
        self.assertEqual(self.codes(), ["DISCLOSURE_REVIEW"])
    def test_missing_sponsored_and_disclosure(self):
        self.page("index.html", '<a href="https://example.com/#aff=demo">Try</a><script>Affiliate disclosure</script>')
        self.assertEqual(self.codes(), ["MISSING_SPONSORED", "DISCLOSURE_REVIEW"])
    def test_host_detection(self):
        self.page("index.html", '<a href="https://shop.example.com/product">Try</a>')
        self.assertEqual(self.codes({"example.com"}), ["MISSING_SPONSORED", "DISCLOSURE_REVIEW"])
    def test_host_not_substring(self):
        self.page("index.html", '<a href="https://notexample.com/product">Try</a>')
        self.assertEqual(self.codes({"example.com"}), [])
    def test_query_fragment_and_encoded_path(self):
        self.page("index.html", '<a href="a%20b.html?q=1#part">Go</a>')
        self.page("a b.html", '<a name="part"></a>')
        self.assertEqual(self.codes(), [])
    def test_outside_root(self):
        self.page("index.html", '<a href="../../etc/passwd">No</a>')
        self.assertEqual(self.codes(), ["BROKEN_INTERNAL"])
    def test_unsafe_schemes_ignored_and_malformed_link(self):
        self.page("index.html", '<a href="mailto:hello@example.com">Email</a><a href="https://[bad">Bad</a>')
        self.assertEqual(self.codes(), ["INVALID_URL"])
    def test_base_warning(self):
        self.page("index.html", '<head><base href="https://example.com/"></head><a href="missing">Relative</a>')
        self.assertEqual(self.codes(), ["BASE_UNSUPPORTED"])
    def test_symlink_outside_root(self):
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "secret.html"
            target.write_text("<p>private</p>")
            (self.root / "leak.html").symlink_to(target)
            self.page("index.html", '<a href="leak.html">Leak</a>')
            self.assertEqual(self.codes(), ["BROKEN_INTERNAL"])
            self.assertEqual(audit(self.root)["pages_scanned"], 1)
    def test_cli_json_and_exit(self):
        self.page("index.html", '<a href="missing.html">Missing</a>')
        cli = Path(__file__).resolve().parents[1] / "sitelink_audit.py"
        run = subprocess.run([sys.executable, str(cli), str(self.root), "--json", "--fail-on-findings"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["findings"][0]["code"], "BROKEN_INTERNAL")

if __name__ == "__main__":
    unittest.main()
