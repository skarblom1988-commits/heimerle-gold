"""Build the German mobile page from the same verified data as the JSON feed."""
import json
import shutil
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo
import gold

SIZES = (180, 192, 512)
CSS = """
*{box-sizing:border-box}
body{margin:0;color:#113c35;background:linear-gradient(#103b35 0 15rem,#f5f4ed 15rem);min-height:100vh;font:1rem/1.45 system-ui,sans-serif}
main{width:min(100%,34rem);margin:auto;padding:clamp(1rem,5vw,2rem)}
header{display:flex;align-items:center;color:white;gap:.9rem;margin:.5rem 0 1.5rem}
img{width:3.75rem;height:auto;border-radius:26%;border:1px solid #ffffff33}
header span{font-size:.87rem;letter-spacing:.045em;color:#ffe09a}
h1{text-wrap:balance;font-size:clamp(1.22rem,5.6vw,1.8rem);line-height:1.15;letter-spacing:-.03em;margin:0}
article{background:white;border-radius:1.4rem;box-shadow:0 6px 26px #18352a10,0 1px 3px #18352a12;padding:clamp(1rem,5vw,1.8rem)}
strong{display:inline-flex;gap:.45rem;align-items:center;background:#e1f6e8;color:#146139;padding:.34rem .72rem;border-radius:2rem;font-size:.86rem}
strong:before{content:"";width:.55rem;height:.55rem;background:#168449;border-radius:100%}
.warn{background:#fff0d5;color:#754208}.warn:before{background:#bf6800}
p{margin:.65rem 0 0}
.stand{font-size:1rem;font-weight:550;margin-bottom:1.1rem}
section{padding:.92rem 0;border-top:1px solid #e4e9e4}
h2{font-size:1rem;font-weight:500;color:#49635c;margin:0}
b{display:block;font-size:clamp(2rem,9vw,2.65rem);letter-spacing:-.04em;font-variant-numeric:tabular-nums;line-height:1.24;overflow-wrap:anywhere}
small{font-size:1.1rem;font-weight:500;letter-spacing:0;color:#536963}
.time{border-top:1px solid #e4e9e4;padding-top:1rem;margin:0;font-size:.9rem;color:#425d55}
time{display:block;font-weight:650}
form{margin:1rem 0 0}
button{border:0;cursor:pointer;width:100%;display:flex;align-items:center;justify-content:center;gap:.6rem;background:#103b35;color:white;border-radius:.9rem;min-height:3.35rem;font:600 1rem system-ui}
button:hover{background:#205349}button:active{background:#092825}
footer{font-size:.86rem;text-align:center;color:#456159;margin:1.1rem 0}
a{color:inherit;text-underline-offset:.2rem;display:inline-block;padding:.8rem .55rem}
:focus-visible{outline:3px solid #c78616;outline-offset:3px}
"""


def render(data):
    q = data["quote"]
    ok = data["ok"] and q
    body = '<strong>Kurse geprüft</strong>' if ok else (
        '<strong class="warn">Aktualisierung fehlgeschlagen</strong><p>' +
        ('Letzte bestätigte Kurse' if q else 'Keine bestätigten Kurse verfügbar.') + '</p>')
    if q:
        date = datetime.fromisoformat(q["date"]).strftime("%d.%m.%Y")
        body += f'<p class="stand">Stand: {date}, {gold.SESSIONS[q["session"]]}</p>'
        for label, key in zip(gold.LABELS, gold.KEYS):
            value = escape(str(q[key]).replace(".", ","))
            body += (f'<section aria-label="{label}: {value} €/g"><h2>{label}</h2>'
                     f'<b>{value} <small>€/g</small></b></section>')
        stamp = datetime.fromisoformat(q["verified_at"]).astimezone(ZoneInfo("Europe/Berlin"))
        body += ('<p class="time">Letzte erfolgreiche Prüfung'
                 f'<time datetime="{stamp.isoformat()}">{stamp:%d.%m.%Y, %H:%M} Uhr · Berlin</time></p>')
    token = int(datetime.fromisoformat(data["checked_at"]).timestamp())
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Goldpreise</title>
<meta name="theme-color" content="#103b35">
<meta name="apple-mobile-web-app-title" content="Goldpreise">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="apple-touch-icon" sizes="180x180" href="goldpreise-180.png">
<link rel="icon" type="image/png" sizes="192x192" href="gold-192.png">
<link rel="manifest" href="manifest.json?v=2">
<style>{CSS}</style></head>
<body><main><header><img src="gold-180.png" width="60" height="60" alt="">
<div><span>Heimerle + Meule</span><h1>Goldpreise für Wolfgang Becker</h1></div></header>
<article>{body}
<form action="./" method="get"><input type="hidden" name="stand" value="{token}">
<button type="submit"><svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 4v6h-6M21 10a9 9 0 1 0-2 8"/></svg>Aktualisieren</button></form>
</article><footer>Planmäßige Prüfung um 08:00 und 15:00 Uhr<br>Berliner Zeit<br>
<a href="{escape(gold.URL)}">Datenquelle</a> · <a href="gold.txt">Text</a> · <a href="gold.json">JSON</a>
</footer></main></body></html>"""


def build(folder):
    data = json.loads((folder / "gold.json").read_text("utf8"))
    icons = []
    for n in SIZES:
        name = f"gold-{n}.png"
        shutil.copyfile(Path(__file__).with_name(name), folder / name)
        if n == 180:
            shutil.copyfile(folder / name, folder / "apple-touch-icon.png")
            shutil.copyfile(folder / name, folder / "goldpreise-180.png")
            continue
        icons.append(dict(src=name, sizes=f"{n}x{n}", type="image/png"))
    manifest = dict(name="Goldpreise", short_name="Goldpreise",
                    lang="de", start_url="./", scope="./", display="standalone",
                    background_color="#103b35", theme_color="#103b35", icons=icons)
    gold.atomic(folder / "manifest.json", gold.encode(manifest))
    page = render(data)
    for filename in ("index.html", "goldpreise.html"):
        gold.atomic(folder / filename, page)


if __name__ == "__main__":
    build(Path("public"))
