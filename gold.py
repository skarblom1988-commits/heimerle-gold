"""Heimerle + Meule gold quotes. Python 3.11+."""
from http.client import HTTPException
import html
import json
import os
import sys
import tempfile
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler, Request

URL = "https://hmpm-precious-metal-prices.hm-pm.com/public/pm-prices?range=1W&metals=Au"
KEYS = ("buy", "sell", "sell_processed")
LABELS = ("Ankauf", "Verkauf unverarbeitet", "Verkauf verarbeitet")
SESSIONS = {"am": "Vormittag", "pm": "Nachmittag"}


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Weiterleitung abgelehnt")


def fetch():
    with build_opener(DirectOnly).open(Request(URL, headers={"User-Agent": "GoldQuotes/1.0", "Accept": "application/json"}), timeout=20) as response:
        if response.status != 200:
            raise ValueError("HTTP-Status")
        return json.loads(response.read(1000000), parse_float=Decimal)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def iso(value):
    require(date.fromisoformat(value).isoformat() == value, "Datum")
    return value


def validate(q):
    require((q["currency"], q["metal"], q["unit"]) == ("EUR", "Au", "g"),
            "Währung, Metall oder Einheit")
    iso(q["date"])
    require(q["session"] in SESSIONS, "Tageszeit")
    prices = []
    for key in KEYS:
        value = q[key]
        require(type(value) in (int, Decimal), key)
        p = Decimal(value)
        require(p.is_finite() and p > 0 and p.as_tuple().exponent >= -2, key)
        prices.append(p)
    require(prices == sorted(prices), "Unplausible Preisfolge")
    return q


def select(data):
    gold, = [m for m in data["metals"] if m["code"] == "Au"]
    candidates = {}
    seen = set()
    for day in data["days"]:
        d = iso(day["date"])
        require(d not in seen, "Doppeltes Datum")
        seen.add(d)
        for session in SESSIONS:
            block = day.get(session)
            if block is not None and block.get("Au") is not None:
                candidates[d, session] = block["Au"]
    require(candidates, "Keine Goldkurse")
    d, session = max(candidates)
    prices = candidates[d, session]
    return validate(dict(date=d, session=session, currency=data["currency"],
                         metal="Au", unit=gold["unit"],
                         **{k: prices[k] for k in KEYS}))


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n"


def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                                     encoding="utf-8") as f:
        tmp = Path(f.name)
        try:
            f.write(content)
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def publish(root, q, ok, checked):
    lines = ["Heimerle + Meule – Gold"]
    if not ok:
        lines.append("Aktualisierung fehlgeschlagen. " + (
            "Letzter bestätigter Stand folgt." if q else "Keine bestätigten Kurse verfügbar."))
    if q:
        day = date.fromisoformat(q["date"]).strftime("%d.%m.%Y")
        lines.append(f"Stand: {day}, {SESSIONS[q['session']]}")
        for label, key in zip(LABELS, KEYS):
            amount = format(Decimal(q[key]), ".2f").replace(".", ",")
            lines.append(f"{label}: {amount} €/g")
    plain = "\n\n".join(lines) + "\n"
    page = ('<!doctype html><html lang="de"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Heimerle + Meule – Gold</title>'
            '<style>body{font:1.15rem/1.6 system-ui;margin:9vh auto;padding:1rem;'
            'max-width:36rem;color:#203530}h1{border-bottom:3px solid #ba913b}'
            'a{color:#246554}</style><main><h1>' + lines[0] + '</h1>'
            + ''.join('<p>' + html.escape(line) + '</p>' for line in lines[1:])
            + '<a href="gold.txt">TXT</a> · <a href="gold.json">JSON</a></main></html>')
    public = root / "public"
    atomic(public / "gold.json", encode(dict(ok=ok, checked_at=checked, source=URL, quote=q)))
    atomic(public / "gold.txt", plain)
    atomic(public / "index.html", page)
    return plain


ERRORS = (HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError)


def update(root, loader=fetch):
    cache = root / "state" / "last.json"
    old = None
    try:
        saved = json.loads(cache.read_text(encoding="utf-8"))
        for k in KEYS:
            require(isinstance(saved[k], str), k)
            saved[k] = Decimal(saved[k])
        old = validate({k: saved[k] for k in (*KEYS, "date", "session", "currency", "metal", "unit", "verified_at")})
    except FileNotFoundError:
        pass
    except ERRORS as exc:
        print("Cache:", exc, file=sys.stderr)
    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        q = select(loader())
        if old:
            require((q["date"], q["session"]) >= (old["date"], old["session"]),
                    "Älterer Kurs")
        q.update({k: format(q[k], ".2f") for k in KEYS}, verified_at=checked)
        atomic(cache, encode(q))
        ok = True
    except ERRORS as exc:
        print("API/Validierung:", exc, file=sys.stderr)
        q, ok = old, False
        if q:
            q.update({k: format(q[k], ".2f") for k in KEYS})
    return ok, publish(root, q, ok, checked)


if __name__ == "__main__":
    success, result = update(Path(__file__).resolve().parent)
    sys.stdout.buffer.write(result.encode("utf-8"))
    sys.exit(0 if success else 1)


