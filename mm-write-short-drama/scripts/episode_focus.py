"""Hand a writer just the requested episode's remit, never the editor's full table."""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

from production_specs import PLAN, SPECS

MATRIX = '06-episode-matrix.csv'
COLUMNS = ('episode_goal', 'start_state', 'opening_action', 'turn', 'in_episode_payoff',
           'ending_drive', 'end_state', 'next_action')
FIELDS = {'promise', 'payoff', 'nextAction', 'ending', 'targetSeconds'}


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
    return visible, inputs


def verify(inputs):
    for name, expected in inputs.items():
        path = Path(name)
        current = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if current != expected:
            raise ValueError('episode input changed; rebuild brief: '+name)


def guidance(focus):
    # Keep a short scene a short scene even if the context describes a whole episode.
    direction = '整集信息只供定位，不扩大本场范围。让选择产生看得见的后果。揭底前核对在场者和听者已知的事，人物要有理由开口。时长按整集估算，留出演员反应。'
    if focus.get('ending') == 'closed':
        direction += '按本作结局收住，不另设续集任务。'
    elif focus.get('ending') == 'serial' or focus.get('nextAction') or focus.get('matrix', {}).get('next_action'):
        direction += '若写到集尾，先兑现眼前期待，让刚发生的改变引出下一步，别替下集写完。'
    return direction
