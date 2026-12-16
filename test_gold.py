import json
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import gold


def sample():
    return dict(currency="EUR", metals=[dict(code="Au", unit="g")], days=[
        dict(date="2026-01-02", am=dict(Au=dict(buy=5, sell=6, sell_processed=7)),
             pm=dict(Au=dict(buy=8, sell=9, sell_processed=10))),
        dict(date="2026-01-01", pm=dict(Au=dict(buy=1, sell=2, sell_processed=3)))])


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = sample()
        self.day = self.data["days"][0]

    def test_latest(self):
        self.assertEqual(gold.select(self.data)["buy"], 8)

    def test_morning(self):
        self.day["pm"] = None
        self.assertEqual(gold.select(self.data)["buy"], 5)

    def test_empty_day(self):
        self.day.update(am={}, pm={"Au": None})
        self.assertEqual(gold.select(self.data)["buy"], 1)

    def test_metadata(self):
        for change in (dict(currency="USD"), dict(metals=[dict(code="Au", unit="kg")]),
                       dict(metals=[]), dict(days=[]), dict(days=[dict(date="bad")])):
            with self.assertRaises(ValueError):
                gold.select(self.data | change)

    def test_invalid_pm(self):
        for key in gold.KEYS:
            for v in (None, True, 0, -1, "9", Decimal("9.001"), Decimal("NaN")):
                data = sample()
                data["days"][0]["pm"]["Au"][key] = v
                with self.assertRaises(ValueError):
                    gold.select(data)

    def test_inversions(self):
        for key in ("buy", "sell"):
            data = sample()
            data["days"][0]["pm"]["Au"][key] = 11
            with self.assertRaises(ValueError):
                gold.select(data)

    def test_failure_without_cache(self):
        ok, text = gold.update(self.root, lambda: {})
        self.assertFalse(ok)
        self.assertIn("Keine bestätigten", text)

    def test_persistence(self):
        ok, text = gold.update(self.root, sample)
        self.assertTrue(ok)
        self.assertIn("8,00 €/g", text)
        cache = self.root / "state/last.json"
        before = cache.read_bytes()
        del self.day["pm"]["Au"]["buy"]
        for loader in (lambda: self.data, lambda: (_ for _ in ()).throw(TimeoutError()),
                       lambda: dict(sample(), days=sample()["days"][1:])):
            ok, text = gold.update(self.root, loader)
            self.assertFalse(ok)
            self.assertIn("02.01.2026, Nachmittag", text)
            self.assertEqual(before, cache.read_bytes())
            public = self.root / "public"
            self.assertFalse(json.loads((public / "gold.json").read_bytes())["ok"])
            self.assertIn("fehlgeschlagen", (public / "index.html").read_text("utf8"))
            self.assertEqual(text, (public / "gold.txt").read_text("utf8"))
