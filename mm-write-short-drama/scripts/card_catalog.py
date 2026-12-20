"""Model-directed discovery. The catalog is a menu, never evidence of use."""
import json
from pathlib import Path

import showrunner as hub
from knowledge_lib import CARD_RE, BUILTIN_KB
from search_knowledge import load_cards, scope_matches, score_card, respect_personal_status


def scoped(kb, stage, genre, mode):
    cards = respect_personal_status(load_cards(kb, False))
    result = {}
    capabilities = set()
    for c in sorted(cards, key=lambda item: item['_origin_rank']):
        if c['status'] != 'active':
            continue
        if not all(scope_matches(c, k, v) for k, v in
                   [('stage', stage), ('genre', genre), ('production_mode', mode)]):
            continue
        cap = c.get('capability_id')
        if c['_builtin'] and (c['id'] in result or (cap and cap in capabilities)):
            continue
        if c['id'] in result:
            raise ValueError('ambiguous card ID in catalog')
        if cap:
            capabilities.add(cap)
        result[c['id']] = c
    return result


def version(card):
    raw = Path(card['_path']).read_bytes()
    match = CARD_RE.search(raw.decode('utf-8-sig'))
    if not match or any(card.get(k) != v for k, v in json.loads(match.group(1)).items()):
        raise ValueError('card changed while reading; refresh catalog')
    return hub.sha(raw)


def catalog(project, task, actor, stage, query='', kb=None, reading=None, genre=None,
            production_mode=None, offset=0, limit=24):
    hub.lookup_access(project, task, actor, reading)
    if not stage.strip() or offset < 0 or not 1 <= limit <= 40:
        raise ValueError('need stage, nonnegative offset and limit 1..40')
    if kb is None:
        kb = next((p/'knowledge-base' for p in (project, *project.parents)
                   if (p/'knowledge-base').is_dir()), None)
    # Explicitly target the bundle when the project has no local library.
    kb = (kb or BUILTIN_KB).expanduser().resolve()
    cards = scoped(kb, stage, genre, production_mode)
    ranked = sorted(cards.values(), key=lambda c: (
        c['_origin_rank'], -score_card(c, query), c['id']))
    items = []
    for card in ranked[offset:offset+limit]:
        item = {key: card[key] for key in ('id', 'card_origin', 'capability_id', 'version')
                if key in card}
        item.update(title=str(card['title'])[:100], rule=str(card['rule'])[:180],
                    sha256=version(card))
        items.append(item)
    return hub.receipt(project, 'catalogs', dict(
        task=str(Path(task).resolve()), actor=actor, stage=stage, query=query, kb=str(kb),
        reading=str(Path(reading).resolve()) if reading else None, genre=genre,
        productionMode=production_mode, total=len(cards), offset=offset, items=items,
        productionApproval=False))


def select(project, menu, ids):
    path = hub.owned(project, menu)
    if path.parent.parent != hub.home(project)/'catalogs' or path.name != 'record.json':
        raise ValueError('select needs a catalog receipt')
    m = hub.read(path)
    hub.lookup_access(project, m['task'], m['actor'], m['reading'])
    if not 1 <= len(ids) <= 8 or len(set(ids)) != len(ids):
        raise ValueError('select 1..8 distinct cards')
    shown = {item['id']: item for item in m['items']}
    current = scoped(Path(m['kb']), m['stage'], m['genre'], m['productionMode'])
    cards = []
    for key in ids:
        card = current.get(key)
        if key not in shown or not card or card['card_origin'] != shown[key]['card_origin'] or version(card) != shown[key]['sha256']:
            raise ValueError('card missing, changed or outside catalog; refresh catalog')
        cards.append(dict(card, _card_sha256=shown[key]['sha256']))
    if sum(str(c.get('capability_id', '')).startswith('cap.mckee-story-short-drama.') for c in cards) > 2:
        raise ValueError('select at most two Story cards')
    data = {key: m[key] for key in ('task','actor','query','stage','genre','productionMode','reading')}
    return hub.receipt(project, 'lookups', dict(data, catalog=str(path), cards=cards,
                                               productionApproval=False))
