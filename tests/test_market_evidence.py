"""Market evidence behavior with synthetic, offline fixtures only."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "mm-write-short-drama"
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(SKILL / "evals/fixtures"))
import workflow_lib as wf
from workflow_fixture import choose_specs, run, seed


def synopsis():
    return {
        "title": "合成简介", "contentType": "synopsis", "accessStatus": "read",
        "coverage": "平台简介首段", "limitations": "未看到正片和结局",
        "visibleEvidence": "简介写明修伞人必须在收铺前归还旧伞。",
        "url": "https://example.invalid/synopsis", "observedAt": "2026-03-01",
        "chartPeriod": "未见榜期", "metricMeaning": "未公开指标", "heatVerification": "unverified",
    }


def unavailable():
    item = synopsis()
    item.update(accessStatus="unavailable", coverage="未读到内容", limitations="需要登录",
                url="https://example.invalid/locked")
    del item["visibleEvidence"]
    return item


class MarketEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "market"
        seed(self.root, "market-research")
        self.source = wf.read_json(self.root / wf.SOURCE)
        self.source.update(queryDate="2026-03-01", platform="测试平台", region="测试地区",
                           genre="家庭", records=[synopsis()],
                           originalityDecisions=["取限时归还的压力，本作让主角主动放弃有酬订单。"])

    def errors(self, **changes):
        wf.save_json(self.root / wf.SOURCE, {**self.source, **changes})
        return wf.source_errors(self.root)

    def test_unavailable_only_stops_treatment_even_with_complete_metadata(self):
        self.assertTrue(self.errors(records=[unavailable()]))
        result = run("workflow.py", self.root, "review-pack", "--stage", "treatment")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("read", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.root / ".drama/readings").exists())

    def test_unverified_synopsis_can_stand_alone_or_alongside_failed_attempts(self):
        for records in ([synopsis()], [unavailable(), synopsis()]):
            with self.subTest(records=len(records)):
                self.assertEqual(self.errors(records=records), [])
                session = wf.review_pack(self.root, "treatment", [])
                self.assertIn("02-market-research.md", session["inputs"])
                self.assertEqual(wf.read_json(self.root / wf.SOURCE)["records"], records)

    def test_verified_chart_and_unverified_content_can_be_recorded_separately(self):
        chart = dict(synopsis(), contentType="chart", coverage="周榜首行",
                     visibleEvidence="测试榜第一名", limitations="仅有榜单",
                     url="https://example.invalid/chart", observedAt="2026-03-01T18:00:00+08:00",
                     chartPeriod="2026-02-16 至 2026-02-22", metricMeaning="播放量排名",
                     heatVerification="verified")
        self.assertEqual(self.errors(records=[chart, synopsis()]), [])

    def test_invalid_record_still_fails_beside_valid_record(self):
        for field, value in (("accessStatus", "other"), ("heatVerification", "maybe"),
                             ("accessStatus", []), ("heatVerification", {}),
                             ("visibleEvidence", ["  "]), ("visibleEvidence", {"quote": " "}),
                             ("observedAt", None), ("observedAt", 20260301),
                             ("observedAt", "2026-02-30")):
            with self.subTest(field=field, value=value):
                errors = self.errors(records=[synopsis(), {**synopsis(), field: value}])
                self.assertIn(field, " ".join(errors))
        self.assertTrue(self.errors(records=[synopsis(), dict(unavailable(), limitations="  ")]))

    def test_whitespace_cannot_supply_evidence_or_research_choices(self):
        for field in synopsis():
            with self.subTest(record=field):
                self.assertTrue(self.errors(records=[{**synopsis(), field: " \t\n"}]))
        for field in ("queryDate", "windowDays", "platform", "region", "genre", "originalityDecisions"):
            with self.subTest(research=field):
                self.assertTrue(self.errors(**{field: " \t\n"}))
        self.assertTrue(self.errors(originalityDecisions=[" \t"]))
        self.assertTrue(self.errors(originalityDecisions=[{"change": "  "}]))

    def test_invalid_inputs_return_errors_instead_of_raising(self):
        for value in (None, 20260301, [], {}, "2025-02-29", "2026-3-1"):
            with self.subTest(queryDate=value):
                self.assertIn("queryDate", " ".join(self.errors(queryDate=value)))
        for value in (0, -1, True):
            with self.subTest(windowDays=value):
                self.assertIn("windowDays", " ".join(self.errors(windowDays=value)))
        for records in (None, {}, "invalid", [None], [[]], [dict(synopsis(), path=True)]):
            with self.subTest(records=records):
                self.assertTrue(self.errors(records=records))

    def test_optional_local_snapshot_is_still_checked(self):
        path = self.root / "snapshot.txt"
        path.write_text("合成测试材料", encoding="utf-8")
        item = dict(synopsis(), path=path.name, sha256=wf.digest(path))
        self.assertEqual(self.errors(records=[item]), [])
        path.write_text("材料发生变化", encoding="utf-8")
        self.assertTrue(self.errors(records=[item]))

    def test_both_routes_create_the_same_blank_worksheet_without_overwriting(self):
        direct = self.root.parent / "direct"
        result = run("init_project.py", direct, "--mode", "market-research", "--through", "story-bible")
        self.assertEqual(result.returncode, 0, result.stderr)
        switched = self.root.parent / "switched"
        seed(switched)
        choose_specs(switched, source_mode="market_research")
        worksheet = switched / "02-market-research.md"
        self.assertEqual(worksheet.read_bytes(), (direct / worksheet.name).read_bytes())
        self.assertEqual(wf.read_json(switched / wf.SOURCE)["records"], [])
        worksheet.write_text("已经写好的调研", encoding="utf-8")
        choose_specs(switched, source_mode="market_research")
        self.assertEqual(worksheet.read_text(encoding="utf-8"), "已经写好的调研")
