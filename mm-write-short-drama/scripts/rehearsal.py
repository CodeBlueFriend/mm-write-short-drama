#!/usr/bin/env python3
"""Check local performance windows against a single draft, with optional speech timecodes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from screenplay_stats import pacing_lines, pacing_report, split_episodes


def cue_sheet(text: str) -> dict:
    episodes = split_episodes(text)
    if len(episodes) != 1:
        raise ValueError("一次只核对一集或一个片段")
    cues = []
    scene = ""
    for kind, name, line, count, _ in pacing_lines(episodes[0][1]):
        if kind == "scene":
            scene = line
            continue
        cues.append(dict(line=len(cues) + 1, scene=scene, spoken_chars=count,
                         text=f"{name}：{line}" if name else line))
    if not cues:
        raise ValueError("没有可试排的正文")
    # Bind the visible cues, scene boundaries and title to this exact reading.
    digest = hashlib.sha256(text.lstrip("\ufeff").replace("\r\n", "\n").strip().encode()).hexdigest()
    return dict(script_sha256=digest, cues=cues)


def _fields(obj, required, optional=()):
    if not isinstance(obj, dict) or set(required) - obj.keys() or obj.keys() - set(required) - set(optional):
        raise ValueError(f"字段不匹配，必填 {', '.join(required)}，可选 {', '.join(optional) or '无'}")


def _seconds(value, *, zero=False):
    if (type(value) not in (int, float) or not 0 <= value <= sys.float_info.max
            or (not zero and value == 0)):
        raise ValueError("时间须为有限数，起点允许为零，其余时长必须为正")
    return float(value)


def _speech(cues, plan, source):
    if source == "estimate":
        if "speech" in plan:
            raise ValueError("实录时码须注明 synthesized 或 readthrough")
        return {}
    marks = plan.get("speech")
    lines = [c["line"] for c in cues if c["spoken_chars"]]
    if source not in ("synthesized", "readthrough") or not isinstance(marks, list) or len(lines) != len(marks):
        raise ValueError("请指明原速音源并逐句提供完整的 speech 时码")
    spans = {}
    previous = 0
    for line, mark in zip(lines, marks):
        _fields(mark, ("line", "start", "end"))
        start, end = _seconds(mark["start"], zero=True), _seconds(mark["end"])
        if type(mark["line"]) is not int or mark["line"] != line or not previous <= start < end:
            raise ValueError(f"第 {line} 行的发声顺序或时码有误")
        spans[line] = start, end
        previous = start
    return spans


def _reserves(holds, has_speech):
    if not isinstance(holds, list):
        raise ValueError("holds 须为列表")
    reserves = dict(before=0, after=0, parallel=0)
    for h in holds:
        _fields(h, ("kind", "cue", "seconds", "place"), ("offset",))
        if (h["kind"] not in ("emotion", "information", "action")
                or not isinstance(h["cue"], str) or not h["cue"].strip()):
            raise ValueError("请写明留给情绪、辨认或动作的具体内容")
        place, seconds = h["place"], _seconds(h["seconds"])
        if place == "parallel":
            if not has_speech:
                raise ValueError("无台词段没有可同步的发声")
            offset = _seconds(h.get("offset", 0), zero=True)
            reserves[place] = max(reserves[place], offset + seconds)
        elif place in ("before", "after"):
            if "offset" in h:
                raise ValueError("只有 parallel 可以指定从首句起音计算的 offset")
            reserves[place] += seconds
        else:
            raise ValueError("place 须为 before、after 或 parallel")
    return reserves


def _window(cues, beat, start, end, spans, rate):
    """Only silence on the correct side of a cue can protect a reaction."""
    holds = beat.get("holds", [])
    chars = sum(c["spoken_chars"] for c in cues)
    r = _reserves(holds, chars)
    before, after, parallel = r["before"], r["after"], r["parallel"]
    details = {}
    overlap = False
    if spans and chars:
        times = [spans[c["line"]] for c in cues if c["spoken_chars"]]
        first = last = times[0][0]
        speech = 0
        for a, b in times:
            if a < start or b > end:
                raise ValueError("发声跨越分段边界，请调整边界或合段")
            overlap |= a < last
            speech += max(0, b - max(a, last))
            last = max(last, b)
        # Simultaneous actions are anchored to first onset, including any offset.
        pre, post = first - start, end - max(last, first + parallel)
        pre_loss, post_loss = max(0, before - pre), max(0, after - max(0, post))
        overrun = max(0, -post)
        loss = pre_loss + post_loss + overrun
        details = dict(before_available=round(pre, 3), after_available=round(max(0, post), 3),
                       parallel_overrun=round(overrun, 3),
                       internal_gap_seconds=round(max(0, last - first - speech), 3),
                       before_shortage=round(pre_loss, 3), after_shortage=round(post_loss, 3))
    else:
        speech = chars / rate
        loss = max(0, before + max(speech, parallel) + after - (end - start))
    if not math.isfinite(speech) or not math.isfinite(loss):
        raise ValueError("字速或动作时长超出可计算范围")
    return dict(first=cues[0]["line"], through=cues[-1]["line"], start=start, end=end,
                spoken_chars=chars, speech_seconds=speech, holds=holds,
                overlap=overlap, shortage_seconds=round(loss, 3), **details)


def audit(text: str, plan: dict, *, chars_per_second=4.2, target_seconds=None, target_range=None) -> dict:
    sheet = cue_sheet(text)
    _fields(plan, ("script_sha256", "beats"), ("source", "speech"))
    if plan["script_sha256"] != sheet["script_sha256"]:
        raise ValueError("试排对应的正文已变化，请按当前稿件重新核对时码和动作")
    if not isinstance(plan["beats"], list) or not plan["beats"]:
        raise ValueError("beats 至少需要一段")
    cues = sheet["cues"]
    source = plan.get("source", "estimate")
    spans = _speech(cues, plan, source)
    totals = pacing_report(split_episodes(text)[0][1], chars_per_second=chars_per_second,
                           target_seconds=target_seconds, target_range=target_range)
    rows, short, attention, unmarked = [], [], [], []
    index = start = 0
    for n, beat in enumerate(plan["beats"], 1):
        _fields(beat, ("through", "end"), ("holds",))
        stop, end = beat["through"], _seconds(beat["end"])
        if type(stop) is not int or not index < stop <= len(cues) or end <= start:
            raise ValueError(f"第 {n} 段的正文末行或结束时间未递增，或已越界")
        try:
            row = _window(cues[index:stop], beat, start, end, spans, chars_per_second)
        except ValueError as exc:
            raise ValueError(f"第 {n} 段：{exc}") from exc
        rows.append(row)
        if row["shortage_seconds"] > 0:
            short.append(n)
        if row["overlap"] or any(h["place"] == "parallel" for h in row["holds"]):
            attention.append(n)
        if not row["holds"]:
            unmarked.append(n)
        index, start = stop, end
    if index != len(cues):
        raise ValueError("分段没有覆盖正文末尾")
    speech = round(math.fsum(b["speech_seconds"] for b in rows), 3)
    for b in rows:
        b["speech_seconds"] = round(b["speech_seconds"], 3)
    result = dict(source=source, script_sha256=sheet["script_sha256"], beats=rows,
                  duration_seconds=start, short_beats=short, attention_beats=attention,
                  unmarked_beats=unmarked, spoken_chars=totals["spoken_chars"], speech_seconds=speech)
    if source == "estimate":
        result["chars_per_second"] = chars_per_second
    if "target_min_seconds" in totals:
        low, high = totals["target_min_seconds"], totals["target_max_seconds"]
        result["target_delta_seconds"] = round(start - min(high, max(low, start)), 3)
    return result


def display(report):
    print("正文指纹", report["script_sha256"])
    if "cues" in report:
        for c in report["cues"]:
            print(f'{c["line"]:3}  {c["spoken_chars"]:3} 字  {c["text"]}')
        return
    print(f'时码总长 {report["duration_seconds"]:g} 秒，发声 {report["speech_seconds"]:g} 秒，依据 {report["source"]}')
    if "target_delta_seconds" in report:
        print(f'相对目标偏差 {report["target_delta_seconds"]:+g} 秒')
    print("| 段 | 正文行 | 起止秒 | 发声秒 | 缺秒 | 需看清的内容 |")
    print("|---|---|---|---|---|---|")
    for i, b in enumerate(report["beats"], 1):
        note = "、".join(h["cue"] for h in b["holds"]) or "未标留白"
        if i in report["attention_beats"]:
            note += "（同步，复查能否兼顾）"
        if b.get("before_shortage") or b.get("after_shortage"):
            note += f'（前缺 {b["before_shortage"]:g}，后缺 {b["after_shortage"]:g}）'
        if b.get("parallel_overrun"):
            note += f'（同步动作越界 {b["parallel_overrun"]:g} 秒）'
        print(f'| {i} | {b["first"]}–{b["through"]} | {b["start"]:g}–{b["end"]:g} | '
              f'{b["speech_seconds"]:g} | {b["shortage_seconds"]:g} | {note} |')
    print("缺秒仅按标出的时长和位置计算。未标的动作仍需试演，合成声不代表演员速度。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, help="单集或单场 Markdown")
    parser.add_argument("--plan", type=Path, help="本稿分段 JSON，省略时列出有效行号及正文指纹")
    parser.add_argument("--chars-per-second", type=float, default=4.2)
    parser.add_argument("--extra-per-hold", type=float, metavar="SECONDS",
                        help="另试每个观察点多用几秒，保留原始判断，不改输入")
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument("--target-seconds", type=float)
    targets.add_argument("--target-range", type=float, nargs=2)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        text = args.script.read_text(encoding="utf-8-sig")
        if args.extra_per_hold is not None and not args.plan:
            raise ValueError("--extra-per-hold 需要 --plan")
        if args.plan:
            plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
            options = dict(chars_per_second=args.chars_per_second,
                           target_seconds=args.target_seconds, target_range=args.target_range)
            report = audit(text, plan, **options)
            if args.extra_per_hold is not None:
                extra = _seconds(args.extra_per_hold)
                beats = [dict(b, holds=[dict(h, seconds=h["seconds"] + extra)
                                        for h in b.get("holds", [])]) for b in plan["beats"]]
                trial = audit(text, dict(plan, beats=beats), **options)
                report["sensitivity"] = dict(extra_per_hold=extra, short_beats=trial["short_beats"],
                    additional_short_beats=sorted(set(trial["short_beats"]) - set(report["short_beats"])))
        else:
            report = cue_sheet(text)
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        display(report)
        if "sensitivity" in report:
            test = report["sensitivity"]
            print(f'每项预留另加 {test["extra_per_hold"]:g} 秒后，缺时段号 {test["short_beats"]}，'
                  f'其中新增 {test["additional_short_beats"]}。未标留白的段落不参与加时。')


if __name__ == "__main__":
    main()
