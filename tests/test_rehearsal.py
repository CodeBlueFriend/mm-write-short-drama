from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "mm-write-short-drama" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from rehearsal import audit, cue_sheet


def plan(text, *beats, **extra):
    return dict(script_sha256=cue_sheet(text)["script_sha256"], beats=list(beats), **extra)


def hold(kind, place, seconds):
    cue = {"emotion": "等她认出笔迹", "information": "看清日期", "action": "把信藏好"}
    return dict(kind=kind, place=place, seconds=seconds, cue=cue[kind])


class RehearsalTests(unittest.TestCase):
    def test_screen_displays_and_mixed_titles(self):
        text = "第1集《雪》\n屏幕显示：还有十分钟。\n手机屏幕文字：暂未付款。"
        self.assertEqual([c["spoken_chars"] for c in cue_sheet(text)["cues"]], [0, 0])
        for heading in ("第2集｜来客", "第2集—来客", "第2集|来客"):
            with self.assertRaises(ValueError):
                cue_sheet(text + "\n" + heading + "\n乙：晚了。")

    def test_delayed_action_and_card_must_finish_in_order(self):
        text = "甲：给你的。\n▲ 她抽出卡片。\n▲ 末行有个名字。"
        action = dict(hold("action", "parallel", 1), offset=.5)
        reading = dict(hold("information", "parallel", 1.2), offset=1.5)
        beat = dict(through=3, end=3, holds=[action, reading])
        p = plan(text, beat, source="synthesized", speech=[dict(line=1, start=.3, end=2.6)])
        self.assertEqual(audit(text, p)["short_beats"], [])
        reading["offset"] = 1.8
        segment = audit(text, p)["beats"][0]
        self.assertEqual(segment["parallel_overrun"], .3)
        self.assertEqual(segment["after_shortage"], 0)
        self.assertEqual(segment["shortage_seconds"], .3)
        for offset in (-1, True, 10**350):
            reading["offset"] = offset
            with self.assertRaises(ValueError):
                audit(text, p)
        reading.update(offset=0, place="after")
        with self.assertRaises(ValueError):
            audit(text, p)

    def test_cue_numbers_follow_visible_performance_not_markdown(self):
        text = ("\ufeff# 第1集《信》\n## 1-1 日 内 家\n人物：甲、乙\n"
                "▲纸上写着：明天。\n甲（电话）：（低声）别拆。\n<!--乙：略。-->\n"
                "字卡：周二\n旁白：晚了！\n## 本集控制信息\n甲：略。")
        cues = cue_sheet(text)["cues"]
        self.assertEqual([(c["line"], c["spoken_chars"]) for c in cues],
                         [(1, 0), (2, 2), (3, 0), (4, 2)])
        self.assertIn("明天", cues[0]["text"])
        with self.assertRaises(ValueError):
            cue_sheet(text + "\n# 第2集\n甲：下一集。")

    def test_whole_episode_can_fit_but_one_reaction_is_crowded(self):
        text = "甲：是你写的？\n▲信落地。\n乙：嗯。"
        p = plan(text, dict(through=1, end=2, holds=[hold("emotion", "after", 1.5)]),
                 dict(through=2, end=5, holds=[]), dict(through=3, end=7))
        report = audit(text, p, chars_per_second=4, target_seconds=7)
        self.assertEqual(report["source"], "estimate")
        self.assertEqual(report["duration_seconds"], 7)
        self.assertEqual(report["short_beats"], [1])
        self.assertEqual(report["unmarked_beats"], [2, 3])
        self.assertEqual(report["beats"][0]["shortage_seconds"], .5)

    def test_parallel_holds_share_time_but_still_require_review(self):
        text = "甲：是你写的？"
        holds = [hold("information", "before", 1), hold("action", "parallel", 3),
                 hold("information", "parallel", 2), hold("emotion", "after", 1)]
        for end, shortage in [(5, 0), (4, 1)]:
            p = plan(text, dict(through=1, end=end, holds=holds))
            result = audit(text, p, chars_per_second=4, target_range=(4, 6))
            self.assertEqual(result["attention_beats"], [1])
            self.assertEqual(result["beats"][0]["shortage_seconds"], shortage)

    def test_overlap_counts_once_and_parallel_spill_uses_tail(self):
        text = "甲：别拆！\n乙：我就看看。"
        speech = [dict(line=1, start=1, end=3), dict(line=2, start=2, end=4)]
        holds = [hold("action", "parallel", 4), hold("emotion", "after", 2)]
        p = plan(text, dict(through=2, end=6, holds=holds), source="readthrough", speech=speech)
        report = audit(text, p)
        self.assertEqual(report["source"], "readthrough")
        self.assertEqual(report["beats"][0]["speech_seconds"], 3)
        self.assertEqual(report["beats"][0]["shortage_seconds"], 1)

    def test_gap_between_lines_cannot_pay_for_head_or_tail(self):
        text = "甲：拆了？\n乙：没。"
        speech = [dict(line=1, start=.5, end=1), dict(line=2, start=5, end=5.5)]
        for place in ("before", "after"):
            beat = dict(through=2, end=6, holds=[hold("emotion", place, 1)])
            p = plan(text, beat, source="synthesized", speech=speech)
            self.assertEqual(audit(text, p)["beats"][0]["shortage_seconds"], .5)

    def test_silent_beat_needs_no_fake_speech(self):
        text = "▲她把信塞进包里。"
        beat = dict(through=1, end=2, holds=[hold("action", "after", 2)])
        self.assertEqual(audit(text, plan(text, beat))["beats"][0]["speech_seconds"], 0)
        with self.assertRaises(ValueError):
            audit(text, plan(text, dict(beat, holds=[hold("action", "parallel", 1)])))

    def test_reject_stale_text_missing_lines_and_invalid_holds(self):
        text = "甲：拆了？\n乙：没。"
        beat = dict(through=2, end=3)
        with self.assertRaises(ValueError):
            audit(text.replace("没", "拆"), plan(text, beat))
        for beats in [[], [dict(through=1, end=1)], [dict(through=3, end=3)],
                      [dict(through=1, end=3), beat], [beat, dict(through=2, end=4)]]:
            with self.subTest(beats=beats), self.assertRaises(ValueError):
                audit(text, plan(text, *beats))
        good = hold("emotion", "after", 1)
        for change in [dict(kind="other"), dict(place="middle"), dict(cue="  "),
                       *(dict(seconds=n) for n in (True, 0, -1, float("nan"), float("inf")))]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit(text, plan(text, dict(beat, holds=[dict(good, **change)])))

    def test_recordings_must_cover_each_spoken_line_in_its_own_beat(self):
        text = "甲：拆了？\n▲她摇头。\n乙：没。"
        a, b = dict(line=1, start=0, end=1), dict(line=3, start=2, end=3)
        p = plan(text, dict(through=2, end=2), dict(through=3, end=4), source="readthrough")
        self.assertEqual(audit(text, dict(p, speech=[a, b]))["short_beats"], [])
        for invalid in [{}, dict(source="audio", speech=[a, b]),
                        *(dict(speech=s) for s in ([a], [a, a, b], [b, a], [a, dict(b, line=2)],
                                                  [dict(a, end=2.1), b], [a, dict(b, start=1.9)]))]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                audit(text, {**p, **invalid})

    def test_cli_sensitivity_rechecks_without_changing_reserves(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, path = Path(tmp) / "EP001.md", Path(tmp) / "plan.json"
            text = "甲：别走。\n▲ 她抽出信。"
            src.write_text(text)
            original = plan(text, dict(through=2, end=2.6, holds=[
                hold("action", "after", 1), hold("information", "after", 1)]))
            path.write_text(json.dumps(original))
            cmd = [sys.executable, str(SCRIPTS / "rehearsal.py"), str(src), "--plan", str(path),
                   "--json", "--chars-per-second", "4", "--extra-per-hold"]
            result = json.loads(subprocess.check_output([*cmd, ".1"], text=True))
            self.assertEqual(result["short_beats"], [])
            self.assertEqual(result["sensitivity"]["additional_short_beats"], [1])
            self.assertEqual(result["beats"][0]["holds"], original["beats"][0]["holds"])
            self.assertEqual(json.loads(path.read_text()), original)
            for value in ["nan", "-1", "inf"]:
                self.assertEqual(subprocess.run([*cmd, value], capture_output=True).returncode, 2)

    def test_cli_cue_sheet_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, path = Path(tmp) / "EP001.md", Path(tmp) / "plan.json"
            src.write_text("甲：好。", encoding="utf-8-sig")
            cmd = [sys.executable, str(SCRIPTS / "rehearsal.py"), str(src), "--json"]
            sheet = json.loads(subprocess.check_output(cmd, text=True))
            path.write_text(json.dumps(dict(script_sha256=sheet["script_sha256"],
                                            beats=[dict(through=1, end=2)])), encoding="utf-8")
            cmd.extend(["--plan", str(path), "--target-seconds", "2"])
            self.assertEqual(json.loads(subprocess.check_output(cmd, text=True))["duration_seconds"], 2)
            src.write_text("甲：不。", encoding="utf-8")
            rejected = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual((rejected.returncode, rejected.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
