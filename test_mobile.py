import json
import tempfile
import unittest
from pathlib import Path
import mobile


class MobileTests(unittest.TestCase):
    def test_mobile(self):
        for month, hour in (("01", "13:00"), ("07", "14:00")):
            stamp = f"2026-{month}-01T12:00:00+00:00"
            q = dict(date=stamp[:10], session="pm", verified_at=stamp, buy="1.00",
                     sell="2.00", sell_processed="3.00")
            data = dict(quote=q, ok=True, checked_at=stamp)
            html = mobile.render(data)
            for value in (hour, "Kurse geprüft", "Nachmittag", "Ankauf: 1,00 €/g", "Aktualisieren"):
                self.assertIn(value, html)
            self.assertNotIn("<script", html)
            data["ok"] = False
            self.assertIn("fehlgeschlagen", mobile.render(data))
            self.assertNotIn("Kurse geprüft", mobile.render(data))
            data["quote"] = None
            self.assertIn("Keine bestätigten", mobile.render(data))

    def test_icons(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "gold.json").write_text(json.dumps(dict(
                quote=None, ok=False, checked_at="2026-12-16T12:00:00Z")))
            mobile.build(folder)
            html = (folder / "index.html").read_text("utf8")
            self.assertIn('rel="apple-touch-icon" sizes="180x180" href="goldpreise-180.png"', html)
            self.assertIn('rel="manifest" href="manifest.json?v=2"', html)
            self.assertIn('name="apple-mobile-web-app-title" content="Goldpreise"', html)
            apple = (folder / "apple-touch-icon.png").read_bytes()
            self.assertEqual(html, (folder / "goldpreise.html").read_text("utf8"))
            self.assertIn("<title>Goldpreise</title>", html)
            self.assertEqual(apple, (folder / "goldpreise-180.png").read_bytes())
            self.assertEqual(apple, (folder / "gold-180.png").read_bytes())
            self.assertEqual(apple[16:24], (180).to_bytes(4, "big") * 2)
            manifest = json.loads((folder / "manifest.json").read_text("utf8"))
            self.assertEqual(manifest["name"], "Goldpreise")
            self.assertEqual(manifest["short_name"], "Goldpreise")
            self.assertEqual([i["sizes"] for i in manifest["icons"]], ["192x192", "512x512"])
            for icon in manifest["icons"]:
                raw = (folder / icon["src"]).read_bytes()
                self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(icon["sizes"], "x".join(str(int.from_bytes(raw[i:i+4], "big")) for i in (16,20)))
