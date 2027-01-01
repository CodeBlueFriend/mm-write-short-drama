#!/usr/bin/env python3
"""Report deterministic scene, character, dialogue, and duration estimates."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path


SCENE = re.compile(
    r"^(?:#{1,6}\s*)?\d+-\d+\s+"
    r"(?:(?:日|夜|晨|早|午|晚|黄昏|清晨|傍晚|上午|中午|下午|午后|深夜|凌晨)\s+"
    r"(?:内|外|内/外|外/内)景?|(?:内景|外景|内/外景|外/内景))"
)
HIDDEN_SECTION = re.compile(r"(?:#{1,6}\s*)?(?:本集控制信息|本集连续性更新|改编记录)\s*[：:]?")
TITLE = re.compile(r"^(?:第\s*[\d一二三四五六七八九十百零〇两]+\s*集(?:\s|《|[：:｜|—-]|$)|《[^》]+》$)")
# A loose draft can also contain individual template fields without a section heading.
METADATA = re.compile(
    r"^(?:剧名|集名|标题|本集标题|目标时长|预计时长|本集时长|本集目标|开始状态|起始状态|结束状态|"
    r"核心冲突|结尾动力|对应原著|新增事实|人物状态变化|新埋伏笔|已回收伏笔|关键道具去向|"
    r"保留内容|合并或重排|新增内容及原因)\s*[：:]"
)
DIALOGUE = re.compile(r"^([^#|\s][^：:\n]{0,24})[：:]\s*(.+)$")
CHARACTERS = re.compile(r"^(?:人物|出场人物|出场角色|演员表)\s*[：:]\s*(.*)$")


COMMENTS = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
EPISODE = re.compile(r"^[ \t]*(?:#{1,6}[ \t]*)?(第[ \t]*[\d一二三四五六七八九十百零〇两]+[ \t]*集)"
                     r"(?=[ \t\r《：:｜|—-]|$)[^\n]*$", re.M)
ASIDE = re.compile(r"（[^（）]*）|\([^()]*\)")
NON_SPEECH = re.compile(r"(?:字幕|屏显|画面|(?:手机)?屏幕(?:显示|文字)?|字卡|音效|环境音|声音|音乐|动作|SFX|BGM)", re.I)


def split_episodes(text: str) -> list[tuple[str | None, str]]:
    """Split a reading copy at episode headings, excluding any cover and preface."""
    text = COMMENTS.sub("", text.lstrip("\ufeff"))
    headings = list(EPISODE.finditer(text))
    if not headings:
        return [(None, text)]
    return [(m[1], text[m.end():headings[i + 1].start() if i + 1 < len(headings) else None])
            for i, m in enumerate(headings)]


def _lines(content: str) -> Iterator[tuple[str, str, str]]:
    """Use the same scene, comment, and maintenance boundaries for both reports."""
    body = COMMENTS.sub("", content.lstrip("\ufeff"))
    hidden = False
    for raw in body.splitlines():
        line = raw.strip()
        if HIDDEN_SECTION.fullmatch(line):
            hidden = True
            continue
        if SCENE.match(line):
            hidden = False
            yield "scene", "", line
            continue
        if hidden or not line or line.startswith(("#", "-", "* ", "+ ", "|", ">")):
            continue
        if TITLE.match(line) or METADATA.match(line):
            continue
        cast = CHARACTERS.match(line)
        if cast:
            yield "cast", "", cast.group(1)
            continue
        match = None if line.startswith(("▲", "△")) else DIALOGUE.match(line)
        if match:
            yield "dialogue", match[1].strip(), match[2]
        else:
            yield "action", "", line


def stats(path: Path, chars_per_second: float) -> dict[str, object]:
    """Legacy text-length heuristic. Preserve the original table and JSON contract."""
    scenes = dialogue_chars = dialogue_lines = action_chars = 0
    speakers: Counter[str] = Counter()
    listed: Counter[str] = Counter()
    for kind, speaker, text in _lines(path.read_text(encoding="utf-8-sig")):
        if kind == "scene":
            scenes += 1
        elif kind == "cast":
            for name in re.split(r"[、,，/\s]+", text):
                if name:
                    listed[name] += 1
        elif kind == "dialogue":
            speakers[speaker] += 1
            dialogue_lines += 1
            dialogue_chars += len(re.sub(r"\s", "", text))
        else:
            action_chars += len(re.sub(r"\s", "", text))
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


def pacing_lines(text: str) -> Iterator[tuple[str, str, str, int, int]]:
    """Shared parsing for episode totals and numbered rehearsal cues."""
    for kind, name, line in _lines(text):
        if kind == "cast":
            continue
        count = 0
        if kind == "dialogue" and not NON_SPEECH.fullmatch(ASIDE.sub("", name).strip()):
            count = sum(c.isalnum() for c in ASIDE.sub("", line))
        action = 0 if kind == "scene" else sum(c.isalnum() for c in line) - count
        yield kind, name, line, count, action


def _pacing_counts(text: str) -> dict:
    scenes = action = 0
    turns: Counter[str] = Counter()
    spoken: Counter[str] = Counter()
    for kind, name, _, count, other in pacing_lines(text):
        scenes += kind == "scene"
        action += other
        if count:
            speaker = ASIDE.sub("", name).strip()
            turns[speaker] += 1
            spoken[speaker] += count
    total = sum(spoken.values())
    return dict(scenes=scenes, dialogue_lines=sum(turns.values()), spoken_chars=total,
                action_text_chars=action, body_chars=action + total,
                speakers=dict(turns), spoken_by_speaker=dict(spoken))


def _finite(value: float) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def pacing_report(text: str, *, chars_per_second: float = 4.2,
                  target_seconds: float | None = None,
                  target_range: tuple[float, float] | None = None,
                  nonverbal_seconds: float | None = None) -> dict:
    """One episode. Never infer the duration of an action from its written length."""
    if not _finite(chars_per_second) or chars_per_second <= 0:
        raise ValueError("--chars-per-second must be positive and finite")
    if target_seconds is not None:
        if target_range is not None:
            raise ValueError("choose --target-seconds or --target-range")
        target_range = (target_seconds, target_seconds)
    row = _pacing_counts(text)
    speech = row["spoken_chars"] / chars_per_second
    if not math.isfinite(speech):
        raise ValueError("--chars-per-second is too small")
    row.update(chars_per_second=chars_per_second, speech_seconds=round(speech, 1))
    if target_range is None:
        if nonverbal_seconds is not None:
            raise ValueError("--nonverbal-seconds requires --target-seconds or --target-range")
        return row
    low, high = target_range
    if not (_finite(low) and _finite(high) and 0 < low <= high):
        raise ValueError("target seconds must be finite, positive and ordered")
    row.update(target_min_seconds=low, target_max_seconds=high,
               remaining_min_seconds=round(low - speech, 1),
               remaining_max_seconds=round(high - speech, 1))
    if nonverbal_seconds is None:
        return row
    if not _finite(nonverbal_seconds) or not 0 <= nonverbal_seconds <= high:
        raise ValueError("--nonverbal-seconds must be finite and between zero and the upper target")
    planned = speech + nonverbal_seconds
    if not math.isfinite(planned) or not math.isfinite((high - nonverbal_seconds) * chars_per_second):
        raise ValueError("pacing calculation exceeds numeric range")
    row.update(nonverbal_seconds=nonverbal_seconds, planned_seconds=round(planned, 1),
               planned_delta_seconds=round(planned - min(high, max(low, planned)), 1) or 0.0,
               spoken_budget_min=round(max(0, low - nonverbal_seconds) * chars_per_second),
               spoken_budget_max=round((high - nonverbal_seconds) * chars_per_second))
    return row


def _interval(row: dict, low: str, high: str) -> str:
    a, b = row[low], row[high]
    return f"{a:g}" if a == b else f"{a:g}～{b:g}"


def _print_pacing(rows: list[dict]) -> None:
    target = "target_min_seconds" in rows[0]
    budget = "planned_seconds" in rows[0]
    headings = ["集数", "正文净字", "净台词", "动作等净字", "发言行", "口播秒"]
    if target:
        headings.extend(["目标秒", "口播后余秒"])
    if budget:
        headings.extend(["独占秒", "试排秒", "偏差秒", "可容纳净台词约"])
    print("| " + " | ".join(headings) + " |")
    print("|---|" + "---:|" * (len(headings) - 1))
    for row in rows:
        values = [row[key] for key in ("episode", "body_chars", "spoken_chars", "action_text_chars",
                                       "dialogue_lines", "speech_seconds")]
        if target:
            values.extend([_interval(row, "target_min_seconds", "target_max_seconds"),
                           _interval(row, "remaining_min_seconds", "remaining_max_seconds")])
        if budget:
            values.extend([row["nonverbal_seconds"], row["planned_seconds"],
                           f"{row['planned_delta_seconds']:+.1f}",
                           _interval(row, "spoken_budget_min", "spoken_budget_max")])
        print("| " + " | ".join(map(str, values)) + " |")
    print(f"\n> 按每秒 {rows[0]['chars_per_second']:g} 个净台词字试算，数字、外语、括注与抢话请复听。动作描述的字数不折秒。")
    if budget:
        print("> 试排只加指定的对白外独占秒数。偏差为负表示低于下限，为正表示超过上限。字数容量仅供试排。")
    elif target:
        print("> 余秒要容纳停顿、读屏和独立动作，负数表示口播已超时。尚未估算全片时长。")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="Episode files or directories")
    parser.add_argument("--chars-per-second", type=float, default=4.2, help="Mandarin dialogue estimate")
    parser.add_argument("--pacing", action="store_true", help="按集分计正文、净台词与口播时间，供试排")
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument("--target-seconds", type=float, help="单集目标秒数")
    targets.add_argument("--target-range", type=float, nargs=2, metavar=("MIN", "MAX"), help="试排目标秒数区间")
    parser.add_argument("--nonverbal-seconds", type=float, help="每集不与对白重叠的动作、读屏、留白等总秒数")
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
    if args.pacing:
        rows = []
        for path in files:
            for heading, content in split_episodes(path.read_text(encoding="utf-8-sig")):
                try:
                    row = pacing_report(content, chars_per_second=args.chars_per_second,
                                        target_seconds=args.target_seconds, target_range=args.target_range,
                                        nonverbal_seconds=args.nonverbal_seconds)
                except ValueError as exc:
                    parser.error(str(exc))
                rows.append(dict(episode=heading or path.stem, source=path.name, **row))
        if args.as_json:
            print(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            _print_pacing(rows)
        return 0
    if args.target_range is not None or args.nonverbal_seconds is not None:
        parser.error("--target-range and --nonverbal-seconds require --pacing")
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
        print("> 以上为旧版篇幅折算。逐集试排请用 --pacing，避免将标点和动作说明直接换算成播放时间。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
