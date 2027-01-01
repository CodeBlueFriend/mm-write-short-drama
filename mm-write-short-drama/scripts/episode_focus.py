"""Hand a writer just the requested episode's remit, never the editor's full table."""
import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path

from production_specs import PLAN, SPECS
import screenplay_stats

MATRIX = '06-episode-matrix.csv'
COLUMNS = ('episode_goal', 'start_state', 'opening_action', 'turn', 'in_episode_payoff',
           'ending_drive', 'end_state', 'next_action')
FIELDS = {'promise', 'payoff', 'nextAction', 'ending', 'targetSeconds',
          'wholeEpisode', 'charsPerSecond', 'nonverbalSeconds'}


def whole(focus):
    """An episode number alone may refer to a single scene or a local edit."""
    return isinstance(focus, dict) and focus.get('wholeEpisode') is True


def _file(project, name):
    path = (project/name).resolve()
    path.relative_to(project.resolve())
    return path


def _row(raw, episode):
    rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
    matches = []
    for row in rows:
        match = re.fullmatch(r'(?:EP)?0*([1-9][0-9]*)', (row.get('episode') or '').strip(), re.I)
        if match and int(match[1]) == episode:
            matches.append({k: row[k].strip() for k in COLUMNS if (row.get(k) or '').strip()})
    if len(matches) > 1:
        raise ValueError('ambiguous episode in matrix')
    return matches[0] if matches else {}


def prepare(project, spec, formal):
    """Return visible directions and separate, non-visible dependency hashes."""
    focus = spec.get('episodeFocus', {})
    if not isinstance(focus, dict) or set(focus) - FIELDS:
        raise ValueError('invalid episodeFocus fields')
    for key, value in focus.items():
        if key == 'targetSeconds':
            if formal or type(value) is not int or value < 1:
                raise ValueError('targetSeconds needs positive trial seconds; formal uses production specs')
        elif key == 'wholeEpisode':
            if type(value) is not bool:
                raise ValueError('wholeEpisode must be a boolean')
        elif key in ('charsPerSecond', 'nonverbalSeconds'):
            if not whole(focus):
                raise ValueError(f'{key} needs wholeEpisode=true')
            if (type(value) not in (int, float) or not math.isfinite(value) or
                    value < 0 or (key == 'charsPerSecond' and value == 0)):
                raise ValueError(f'invalid {key}')
        elif not isinstance(value, str) or not value.strip():
            raise ValueError('episodeFocus needs nonempty text')
    if 'ending' in focus and focus['ending'] not in ('serial', 'closed'):
        raise ValueError('ending must be serial or closed')
    if focus.get('ending') == 'closed' and 'nextAction' in focus:
        raise ValueError('closed episode cannot prescribe a next hook')
    visible, inputs = dict(focus), {}
    if formal:
        def load(name):
            path = _file(project, name)
            if not path.exists():
                inputs[str(path)] = None
                return None
            data = path.read_bytes()
            inputs[str(path)] = hashlib.sha256(data).hexdigest()
            return data

        specs = load(SPECS)
        if specs:
            duration = json.loads(specs)['duration']
            visible['duration'] = {key: duration[key] for key in ('minSeconds','maxSeconds','targetSeconds')}
        if 'episode' in spec:
            episode = spec['episode']
            plan = load(PLAN)
            total = json.loads(plan)['plannedTotalEpisodes'] if plan else None
            if total is not None and episode > total:
                raise ValueError('episode exceeds the approved plan')
            if episode == total:
                if focus.get('ending') == 'serial' or 'nextAction' in focus:
                    raise ValueError('final episode cannot require a next episode')
                visible['ending'] = 'closed'
            raw = load(MATRIX)
            row = _row(raw, episode) if raw else {}
            if visible.get('ending') == 'closed':
                row.pop('next_action', None)
            if row:
                visible['matrix'] = row
    if 'nonverbalSeconds' in visible:
        duration = visible.get('duration', {})
        upper = duration.get('targetSeconds') or duration.get('maxSeconds', visible.get('targetSeconds'))
        if upper is None or visible['nonverbalSeconds'] > upper:
            raise ValueError('nonverbalSeconds requires a duration and cannot exceed its upper bound')
    return visible, inputs


def verify(inputs):
    for name, expected in inputs.items():
        path = Path(name)
        current = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if current != expected:
            raise ValueError('episode input changed; rebuild brief: '+name)


def _pacing_options(focus):
    """Reuse the duration frozen into this writer's brief, even for a late return."""
    options = {}
    duration = focus.get('duration', {})
    target = duration.get('targetSeconds', focus.get('targetSeconds'))
    if target is not None:
        options['target_seconds'] = target
    elif duration:
        options['target_range'] = (duration['minSeconds'], duration['maxSeconds'])
    if 'charsPerSecond' in focus:
        options['chars_per_second'] = focus['charsPerSecond']
    if 'nonverbalSeconds' in focus:
        options['nonverbal_seconds'] = focus['nonverbalSeconds']
    return options


def candidate_pacing(focus, text, rehearsal=None):
    episodes = screenplay_stats.split_episodes(text)
    if len(episodes) > 1 and rehearsal is None:
        return {'warning': '候选含多集，请按集复核，不合并计算单集时长。'}
    options = _pacing_options(focus)
    totals = screenplay_stats.pacing_report(episodes[0][1] if episodes else text, **options)
    if rehearsal is not None:
        from rehearsal import audit
        # Independent checks: the brief's global allowance already includes local holds.
        options.pop('nonverbal_seconds', None)
        totals['rehearsal'] = audit(text, rehearsal, **options)
    return totals


def guidance(focus):
    if whole(focus):
        direction = ('本次交一整集，局改只动授权行。若转折太快，补出对手的试探、还价或拒绝怎样改变下一步。'
                     '先选最怕被挤掉的一刻，试演从看清新信息、听者改变动作到下一句。'
                     '若观众顾不上同时读字和看脸，错开两者。挤了先剪重复解释，给反应留位置。'
                     '保留有作用的沉默。动作描述字数不折秒，与对白同步的动作不另计时。')
        if 'nonverbalSeconds' in focus:
            plan = screenplay_stats.pacing_report('', **_pacing_options(focus))
            low, high = plan['spoken_budget_min'], plan['spoken_budget_max']
            budget = str(low) if low == high else f'{low}–{high}'
            direction += f'按本次语速和独占时间假设，净口播约 {budget} 字，仅供试排，不凑字。'
    else:
        direction = '整集信息只供定位，不扩大本场范围。按本场的原句、走位和道具留出演员反应。'
    direction += '让选择产生看得见的后果。揭底前核对在场者和听者已知的事，人物要有理由开口。'
    if focus.get('ending') == 'closed':
        direction += '按本作结局收住，不另设续集任务。'
    elif focus.get('ending') == 'serial' or focus.get('nextAction') or focus.get('matrix', {}).get('next_action'):
        direction += '若写到集尾，先兑现眼前期待，让刚发生的改变引出下一步，别替下集写完。'
    return direction
