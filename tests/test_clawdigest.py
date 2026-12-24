"""Tests for the ClawDigest builder. Run: python3 -m unittest discover tests -v"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skill" / "scripts"))

import clawdigest as cd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def make_lead(**kw) -> cd.Lead:
    base = dict(source_file="x.eml", recruiter="Rita Recruiter", firm="FakeFirm",
                subject="s", role="DevOps Engineer", client="Acme Corp",
                location="Remote", rate_hourly=80.0, rate_raw="$80/hr")
    base.update(kw)
    return cd.Lead(**base)


class TestRateParsing(unittest.TestCase):
    def test_hourly(self):
        rate, raw = cd.parse_rate("Rate: $85/hr W2")
        self.assertEqual(rate, 85.0)
        self.assertIn("85", raw)

    def test_annual_normalizes(self):
        rate, _ = cd.parse_rate("Salary: $165,000 per year plus bonus")
        self.assertAlmostEqual(rate, 165000 / 2080, places=2)

    def test_no_rate(self):
        rate, raw = cd.parse_rate("Rate: Competitive - call me to discuss")
        self.assertIsNone(rate)
        self.assertEqual(raw, "")


class TestOffTrack(unittest.TestCase):
    def test_qa_flagged(self):
        self.assertTrue(cd.is_off_track("QA Automation Engineer"))
        self.assertTrue(cd.is_off_track("SDET"))
        self.assertTrue(cd.is_off_track("Quality Assurance Lead"))

    def test_devops_not_flagged(self):
        self.assertFalse(cd.is_off_track("DevOps Engineer"))
        self.assertFalse(cd.is_off_track("Senior Site Reliability Engineer"))


class TestClassify(unittest.TestCase):
    def test_dedupe_keeps_highest_rate(self):
        leads = [
            make_lead(recruiter="A", rate_hourly=80.0),
            make_lead(recruiter="B", rate_hourly=85.0),
            make_lead(recruiter="C", rate_hourly=82.0),
        ]
        b = cd.classify(leads, floor=70.0)
        self.assertEqual(len(b.reply), 1)
        self.assertEqual(b.reply[0].recruiter, "B")
        self.assertEqual(len(b.duplicates), 2)
        for dup in b.duplicates:
            self.assertIn("B", dup.duplicate_of)

    def test_senior_prefix_still_dedupes(self):
        leads = [
            make_lead(role="DevOps Engineer", rate_hourly=80.0),
            make_lead(role="Senior DevOps Engineer", rate_hourly=90.0),
        ]
        b = cd.classify(leads, floor=70.0)
        self.assertEqual(len(b.reply), 1)
        self.assertEqual(len(b.duplicates), 1)

    def test_below_floor(self):
        b = cd.classify([make_lead(rate_hourly=65.0)], floor=70.0)
        self.assertEqual(len(b.below_floor), 1)
        self.assertEqual(len(b.reply), 0)

    def test_unstated_rate_goes_to_reply(self):
        b = cd.classify([make_lead(rate_hourly=None, rate_raw="")], floor=70.0)
        self.assertEqual(len(b.reply), 1)

    def test_off_track_beats_high_rate(self):
        b = cd.classify(
            [make_lead(role="QA Automation Engineer", rate_hourly=120.0)],
            floor=70.0,
        )
        self.assertEqual(len(b.off_track), 1)
        self.assertEqual(len(b.reply), 0)


class TestSampleInboxEndToEnd(unittest.TestCase):
    def test_sample_inbox_buckets(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            buckets = cd.run(
                inbox=ROOT / "sample-inbox",
                out=tmp / "digest.md",
                state_path=tmp / "state.json",
                floor=70.0,
                date_str="Test Day",
            )
            total = (len(buckets.reply) + len(buckets.below_floor)
                     + len(buckets.duplicates) + len(buckets.off_track))
            self.assertEqual(total, 10)
            # 3 pitches of Northbeam DevOps -> 1 reply + 2 duplicates
            self.assertEqual(len(buckets.duplicates), 2)
            self.assertEqual(len(buckets.off_track), 1)   # the QA role
            self.assertEqual(len(buckets.below_floor), 2)  # $65 SRE, $58 support
            self.assertEqual(len(buckets.reply), 5)
            digest = (tmp / "digest.md").read_text(encoding="utf-8")
            self.assertIn("Reply today", digest)
            self.assertIn("Northbeam Financial", digest)

    def test_state_marks_second_run_not_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cd.run(ROOT / "sample-inbox", tmp / "d1.md", tmp / "state.json",
                   70.0, "Day 1")
            buckets = cd.run(ROOT / "sample-inbox", tmp / "d2.md",
                             tmp / "state.json", 70.0, "Day 2")
            all_leads = (buckets.reply + buckets.below_floor
                         + buckets.duplicates + buckets.off_track)
            self.assertTrue(all(not lead.is_new for lead in all_leads))


if __name__ == "__main__":
    unittest.main()
