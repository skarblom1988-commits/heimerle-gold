"""One-day audit of the two scheduled Gold runs. No external dependencies."""
import json
import os
import shutil
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import gold

TZ = ZoneInfo("Europe/Berlin")
DAY = "2026-12-17"
REPORT = "report-2026-12-17.html"
REPO = "skarblom1988-commits/heimerle-gold"
GH = "https://api.github.com/repos/" + REPO + "/actions/"
SITE = "https://skarblom1988-commits.github.io/heimerle-gold/"
SLOTS = {"0 8 * * *": ("08:00", "am"), "0 15 * * *": ("15:00", "pm")}
PUBLIC = Path("public")
STATE = Path("state")
ARCHIVE = STATE / "site"
FILES = ("index.html", "gold.txt", "gold.json")


def read(url):
    headers = {"User-Agent": "GoldAudit/1.0"}
    if url.startswith(GH) and os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urlopen(Request(url, headers=headers), timeout=15) as response:
        return response.read().decode("utf-8")


def local(value):
    return datetime.fromisoformat(value).astimezone(TZ)


def same(q, ref):
    return (all(q[k] == ref[k] for k in ("date", "session", "currency", "unit", "metal"))
            and all(Decimal(q[k]) == ref[k] for k in gold.KEYS))


def money(v):
    return format(Decimal(v), ".2f").replace(".", ",")


def page(body):
    return """<!doctype html><html lang="uk"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Перевірка Gold · 17.12.2026</title>
<style>body{margin:5vh auto;padding:0 1rem;max-width:46rem;color:#173b35;font:17px/1.55 system-ui}
h1{font-size:1.75rem;border-bottom:3px solid #bd923d}h2{font-size:1.2rem;margin-top:2rem}
a{color:#176458}table{width:100%;border-collapse:collapse}td,th{padding:.45rem;text-align:right;border-bottom:1px solid #ddd}
td:first-child,th:first-child{text-align:left}strong{background:#f8eed3;padding:.25rem}</style>
<main><header>HEIMERLE + MEULE · GOLD</header><h1>Перевірка за 17 грудня 2026</h1>""" + body + (
        '<hr><a href="./">Котирування</a> · <a href="' + escape(gold.URL) +
        '">Офіційний API</a> · <a href="https://github.com/' + REPO +
        '/actions/workflows/gold.yml">Журнал GitHub Actions</a></main></html>')


