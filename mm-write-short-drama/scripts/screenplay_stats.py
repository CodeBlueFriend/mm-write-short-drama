#!/usr/bin/env python3
"""Report deterministic scene, character, dialogue, and duration estimates."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path


SCENE = re.compile(
    r"^(?:#{1,6}\s*)?\d+-\d+\s+"
    r"(?:(?:日|夜|晨|早|午|晚|黄昏|清晨|傍晚|上午|中午|下午|午后|深夜|凌晨)\s+"
    r"(?:内|外|内/外|外/内)景?|(?:内景|外景|内/外景|外/内景))"
)
HIDDEN_SECTION = re.compile(r"(?:#{1,6}\s*)?(?:本集控制信息|本集连续性更新|改编记录)\s*[：:]?")
TITLE = re.compile(r"^(?:第\s*[\d一二三四五六七八九十百零〇]+\s*集(?:\s|《|[：:]|$)|《[^》]+》$)")
# A loose draft can also contain individual template fields without a section heading.
METADATA = re.compile(
    r"^(?:剧名|集名|标题|本集标题|目标时长|预计时长|本集时长|本集目标|开始状态|起始状态|结束状态|"
    r"核心冲突|结尾动力|对应原著|新增事实|人物状态变化|新埋伏笔|已回收伏笔|关键道具去向|"
    r"保留内容|合并或重排|新增内容及原因)\s*[：:]"
)
DIALOGUE = re.compile(r"^([^#|\s][^：:\n]{0,24})[：:]\s*(.+)$")
CHARACTERS = re.compile(r"^(?:人物|出场人物|出场角色|演员表)\s*[：:]\s*(.*)$")


def stats(path: Path, chars_per_second: float) -> dict[str, object]:
    content = path.read_text(encoding="utf-8-sig")
    body = re.sub(r"<!--.*?(?:-->|\Z)", "", content, flags=re.S)
    hidden = False
    scenes = 0
    dialogue_chars = 0
    dialogue_lines = 0
    speakers: Counter[str] = Counter()
    listed: Counter[str] = Counter()
    action_chars = 0
    for raw in body.splitlines():
        line = raw.strip()
        if HIDDEN_SECTION.fullmatch(line):
            hidden = True
            continue
        if SCENE.match(line):
            hidden = False
            scenes += 1
            continue
        if hidden or not line or line.startswith(("#", "-", "* ", "+ ", "|", ">")):
            continue
        if TITLE.match(line) or METADATA.match(line):
            continue
        cast = CHARACTERS.match(line)
        if cast:
            for name in re.split(r"[、,，/\s]+", cast.group(1)):
                if name:
                    listed[name] += 1
            continue
        # A visible sign, quoted note or clock inside an action can contain either colon.
        match = None if line.startswith(("▲", "△")) else DIALOGUE.match(line)
        if match:
            speaker, speech = match.groups()
            speakers[speaker.strip()] += 1
            dialogue_lines += 1
            dialogue_chars += len(re.sub(r"\s", "", speech))
        else:
            action_chars += len(re.sub(r"\s", "", line))
    estimated_seconds = round(dialogue_chars / chars_per_second + action_chars / 7.0, 1)
    return {
        "episode": path.stem,
        "scenes": scenes,
        "dialogue_lines": dialogue_lines,
        "dialogue_chars": dialogue_chars,
        "action_chars": action_chars,
        "estimated_seconds": estimated_seconds,
        "speakers": dict(speakers.most_common()),
        "cast_mentions": dict(listed.most_common()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="Episode files or directories")
    parser.add_argument("--chars-per-second", type=float, default=4.2, help="Mandarin dialogue estimate")
    parser.add_argument("--target-seconds", type=float, help="附加每集粗估时长减目标时长的差值（秒），不作评分")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    for option, value in (("--chars-per-second", args.chars_per_second), ("--target-seconds", args.target_seconds)):
        if value is not None and (not math.isfinite(value) or value <= 0):
            parser.error(f"{option} must be positive and finite")

    files: list[Path] = []
    for item in args.inputs:
        item = item.expanduser().resolve()
        if item.is_dir():
            files.extend(p for p in item.iterdir() if p.is_file() and re.fullmatch(r"EP\d+\.md", p.name, re.I))
        elif item.is_file() and item.suffix.lower() == ".md":
            files.append(item)
    files = sorted(set(files))
    if not files:
        parser.error("no episode Markdown files found")
    report = [stats(path, args.chars_per_second) for path in files]
    if args.target_seconds is not None:
        for row in report:
            row["target_seconds"] = args.target_seconds
            row["delta_seconds"] = round(row["estimated_seconds"] - args.target_seconds, 1) or 0.0

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        show_delta = args.target_seconds is not None
        extra = " 目标(秒) | 差值(秒) |" if show_delta else ""
        print("| 集数 | 场次 | 台词行 | 台词字 | 动作字 | 估算时长(秒) | 说话角色 |" + extra)
        print("|---|---:|---:|---:|---:|---:|---:|" + ("---:|---:|" if show_delta else ""))
        for row in report:
            extra = f" {row['target_seconds']:g} | {row['delta_seconds']:+.1f} |" if show_delta else ""
            print(f"| {row['episode']} | {row['scenes']} | {row['dialogue_lines']} | {row['dialogue_chars']} | "
                  f"{row['action_chars']} | {row['estimated_seconds']} | {len(row['speakers'])} |{extra}")
        print("\n> 台词只计冒号后的文字，动作含 ▲、△ 标记。两者均含标点、去空白。说话角色按冒号前的完整标注去重。")
        print(f"> 台词按每秒 {args.chars_per_second:g} 字、动作按每秒 7 字分别估时后相加。时长为粗略统计信号，不替代朗读、表演节奏和剪辑判断。")
        if show_delta:
            print("> 差值为估算时长减目标时长，正值偏长，负值偏短，仅供试读参考。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
