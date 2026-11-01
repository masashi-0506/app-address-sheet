import json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sender"))
import sheet_sync as s


def write_history(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
        f.write("not json\n")


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.h = os.path.join(self.d, "h.jsonl")
        s.HISTORY = self.h
        s.CONFIG = os.path.join(self.d, "c.json")
        s.STATE = os.path.join(self.d, "st", "state.json")
        json.dump({"url": "http://x", "token": "t"}, open(s.CONFIG, "w"))

    def test_latest_skips_drill_and_failures(self):
        write_history(self.h, [
            {"at": "2026-11-01 10:00:00", "app": "a", "result": "deployed", "version": "1.0"},
            {"at": "2026-11-01 11:00:00", "app": "a", "result": "deployed", "version": "1.1", "drill": "x"},
            {"at": "2026-11-01 12:00:00", "app": "a", "result": "job_failed"},
            {"at": "2026-11-01 12:30:00", "app": "b", "result": "rolled_back", "version": "0.9"},
        ])
        self.assertEqual(s.read_latest(self.h), {
            "a": {"version": "1.0", "at": "2026-11-01 10:00:00"},
            "b": {"version": "0.9", "at": "2026-11-01 12:30:00"}})

    def test_sends_only_changes_and_remembers(self):
        write_history(self.h, [
            {"at": "2026-11-01 10:00:00", "app": "a", "result": "deployed", "version": "1.0"},
            {"at": "2026-11-01 10:05:00", "app": "b", "result": "deployed", "version": "2.0"}])
        sent = []
        def fake(url, p):
            sent.append(p)
            return {"ok": True, "updated": [u["key"] for u in p["updates"]], "missing": []}
        with mock.patch.object(s, "post", fake):
            self.assertEqual(s.main(), 0)
            self.assertEqual(s.main(), 0)  # 2回目は変化なし
            write_history(self.h, [
                {"at": "2026-11-01 10:00:00", "app": "a", "result": "deployed", "version": "1.0"},
                {"at": "2026-11-01 10:05:00", "app": "b", "result": "deployed", "version": "2.0"},
                {"at": "2026-11-01 11:00:00", "app": "a", "result": "deployed", "version": "1.1"}])
            self.assertEqual(s.main(), 0)
        self.assertEqual(len(sent), 2)
        self.assertEqual([u["key"] for u in sent[1]["updates"]], ["a"])
        self.assertEqual(sent[1]["latest"], "2026-11-01 11:00:00")

    def test_failure_keeps_unsent_and_counts(self):
        write_history(self.h, [{"at": "2026-11-01 10:00:00", "app": "a", "result": "deployed", "version": "1.0"}])
        with mock.patch.object(s, "post", side_effect=OSError("down")):
            self.assertEqual(s.main(), 1)
        st = json.load(open(s.STATE))
        self.assertEqual(st["fails"], 1)
        self.assertEqual(st["sent"], {})

    def test_unauthorized_is_failure(self):
        write_history(self.h, [{"at": "2026-11-01 10:00:00", "app": "a", "result": "deployed", "version": "1.0"}])
        with mock.patch.object(s, "post", return_value={"ok": False, "error": "unauthorized"}):
            self.assertEqual(s.main(), 1)


if __name__ == "__main__":
    unittest.main()