def audit(now, get=read, fetch=gold.fetch):
    parts = ["<p>Перевірено " + now.strftime("%d.%m.%Y о %H:%M") + " за Берліном.</p>"]
    passed = True
    try:
        data = fetch()
        latest = gold.select(data)
    except Exception as exc:
        print("API", type(exc).__name__)
        data = latest = None
        parts.append("<p>Не вдалося перевірити офіційний API.</p>")
        passed = False
    try:
        runs = json.loads(get(GH + "workflows/gold.yml/runs?event=schedule&per_page=100"))["workflow_runs"]
    except Exception as exc:
        print("Actions", type(exc).__name__)
        runs = None
    for cron, (hour, session) in SLOTS.items():
        parts.append("<h2>" + hour + " · " + ("Ранковий" if session == "am" else "Післяобідній") + " запуск</h2>")
        try:
            if runs is None:
                raise ValueError("Actions")
            run = next((r for r in runs if r["event"] == "schedule" and
                        r["display_title"] == "Gold | " + cron and
                        local(r["created_at"]).date().isoformat() == DAY), None)
            if not run:
                parts.append("<p>Запланованого запуску ще не знайдено.</p>")
                passed = False
                continue
            rid = str(int(run["id"]))
            status = run["conclusion"] or run["status"]
            parts.append(f'<p><a href="https://github.com/{REPO}/actions/runs/{rid}">Запуск №{rid}</a> · ' +
                         local(run["run_started_at"] or run["created_at"]).strftime("%H:%M:%S") +
                         " · " + escape(status) + "</p>")
            jobs = json.loads(get(GH + "runs/" + rid + "/jobs"))["jobs"]
            for name in ("build", "deploy"):
                result = next((j["conclusion"] or j["status"] for j in jobs if j["name"] == name), "немає даних")
                parts.append(f"{name} — {escape(result)}<br>")
                passed &= result == "success"
            passed &= status == "success"
            saved = json.loads((STATE / (rid + ".json")).read_text("utf8"))
            q = saved["quote"]
            if not saved["ok"] or not q:
                raise ValueError("unverified")
            parts.append("<p>Опублікована в наборі даних сесія: " + escape(q["date"] + " " + q["session"].upper()) + "</p>")
            day = next(d for d in data["days"] if d["date"] == DAY)
            ref = gold.select(dict(data, days=[{"date": DAY, session: day[session]}]))
            match = same(q, ref) and local(saved["checked_at"]).date().isoformat() == DAY
            passed &= match
            parts.append("<p>" + ("Збіг із відповідною сесією API." if match else
                         "Розбіжність дати, сесії або цін. На час запуску нові ціни могли ще не вийти.") + "</p>")
            parts.append("<table><tr><th>EUR/g</th><th>Запуск</th><th>API</th></tr>")
            for k, label in zip(gold.KEYS, gold.LABELS):
                parts.append(f"<tr><td>{label}</td><td>{money(q[k])}</td><td>{money(ref[k])}</td></tr>")
            parts.append("</table>")
        except Exception as exc:
            print(hour, type(exc).__name__)
            parts.append("<p>Бракує даних для повної перевірки запуску або відповідної сесії API.</p>")
            passed = False
    parts.append("<h2>Публічна сторінка та остання сесія API</h2>")
    try:
        live = {f: get(SITE + f + "?audit=" + str(int(now.timestamp()))) for f in FILES}
        meta = json.loads(live["gold.json"])
        q = meta["quote"]
        checked = local(meta["checked_at"])
        verified = local(q["verified_at"])
        parts.append("<p>Спроба " + checked.strftime("%d.%m %H:%M:%S") + " · підтверджено " +
                     verified.strftime("%d.%m %H:%M:%S") + " · " + escape(q["date"] + " " + q["session"].upper()) + "</p>")
        ok = (meta["ok"] is True and same(q, latest) and q["date"] == DAY and q["session"] == "pm"
              and checked == verified and checked.date() == now.date() and checked.hour >= 15)
        lines = ["Stand: " + datetime.fromisoformat(q["date"]).strftime("%d.%m.%Y") + ", " + gold.SESSIONS[q["session"]]]
        lines += [label + ": " + money(q[k]) + " €/g" for k, label in zip(gold.KEYS, gold.LABELS)]
        for f in FILES[:2]:
            ok &= all(line in live[f] for line in lines) and "fehlgeschlagen" not in live[f]
        parts.append("<p>" + "<br>".join(lines) + "</p>")
        parts.append("<p>" + ("HTML, TXT і JSON збігаються з API." if ok else
                     "Виявлено розбіжність або дані ще не оновлено.") + "</p>")
        passed &= ok
    except Exception as exc:
        print("Pages", type(exc).__name__)
        parts.append("<p>Не вдалося повністю звірити GitHub Pages з API.</p>")
        passed = False
    summary = "Обидва запуски й ціни підтверджено" if passed else "Є розбіжності або непідтверджені дані"
    return page("<strong>" + summary + "</strong>" + "".join(parts)), passed


def main():
    now = datetime.now(TZ)
    cron = os.getenv("SCHEDULE", "")
    today = now.date().isoformat() == DAY
    PUBLIC.mkdir(exist_ok=True)
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    report = STATE / REPORT
    code = 0
    if cron and cron not in SLOTS:
        if not today or now.hour < 15 or (STATE / "audit-complete").exists():
            return 0
        body, passed = audit(now)
        report.write_text(body, encoding="utf8")
        if passed:
            (STATE / "audit-complete").write_text(DAY)
        for f in FILES:
            shutil.copyfile(ARCHIVE / f, PUBLIC / f)
    else:
        ok, text = gold.update(Path("."))
        print(text)
        code = int(not ok)
        for f in FILES:
            shutil.copyfile(PUBLIC / f, ARCHIVE / f)
        if today and cron in SLOTS:
            shutil.copyfile(PUBLIC / "gold.json", STATE / (os.environ["GITHUB_RUN_ID"] + ".json"))
    if report.exists():
        shutil.copyfile(report, PUBLIC / REPORT)
    else:
        (PUBLIC / REPORT).write_text(page("<p>Звіт очікується після 15:30 за Берліном. Перевіримо запуски о 08:00 і 15:00 та звіримо ціни з офіційним API.</p>"), encoding="utf8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
