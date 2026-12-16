import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import audit
import gold


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        state = patch.object(audit, "STATE", self.root)
        state.start()
        self.addCleanup(state.stop)
        self.now = datetime(2026, 12, 17, 15, 30, tzinfo=audit.TZ)
        self.runs = []
        day = {"date": audit.DAY}
        self.data = dict(currency="EUR", metals=[dict(code="Au", unit="g")], days=[day])
        for i, (cron, (hour, session)) in enumerate(audit.SLOTS.items()):
            stamp = audit.DAY + "T" + hour + ":10+01:00"
            day[session] = dict(Au=dict(buy=100+i, sell=110+i, sell_processed=120+i))
            self.runs.append(dict(event="schedule", id=i, display_title="Gold | " + cron,
                                  created_at=stamp, run_started_at=stamp, conclusion="success"))
            q = gold.select(self.data)
            q.update(verified_at=stamp)
            gold.publish(self.root, q, True, stamp)
            (self.root / f"{i}.json").write_bytes((self.root / "public/gold.json").read_bytes())

    def get(self, url):
        if url.startswith(audit.SITE):
            return (self.root / "public" / url.split("?")[0].split("/")[-1]).read_text("utf8")
        if url.endswith("/jobs"):
            return json.dumps(dict(jobs=[dict(name=n, conclusion="success") for n in ("build", "deploy")]))
        return json.dumps(dict(workflow_runs=self.runs))

    def check_report(self):
        return audit.audit(self.now, self.get, lambda: self.data)[1]

    def test_success(self):
        self.assertTrue(self.check_report())

    def test_manual_not_scheduled(self):
        self.runs[-1]["event"] = "workflow_dispatch"
        self.assertFalse(self.check_report())

    def test_price_changed(self):
        self.data["days"][0]["am"]["Au"]["buy"] = 99
        self.assertFalse(self.check_report())

    def test_failed(self):
        self.runs[0]["conclusion"] = "failure"
        self.assertFalse(self.check_report())

    def test_report_persists(self):
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)
        with patch.object(audit, "ARCHIVE", self.root / "site"), patch.object(audit, "datetime") as dt, patch.dict(os.environ, SCHEDULE="30 15 17 12 *"):
            dt.now.return_value = self.now
            with patch.object(gold, "update", return_value=(True, "test")):
                os.environ["SCHEDULE"] = ""
                audit.main()
                os.environ["SCHEDULE"] = "30 15 17 12 *"
                with patch.object(audit, "audit", return_value=("report", True)):
                    audit.main()
                os.environ["SCHEDULE"] = ""
                audit.main()
                self.assertEqual((audit.PUBLIC / audit.REPORT).read_text(), "report")
