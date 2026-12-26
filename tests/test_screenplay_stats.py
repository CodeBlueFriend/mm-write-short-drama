from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "mm-write-short-drama" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from screenplay_stats import stats


class ScreenplayStatsTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def episode(self, text: str, name: str = "EP001.md") -> Path:
        path = self.folder / name
        path.write_text(text, encoding="utf-8-sig")
        return path

    def cli(self, *args: object, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "screenplay_stats.py"), *map(str, args)],
            capture_output=True, text=True, check=check,
        )

    def test_colons_in_actions_do_not_create_speakers(self) -> None:
        path = self.episode(
            "# 第1集《来信》\n## 1-1 日 内 车站\n人物：母亲、女儿\n"
            "  ▲纸条上写着：等 我。\n△时钟显示 12:30。\n"
            "母亲（轻声）：几点 了？\n车站广播: 12:30。\n"
        )
        actions = len("▲纸条上写着：等我。△时钟显示12:30。")
        dialogue = len("几点了？12:30。")
        self.assertEqual(stats(path, 4), {
            "episode": "EP001", "scenes": 1, "dialogue_lines": 2,
            "dialogue_chars": dialogue, "action_chars": actions,
            "estimated_seconds": round(dialogue / 4 + actions / 7, 1),
            "speakers": {"母亲（轻声）": 1, "车站广播": 1},
            "cast_mentions": {"母亲": 1, "女儿": 1},
        })

    def test_visible_scenes_resume_after_maintenance_sections(self) -> None:
        path = self.episode(
            "## 本集控制信息\n本集目标：回家\n▲不要计时。\n人物：假人\n"
            "### 内部备注\n母亲：这一句删掉。\n"
            "## 1-1 内景·厨房·日\n出场人物: 母亲，女儿\n"
            "<!--\n## 1-9 日 外 门口\n甲：注释。\n-->\n"
            "女儿：回来。<!-- 控制：备注 -->\n"
            "## 改编记录\n原著：这里换了场景。\n"
            "1-2 深夜 外 街口\n人物：母亲\n▲灯灭。\n"
            "## 本集连续性更新\n新增事实：停电。\n乙：删掉。\n"
        )
        row = stats(path, 4.2)
        self.assertEqual(row["scenes"], 2)
        self.assertEqual(row["cast_mentions"], {"母亲": 2, "女儿": 1})
        self.assertEqual(row["speakers"], {"女儿": 1})
        self.assertEqual(row["dialogue_chars"], len("回来。"))
        self.assertEqual(row["action_chars"], len("▲灯灭。"))

    def test_fragment_without_scenes_keeps_unlisted_speakers(self) -> None:
        path = self.episode(
            "《轮到谁》\n第十二集：放手\n预计时长：90 秒\n"
            "目标时长: 100 秒\n> 状态：planned\n| 修改：一 |\n- 编剧：匿名\n"
            "演员表：母亲/女儿\n母亲OS：走。\nVO（广播）：走。\n"
            "导演：先停。\n演员：再来。\n旁白：门开了。\n母亲/女儿（齐声）：好！\n"
            "女儿：本集目标：回家。\n门关上。\n", "试戏.md",
        )
        row = stats(path, 4.2)
        self.assertEqual(row["scenes"], 0)
        self.assertEqual(row["action_chars"], len("门关上。"))
        self.assertEqual(row["cast_mentions"], {"母亲": 1, "女儿": 1})
        self.assertEqual(row["speakers"], {
            "母亲OS": 1, "VO（广播）": 1, "导演": 1, "演员": 1, "旁白": 1, "母亲/女儿（齐声）": 1, "女儿": 1,
        })
        self.assertEqual(json.loads(self.cli(path, "--json").stdout), [row])
        table = self.cli(path).stdout
        self.assertEqual(table.splitlines()[0], "| 集数 | 场次 | 台词行 | 台词字 | 动作字 | 估算时长(秒) | 说话角色 |")
        self.assertNotIn("差值", table)

    def test_target_is_signed_per_file_and_never_a_verdict(self) -> None:
        first = self.episode("甲：回家\n")
        self.episode("乙：让我回家\n", "ep002.md")
        self.episode("备注：略\n", "EP草稿.md")
        args = (self.folder, first, "--chars-per-second", 2, "--target-seconds", 1.5)
        report = json.loads(self.cli(*args, "--json").stdout)
        self.assertEqual(len(report), 2)
        by_id = {row["episode"]: row for row in report}
        self.assertEqual(by_id["EP001"], {**stats(first, 2), "target_seconds": 1.5, "delta_seconds": -0.5})
        self.assertEqual(by_id["ep002"]["delta_seconds"], 0.5)
        table = self.cli(*args).stdout
        self.assertIn("| -0.5 |", table)
        self.assertIn("| +0.5 |", table)
        self.assertIn("估算时长减目标时长", table)
        self.assertIn("每秒 2 字", table)

    def test_invalid_rates_and_targets_cannot_produce_nonfinite_json(self) -> None:
        path = self.episode("甲：回家\n")
        for option, value in (("--target-seconds", "0"), ("--target-seconds", "nan"),
                              ("--chars-per-second", "inf"), ("--chars-per-second", "-1")):
            with self.subTest(option=option, value=value):
                result = self.cli(path, option, value, "--json", check=False)
                self.assertEqual(result.returncode, 2)
                self.assertIn(option, result.stderr)
                self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
