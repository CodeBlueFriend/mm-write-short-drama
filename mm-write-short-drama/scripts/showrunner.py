#!/usr/bin/env python3
"""Single creative coordinator; candidates and decisions never grant production approval."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import creative_workflow as creative
import episode_focus

HERE = Path(__file__).resolve().parent
INTENTS = ('trial', 'diagnosis', 'revision', 'continuation', 'story_change', 'recognition', 'development')
ROLES = {'trial': 'writer', 'revision': 'writer', 'continuation': 'writer',
         'diagnosis': 'reviewer', 'story_change': 'showrunner', 'recognition':'showrunner', 'development':'showrunner'}


def read(path):
    obj = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError(f'expected object: {path}')
    return obj


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2).encode()


def require(obj, *names):
    creative.required(obj, *names)


def home(project):
    return project.resolve() / '.drama' / 'creative' / 'hub'


def owned(project, path):
    p = Path(path).resolve()
    p.relative_to(home(project))
    return p


@contextmanager
def locked(project):
    root = home(project)
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.lock').open('a+b') as handle:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0); handle.write(b'0'); handle.flush(); handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    # A crash cannot expose a partially written authoritative record.
    tmp = path.with_name('.' + uuid.uuid4().hex + '.tmp')
    tmp.write_bytes(data)
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def receipt(project, kind, data, files=None):
    # Immutable record directories are published only after files are complete.
    base = home(project) / kind
    base.mkdir(parents=True, exist_ok=True)
    ident = uuid.uuid4().hex
    temp = base / ('.' + ident)
    temp.mkdir()
    hashes = {}
    for name, body in (files or {}).items():
        (temp / name).write_bytes(body)
        hashes[name] = sha(body)
    body = dict(data, schemaVersion='1.0.0', id=ident, files=hashes)
    (temp / 'record.json').write_bytes(encoded(body))
    temp.rename(base / ident)
    return base / ident / 'record.json'


def checked_file(record, name):
    r = read(record)
    data = Path(record).with_name(name).read_bytes()
    if sha(data) != r['files'][name]:
        raise ValueError(f'modified receipt file: {name}')
    return data


def work(project):
    """Only this work's context; there is deliberately no process-global active work."""
    path = home(project) / 'work.json'
    return read(path) if path.exists() else None


def set_work(project, spec):
    require(spec, 'title', 'start', 'authorIntent', 'genre', 'audience')
    if spec['start'] not in ('original', 'adaptation', 'existing_draft'):
        raise ValueError('start must be original/adaptation/existing_draft')
    refs = spec.get('sources', [])
    if spec['start'] != 'original' and not refs:
        raise ValueError('adaptation/existing_draft needs project-local source excerpts')
    # Validate real material before recording an intake. Keep author material out of shared KB.
    sources = [creative.source_excerpt(project, ref) for ref in refs]
    with locked(project):
        old = work(project)
        payload = {k:spec[k] for k in ('title','start','authorIntent','genre','audience')}
        payload['sources'] = refs
        if old and old['profile'] == payload:
            return old
        record = receipt(project, 'work-history', dict(profile=payload, sources=sources,
            workId=old['workId'] if old else uuid.uuid4().hex, productionApproval=False))
        current = dict(read(record), receipt=str(record))
        tmp = home(project) / 'work.tmp'
        tmp.write_bytes(encoded(current)); tmp.replace(home(project)/'work.json')
        return current


def local_candidate(project, path):
    path = Path(path).resolve()
    path.relative_to((project / '.drama' / 'creative').resolve())
    creative.snapshot_text(path)
    return path


def import_draft(project, spec):
    """Explicit local import preserves a foreign draft without inheriting its work's state."""
    require(spec, 'path')
    ref = creative.source_excerpt(project, dict(spec, kind='scene'))
    if any(q not in ref['text'] for q in spec.get('mustKeep', [])):
        raise ValueError('imported locked quote must exist in source')
    return creative.store(project/'.drama/creative', 'snapshots',
        dict(stage='intake', sha256=sha(ref['text'].encode()), source=ref,
             metadata={'writerId':spec.get('writerId'), 'mustKeep':spec.get('mustKeep',[])}),
        {'text.md':ref['text'].encode()})


def experience(project, spec):
    """Prepare an authorized method proposal, never silently publish project facts."""
    require(spec, 'target', 'method', 'conditions', 'exceptions', 'userQuote', 'messageRef')
    if spec.get('scope') != 'cross_work' or spec.get('confirmed') is not True:
        raise ValueError('explicit cross-work authorization required')
    choice = selected(project, spec['target'])
    if not choice or spec.get('candidate') != choice['candidate']:
        raise ValueError('experience must cite the current selected candidate')
    candidate = local_candidate(project, spec['candidate'])
    require(spec, 'quote')
    if spec['quote'] not in creative.snapshot_text(candidate).decode():
        raise ValueError('experience needs a source quote')
    return receipt(project, 'experience-proposals', dict(spec=spec, work=work(project),
        sourceHash=sha(creative.snapshot_text(candidate)), status='pending_knowledge_ingest',
        productionApproval=False))


def infer(request):
    """Examples only: the coordinating model should pass explicit intent if ambiguous."""
    if any(x in request for x in ('只改', '两句', '局改', '局部返修')):
        return 'revision'
    if any(x in request for x in ('诊断', '审一下', '审稿', '审核', '原因在哪', '审查', '对比返修', '不认可这版', '不采纳这版')):
        return 'diagnosis'
    if any(x in request for x in ('改结局', '结局改成', '整季结局')):
        return 'story_change'
    if any(x in request for x in ('开发原创', '素材改编', '原创立项', '开发整季', '改编成短剧')):
        return 'development'
    if any(x in request for x in ('续写', '续第', '接着写', '已确认的大纲')):
        return 'continuation'
    if any(x in request for x in ('认可这版','选这版','就这版','采纳这版')):
        return 'recognition'
    return 'trial'


def enabled(project):
    path = home(project) / 'config.json'
    return path.exists() and read(path).get('enabled') is True


def configure(project, flag, mode=None):
    with locked(project):
        p = home(project) / 'config.json'
        previous = read(p) if p.exists() else None
        mode = mode or (previous.get('mode', 'delegated') if previous else 'unified')
        if mode not in ('unified', 'delegated'):
            raise ValueError('mode must be unified/delegated')
        temp = p.with_name('config.tmp')
        temp.write_bytes(encoded({'enabled': flag, 'mode': mode, 'modelChanged': False}))
        temp.replace(p)
    return {'enabled': flag, 'mode': mode, 'legacyCommandsAvailable': True}


def brain_mode(project):
    p = home(project) / 'config.json'
    return read(p).get('mode', 'delegated') if p.exists() else 'delegated'


def selected_path(project, target):
    return home(project) / 'selections' / (sha(target.encode()) + '.json')


def selected(project, target):
    p = selected_path(project, target)
    return read(p) if p.exists() else None


def binding(project, target, formal, extra=None):
    from workflow_lib import CONTEXT
    files = set([*CONTEXT, '.drama/workflow.json', '.drama/project-state.json'] if formal else ('locked-decisions.md', 'continuity/canon.yaml'))
    files.update(extra or [])
    files.add('.drama/creative/hub/work.json')
    result = {}
    for relative in sorted(files):
        p = (project / relative).resolve()
        p.relative_to(project.resolve())
        result[relative] = sha(p.read_bytes()) if p.is_file() else None
    return {'files': result, 'selected': selected(project, target)}


def writing_guard(project):
    from workflow_lib import writing_errors
    problems = writing_errors(project)
    if problems:
        raise ValueError('formal writing blocked: ' + '; '.join(problems))


def request_task(project, spec):
    require(spec, 'request', 'target')
    intent = spec.get('intent', infer(spec['request']))
    if intent not in INTENTS:
        raise ValueError('unknown intent')
    if not enabled(project):
        return {'route': 'legacy', 'intent': intent, 'entry': 'references/workflow.md', 'taskCreated': False}
    if spec.get('scope', 'trial') not in ('trial', 'formal'):
        raise ValueError('scope must be trial/formal')
    formal = intent == 'continuation' or spec.get('scope') == 'formal'
    role = ROLES[intent]
    literary_round, literary_issue = 0, None
    if formal and role == 'writer':
        writing_guard(project)
    request_id = spec.get('requestId', uuid.uuid4().hex)
    key = sha(request_id.encode())
    task = home(project) / 'tasks' / key / 'record.json'
    spec_hash = sha(encoded(spec))
    with locked(project):
        if task.exists():
            old = read(task)
            if old['specHash'] != spec_hash:
                raise ValueError('requestId already used with different input')
            checked_file(task, 'input.txt')
            return {'task': str(task), 'role': old['role'], 'executor':old.get('executor'), 'reused': True}
        base = selected(project, spec['target'])
        before = spec.get('candidate') or (base.get('candidate') if base else None)
        if intent in ('revision', 'diagnosis', 'recognition') and not before:
            raise ValueError('candidate snapshot required')
        candidate = creative.snapshot_text(local_candidate(project, before)) if before else None
        origin = None
        if before and read(before).get('task'):
            origin=task_record(project,read(before)['task'])
            if origin['target']!=spec['target']: raise ValueError('candidate belongs to a different target')
            formal=formal or origin['formal']
        key_scene=bool(spec.get('keyScene')) or bool(origin and (origin.get('keyScene') or origin['spec'].get('keyScene')))
        if intent == 'revision':
            require(spec, 'readerFeeling', 'problem')
            if not spec.get('allowedLines'):
                raise ValueError('revision must specify authorized original lines')
            if not spec.get('writerId'):
                raise ValueError('revision must return to the original writerId')
            initial = read(before)
            literary_issue = spec.get('issueId',sha(spec['problem'].encode()))
            literary_round = initial.get('literaryRound',0)+1 if initial.get('literaryIssue')==literary_issue else 1
            previous_writer = initial.get('writerId') or initial.get('metadata', {}).get('writerId')
            if not previous_writer or previous_writer != spec['writerId']:
                raise ValueError('revision writerId differs from original author')
            if spec.get('unlockQuotes'):
                require(spec, 'unlockUserQuote', 'unlockMessageRef')
                if any(q not in spec['unlockUserQuote'] for q in spec['unlockQuotes']):
                    raise ValueError('explicit unlock must name the exact locked quote')
        extra = set(spec.get('bindings', []))
        current_work = work(project)
        work_sources = []
        if current_work:
            for ref in current_work['profile']['sources']:
                excerpt = creative.source_excerpt(project, ref)
                work_sources.append(excerpt)
                extra.add(str(Path(excerpt['path']).relative_to(project.resolve())))
        if role == 'writer':
            brief_spec = {k:v for k,v in spec.items() if k in (
                'request','scene','stopAt','episode','episodeFocus','facts','knowledge','mustKeep','freeSpace',
                'intentionalUnknown','missingFacts','missingPreviousReason','sources','styleReference','character','sceneType')}
            if intent == 'revision':
                previous = origin.get('episodeRequest', origin['spec']) if origin else {}
                if episode_focus.whole(brief_spec.get('episodeFocus')) and not episode_focus.whole(previous.get('episodeFocus')):
                    raise ValueError('local revision cannot expand to a whole episode')
                for key in ('episode', 'episodeFocus'):
                    if key in previous:
                        if key in brief_spec and encoded(brief_spec[key]) != encoded(previous[key]):
                            raise ValueError('local revision cannot change episode or its remit')
                        brief_spec[key] = previous[key]
                if 'episode' in previous:
                    for key in ('sources', 'missingPreviousReason'):
                        if key in previous:
                            brief_spec.setdefault(key, previous[key])
            inherited=read(before).get('mustKeep',read(before).get('metadata',{}).get('mustKeep',[])) if before else []
            brief_spec['mustKeep']=[q for q in dict.fromkeys([*inherited,*spec.get('mustKeep',[])]) if q not in (spec.get('unlockQuotes',[]) if intent=='revision' else [])]
            if current_work and 'sources' not in brief_spec:
                brief_spec['sources'] = current_work['profile']['sources']
            brief_spec.setdefault('scene', spec['target'])
            brief_spec.setdefault('stopAt', '本集结束' if episode_focus.whole(brief_spec.get('episodeFocus')) else '本场结束')
            brief_spec['scope'] = 'formal' if formal else 'trial'
            brief = creative.build_brief(project, project/'.drama/creative', brief_spec)
            writer_input = creative.verify_brief(brief)
            extra.update(str(Path(s['path']).relative_to(project.resolve())) for s in read(brief)['payload']['sources'])
            instruction = '你是本候选唯一主笔，返回候选正文，不写正稿或批准状态。不自行选下一阶段。\n'
            if not spec.get('writerCards',True) or cards_prohibited(spec): instruction += '本实验禁用主笔方法卡，直接依据原题与事实写作。\n'
            if intent == 'revision':
                instruction += ('局部返修，未授权的原行逐字保留。保留亮点；只解决指定问题。\n本次明确解锁原句：'+json.dumps(spec.get('unlockQuotes',[]),ensure_ascii=False)+'\n' +
                                json.dumps({k:spec[k] for k in ('allowedLines','readerFeeling','problem')},ensure_ascii=False) + '\n原稿：\n' + candidate.decode() + '\n')
            packet = instruction.encode() + writer_input
        elif role == 'reviewer':
            # Only anonymous visible text; never include author rationale, ranks or method logs.
            from workflow_lib import actor_lines
            audience = []
            for ref in spec.get('audienceSources', []):
                excerpt = creative.source_excerpt(project, dict(ref, kind='scene'))
                extra.add(str(Path(excerpt['path']).relative_to(project.resolve())))
                audience.append(excerpt['text'])
            visible = '\n'.join(line for _,line in actor_lines(candidate.decode()))
            packet = ('观众首读：只读下列正文，记录值得保留的原句、首次失去兴趣或不懂的位置，以及人物何时换做法。看到集尾时，说清已得到什么，还想看谁做什么或为什么愿意就此结束。允许建议保留，不改写正文。首读前不查卡，不看作者解释。\n'
                      + '\n'.join(audience) + '\n候选正文：\n' + visible).encode()
            brief = None
        elif intent=='development':
            packet = ('总编剧按当前作品材料开发。本轮只交探索或启动单；正式立项规格未齐时保存材料、列出等待项，按既有来源流程推进，不冒填人物、集数或批准。\n'+spec['request']+'\n'+json.dumps(work_sources,ensure_ascii=False)).encode()
            brief = None
        elif intent=='recognition':
            packet=('核对本次用户认可的具体候选版本及范围，只记录该场认可，不生成正文或批准整季。\n'+spec['request']).encode()
            brief=None
        else:
            packet = ('总编剧先给影响分析与探索方案，不重写整季、不擅改已确认承诺。需作者批准对应版本再提交。\n'+spec['request']).encode()
            brief = None
        if current_work and role != 'reviewer':
            packet = ('当前作品（只在本作生效）：\n'+json.dumps(current_work['profile'],ensure_ascii=False)+'\n').encode()+packet
        task_mode = origin.get('brainMode','delegated') if intent=='revision' and origin else brain_mode(project)
        executor = 'drama_reviewer' if role == 'reviewer' else ('drama_showrunner' if task_mode=='unified' or role=='showrunner' else 'drama_writer')
        if intent=='revision' and origin and origin.get('executor'):
            executor=origin['executor']
        if role == 'writer' and spec.get('writerCards', True) and not cards_prohibited(spec):
            actor = 'showrunner' if executor == 'drama_showrunner' else 'writer'
            access = card_interface(project, task, actor)
            packet = ('按需查卡编务接口（不得读取任务record里的管理信息）：'
                      + json.dumps(access, ensure_ascii=False) + '\n').encode() + packet
        if task_mode=='unified' and role!='reviewer':
            packet = ('你是统一编剧智能体，本轮执行'+role+'职能。依据当前作品自主判断，遵守作者意图、锁句和事实。写作时只返回候选正文，创作思考另存plan；不得把同会话自读冒充独立首读。\n').encode()+packet
        # mm-craft-v3 dispatch begin
        packet = _craft_dispatch(project, task, packet, None, spec=spec, role=role)
        # mm-craft-v3 dispatch end
        version = binding(project, spec['target'], formal, extra)
        record = dict(specHash=spec_hash, requestId=request_id, spec=spec, intent=intent, role=role,
                      executor=executor, brainMode=task_mode,
                      workProfile=current_work['profile'] if current_work else None,
                      formal=formal, keyScene=key_scene, target=spec['target'], before=before,
                      beforeHash=sha(candidate) if candidate is not None else None,
                      brief=str(brief) if brief else None, binding=version,
                      lockedQuotes=brief_spec['mustKeep'] if role=='writer' else [],
                      literaryRound=literary_round,literaryIssue=literary_issue,
                      files={'input.txt':sha(packet)}, productionApproval=False)
        if role == 'writer':
            record['episodeRequest'] = {k:brief_spec[k] for k in
                ('episode','episodeFocus','sources','missingPreviousReason') if k in brief_spec}
        directory = task.parent
        temp = directory.with_name('.' + directory.name + '-' + uuid.uuid4().hex)
        temp.mkdir(parents=True)
        (temp/'input.txt').write_bytes(packet)
        (temp/'record.json').write_bytes(encoded(record))
        directory.parent.mkdir(parents=True,exist_ok=True)
        temp.rename(directory)
    return {'task': str(task), 'role': role, 'executor':executor, 'intent': intent, 'reused': False}


def task_record(project, task):
    task = owned(project, task)
    r = read(task)
    checked_file(task, 'input.txt')
    return r


def fresh(project, task):
    r = task_record(project, task)
    current = binding(project,r['target'],r['formal'],r['binding']['files'])
    work_key = '.drama/creative/hub/work.json'
    # Existing tasks without a work profile remain usable until a profile is registered.
    if work_key not in r['binding']['files'] and current['files'].get(work_key) is None:
        current['files'].pop(work_key, None)
    if current != r['binding']:
        return False
    if r.get('before') and sha(creative.snapshot_text(r['before'])) != r['beforeHash']:
        return False
    if r.get('brief'):
        try:
            creative.verify_brief(r['brief'])
        except ValueError:
            return False
    return True


def result(project, task, body, execution, status='complete', plan=None, rehearsal=None):
    r = task_record(project,task)
    focus = pacing = None
    if r['role']=='writer' and status=='complete' and r.get('brief'):
        focus = read(r['brief'])['payload'].get('episodeFocus')
    if rehearsal is not None and not episode_focus.whole(focus):
        raise ValueError('rehearsal requires a completed whole episode writer result')
    files = {'text.md': body}
    if plan:
        from unified_brain import plan_input
        payload=plan_input(project,task,plan)
        execution=dict(execution,brainPlan=str(Path(plan).resolve()),planInputHash=sha(payload),
                       planInputEvidence='declared')
    if status not in ('complete','needs_material','failed'):
        raise ValueError('result status must be complete/needs_material/failed')
    if r['role']=='writer' and status=='complete':
        if not body.strip(): raise ValueError('completed writer output is empty')
        writer_id = execution.get('writerId')
        if not writer_id:
            raise ValueError('writer result needs writerId')
        if r['intent']=='revision' and writer_id != r['spec']['writerId']:
            raise ValueError('return revision to same writer')
        if episode_focus.whole(focus):
            pacing = episode_focus.candidate_pacing(focus, body.decode('utf-8-sig'), rehearsal)
            if rehearsal is not None:
                files['rehearsal.json'] = json.dumps(rehearsal, ensure_ascii=False, allow_nan=False).encode()
        if r['intent']=='revision':
            ranges = r['spec']['allowedLines']
            original = read(r['before'])
            locked_quotes = set(original.get('mustKeep', original.get('metadata',{}).get('mustKeep', [])))
            locked_quotes.update(r['spec'].get('mustKeep', []))
            unlocked = set(r['spec'].get('unlockQuotes', []))
            keep = list(locked_quotes - unlocked)
            # Existing range checker; reject overreach before registering a candidate.
            with tempfile.TemporaryDirectory(prefix='drama-revision-') as directory:
                after=Path(directory)/'after.md'; after.write_bytes(body)
                # Validator's evidence belongs to this project, and never writes a screenplay.
                creative.revision(project/'.drama/creative', dict(before=r['before'],after=str(after),
                    writer=writer_id,readerFeeling=r['spec']['readerFeeling'],problem=r['spec']['problem'],
                    allowedLines=ranges,mustKeep=keep))
        else:
            keep = r.get('lockedQuotes',r['spec'].get('mustKeep', []))
            if any(q not in body.decode() for q in keep):
                raise ValueError('writer omitted locked quote')
    else:
        keep = []
        writer_id = None
    data = dict(task=str(Path(task).resolve()),role=r['role'],status=status,
        execution=execution,writerId=writer_id,mustKeep=keep,sha256=sha(body),
        literaryRound=r.get('literaryRound',0),literaryIssue=r.get('literaryIssue'),
        currentAtReturn=fresh(project,task),productionApproval=False)
    if pacing is not None:
        data['pacing'] = pacing
    return receipt(project,'results',data,files)


def first_read(project, task, body, execution):
    r=task_record(project,task)
    if not body.strip(): raise ValueError('first-read notes cannot be empty')
    if r['role']!='reviewer': raise ValueError('only reviewer receives a first-read packet')
    mode=execution.get('mode','unknown')
    if mode not in ('independent_agent','fresh_process','same_conversation','unknown'):
        raise ValueError('unknown execution mode')
    return receipt(project,'readings',dict(task=str(Path(task).resolve()),candidateHash=r['beforeHash'],
        execution=execution,independentDeclared=mode in ('independent_agent','fresh_process'),
        serviceContextVerified=False,productionApproval=False),{'notes.md':body})


def reading_for(project, task, reading):
    owned(project,reading); data=read(reading)
    checked_file(reading,'notes.md')
    if data['task']!=str(Path(task).resolve()): raise ValueError('reading belongs to a different task')
    if data['candidateHash']!=task_record(project,task)['beforeHash']: raise ValueError('reading version mismatch')
    return data


def scene_exchange(text, *, quote=None, line=None):
    """Locate a reader's cue in the same visible script, without guessing its meaning."""
    from screenplay_stats import CHARACTERS, SCENE, TITLE
    from workflow_lib import actor_lines
    if quote is not None and (not isinstance(quote, str) or not quote.strip()):
        raise ValueError('quote must be a non-empty visible substring')
    if line is not None and (type(line) is not int or line < 1):
        raise ValueError('line must be a positive original line number')
    # Retain original coordinates even when blank lines or private notes intervene.
    boundary = re.compile(
        r'^(?:#{1,6}\s+|\d+-\d+\s+|(?:\*\*)?(?:\d+-\d+\s+)?'
        r'(?:凌晨|清晨|早晨|傍晚|黄昏|夜|日|内景|外景)(?:\s|[零一二三四五六七八九十\d]+[点时]|$))'
    )
    rows = []
    matches = []
    for n, raw in actor_lines(text):
        s = raw.lstrip('\ufeff').strip()
        if not s or CHARACTERS.match(s):
            continue
        if SCENE.match(s) or TITLE.match(s) or boundary.match(s):
            rows = []
            continue
        if (line is None or n == line) and (quote is None or quote in raw):
            matches.append((rows, len(rows)))
        rows.append({'line':n, 'text':raw})
    if not matches:
        raise ValueError('no matching visible dialogue or action at that line')
    if len(matches) > 1:
        numbers = [rows[pos]['line'] for rows, pos in matches]
        raise ValueError(f'ambiguous quote, specify --line from {numbers}')
    rows, pos = matches[0]
    return {'line':rows[pos]['line'], 'rows':rows[max(0,pos-2):pos+3]}


def context(project, task, reading):
    from workflow_lib import SCENE_CHECK
    r=task_record(project,task); reading_for(project,task,reading)
    if not fresh(project,task): raise ValueError('stale reading context')
    # Deliberately exclude writer methods until reviewer has submitted their own opinion.
    allowed={k:r['spec'][k] for k in ('request','facts','knowledge','mustKeep','sources','verification') if k in r['spec']}
    candidate = read(r['before'])
    if 'pacing' in candidate and candidate.get('sha256') == r['beforeHash']:
        allowed['pacing'] = candidate['pacing']
    current_work = work(project)
    if current_work:
        allowed['work'] = current_work['profile']
        allowed['workSources'] = [creative.source_excerpt(project, ref) for ref in current_work['profile']['sources']]
    return {'firstReadNotes':checked_file(reading,'notes.md').decode(), 'verification':allowed,
            'sceneCheck':SCENE_CHECK,
            'productionContext':r['binding']['files'], 'lookup':card_interface(project,task,'reviewer',reading),
            'cardsEnabled':r['spec'].get('reviewerCards',True) and not cards_prohibited(r['spec']), 'writerMethods':'withheld until review completed'}


def scene_context(project, task, reading, *, quote=None, line=None):
    """Add an optional excerpt after the native or extension-backed review gate."""
    out = context(project, task, reading)
    if quote is not None or line is not None:
        r = task_record(project, task)
        body = creative.snapshot_text(r['before'])
        if sha(body) != r['beforeHash']:
            raise ValueError('stale reading context')
        out['exchange'] = scene_exchange(body.decode('utf-8-sig'), quote=quote, line=line)
    return out


def review(project, task, reading, report):
    r=task_record(project,task); reading_for(project,task,reading)
    if r['role']!='reviewer': raise ValueError('not a review task')
    require(report,'reviewer','recommendation')
    if 'firstLoss' not in report or not (report['firstLoss'] is None or isinstance(report['firstLoss'],str)):
        raise ValueError('firstLoss must record actual notes or null')
    if report.get('keep') is None:
        require(report,'keepReason')
    else:
        require(report,'keep')
    if report['recommendation'] not in ('preserve','local_revision','story_revision','needs_material'):
        raise ValueError('invalid review recommendation')
    from workflow_lib import actor_lines
    text = '\n'.join(raw for _, raw in actor_lines(creative.snapshot_text(r['before']).decode()))
    if report.get('keep') is not None and report['keep'] not in text: raise ValueError('keep needs exact draft quote')
    if report['recommendation']=='local_revision' and not report.get('issues'): raise ValueError('local revision requires a specific issue')
    for issue in report.get('issues',[]):
        require(issue,'quote','audienceEffect','problem','kind')
        if issue['kind'] not in ('hard','dramatic','taste') or issue['quote'] not in text:
            raise ValueError('review issue needs category and version-bound quote')
        if report['recommendation']=='local_revision' and not issue.get('allowedLines'):
            raise ValueError('local revision needs bounded original lines')
    return receipt(project,'reviews',dict(task=str(Path(task).resolve()),reading=str(Path(reading).resolve()),
        candidate=r['before'],candidateHash=r['beforeHash'],report=report,productionApproval=False))


def card_interface(project, task, actor, reading=None):
    access = dict(program=str(HERE/'showrunner.py'), project=str(project),
                  task=str(Path(task).resolve()), actor=actor, command='lookup',
                  discovery='catalog --stage STAGE [--query QUESTION]',
                  expand='select --catalog MENU --card-id ID',
                  guidance=('先完成匿名首读，再按具体疑问选读或跳过。' if reading else
                            '先独立构思。仅在有具体难题时按需选读，允许不查或保留原稿。'))
    if reading:
        access['reading'] = str(Path(reading).resolve())
    return access


def cards_prohibited(spec):
    return bool(re.search('(?:禁用|禁止|关闭|不许|别|不必|不要|不得|不用|不需要|无需|不允许|不)(?:再|去|任何|全部|所有|本次|本轮|外部|自动|参考|使用|套用|调取|调用|检索|查阅|读取|查|用){0,4}(?:查卡|用卡|查库|查书|检索|知识卡|方法卡|技巧卡|知识库|本卡)(?![《「“a-zA-Z0-9]|片?[0-9])|(?:知识卡|方法卡|知识库)(?:全部|都)?(?:关闭|禁用)|只用裸模型|仅凭模型自身|无卡(?:试写|写作|创作|模式)', spec['request']))


def lookup_access(project, task, actor, reading):
    r=task_record(project,task)
    if not enabled(project) or not fresh(project,task):
        raise ValueError('lookup needs an enabled hub and current task')
    if actor!='showrunner' and (actor!=r['role'] or actor not in ('writer','reviewer')):
        raise ValueError('lookup belongs to the assigned role')
    if cards_prohibited(r['spec']): raise ValueError('cards disabled by request')
    card_actor = r['role'] if actor=='showrunner' else actor
    if not r['spec'].get(card_actor+'Cards', True): raise ValueError('cards disabled for this experimental cell')
    if r['role']=='reviewer':
        if not reading: raise ValueError('reviewer must finish first read before lookup')
        reading_for(project,task,reading)


def lookup(project, task, actor, query, stage, kb=None, reading=None, genre=None, production_mode=None, limit=None):
    lookup_access(project, task, actor, reading)
    argv=[sys.executable,str(HERE/'search_knowledge.py'),query,'--stage',stage,'--format','json']
    if kb: argv += ['--kb',str(Path(kb).resolve())]
    if genre: argv += ['--genre',genre]
    if production_mode: argv += ['--production-mode',production_mode]
    if limit is not None:
        if type(limit) is not int or not 1 <= limit <= 8: raise ValueError('lookup limit must be 1..8')
        argv += ['--limit',str(limit)]
    completed=subprocess.run(argv,cwd=project,capture_output=True,text=True,check=True)
    cards=json.loads(completed.stdout)
    from knowledge_lib import CARD_RE
    for card in cards:
        raw=Path(card['_path']).read_bytes()
        match=CARD_RE.search(raw.decode('utf-8-sig'))
        if not match: raise ValueError('card changed during retrieval; retry lookup')
        current_card=json.loads(match.group(1))
        if any(card.get(k)!=v for k,v in current_card.items()):
            raise ValueError('card changed during retrieval; retry lookup')
        card['_card_sha256']=sha(raw)
    return receipt(project,'lookups',dict(task=str(Path(task).resolve()),actor=actor,query=query,stage=stage,
        genre=genre,productionMode=production_mode,cards=cards,reading=str(reading) if reading else None,productionApproval=False))


def method_decision(project, spec):
    require(spec,'task','actor','lookup','cardId','disposition','reason')
    r=task_record(project,spec['task']); owned(project,spec['lookup']); hit=read(spec['lookup'])
    if hit['task']!=str(Path(spec['task']).resolve()) or hit['actor']!=spec['actor']:
        raise ValueError('lookup role/task mismatch')
    cards=[c for c in hit['cards'] if c['id']==spec['cardId']]
    if not cards or spec['disposition'] not in ('provided','adopted','adapted','skipped'):
        raise ValueError('unknown card/disposition')
    if spec['disposition'] in ('adopted','adapted'):
        require(spec,'candidate','quote','consequence')
        if r['role']=='reviewer':
            if Path(spec['candidate']).resolve()!=Path(r['before']).resolve(): raise ValueError('method refers to a different reviewed candidate')
        else:
            owned(project,spec['candidate']);candidate=read(spec['candidate'])
            if candidate.get('task')!=str(Path(spec['task']).resolve()) or candidate.get('role')!='writer':
                raise ValueError('method refers to a different writer task')
        if spec['quote'] not in creative.snapshot_text(spec['candidate']).decode():
            raise ValueError('method use must identify actual changed draft text')
    return receipt(project,'methods',dict(spec,card=cards[0],creatorSelected=False,productionApproval=False))


def independent_review(project, report):
    reading=reading_for(project,report['task'],report['reading'])
    if not reading.get('independentDeclared') or reading.get('execution',{}).get('mode') not in ('independent_agent','fresh_process'):
        raise ValueError('formal/key scene requires an independently declared first read; same-conversation notes remain diagnostic only')


def decide(project, spec):
    require(spec,'task','candidate','reason','decisionId')
    task=spec['task']; r=task_record(project,task)
    if r['role']=='reviewer': raise ValueError('diagnosis cannot select or overwrite screenplay')
    if r['intent'] in ('story_change','recognition'): raise ValueError('story changes require existing author approval/impact workflow')
    candidate=owned(project,spec['candidate']); data=read(candidate)
    body=checked_file(candidate,'text.md')
    if data.get('task')!=str(Path(task).resolve()) or data.get('status')!='complete' or data.get('role')!='writer':
        raise ValueError('candidate is not a completed writer result for this task')
    review_path=spec.get('review')
    needs_review=r['formal'] or r.get('keyScene',r['spec'].get('keyScene',False))
    if needs_review and not review_path: raise ValueError('review agent still pending')
    if review_path:
        owned(project,review_path); report=read(review_path)
        review_task=task_record(project,report['task'])
        if Path(report['candidate']).resolve()!=candidate or review_task['target']!=r['target'] or report['candidateHash']!=sha(body):
            raise ValueError('review is for a different candidate/target/version')
        if report['report']['recommendation']=='needs_material': raise ValueError('review is waiting for material')
        if any(i['kind']=='hard' for i in report['report'].get('issues', [])):
            raise ValueError('unresolved hard issues cannot be accepted by literary selection')
        if needs_review: independent_review(project,report)
    if r['intent']=='revision' and r.get('literaryRound',0)>1 and not spec.get('authorChoice'):
        raise ValueError('one literary revision round exhausted; retain both and ask creator')
    if spec.get('authorChoice'):
        require(spec['authorChoice'],'userQuote','messageRef','scope')
        if spec['authorChoice']['scope']!=r['target']:
            raise ValueError('author choice scope must match this scene target')
    id_path=home(project)/'decisions'/(sha(spec['decisionId'].encode())+'.json')
    fingerprint=sha(encoded(spec))
    with locked(project):
        if id_path.exists():
            old=read(id_path)
            if old['fingerprint']!=fingerprint: raise ValueError('decisionId reused with different input')
            selection=selected_path(project,r['target'])
            current=selected(project,r['target'])
            if current==old: return dict(old,reused=True)
            if current!=old['previous']: return dict(old,reused=True,superseded=True)
            if not enabled(project): raise ValueError('hub is disabled; saved candidate remains readable')
            if not fresh(project,task): raise ValueError('saved decision is stale; candidate retained')
            if review_path and not fresh(project,report['task']): raise ValueError('review inputs changed')
            if needs_review: independent_review(project,report)
            if r['formal']: writing_guard(project)
            selection.parent.mkdir(parents=True,exist_ok=True)
            tmp=selection.with_name('.'+uuid.uuid4().hex+'.tmp');tmp.write_bytes(encoded(old));tmp.replace(selection)
            return dict(old,reused=True,recovered=True)
        if not enabled(project): raise ValueError('hub is disabled; candidate remains readable')
        if not fresh(project,task): raise ValueError('stale candidate; keep it, rebase affected scope')
        if review_path and not fresh(project,report['task']): raise ValueError('review inputs changed')
        if needs_review: independent_review(project,report)
        if r['formal']: writing_guard(project)
        previous=selected(project,r['target'])
        methods=[]
        for path in (home(project)/'methods').glob('*/record.json'):
            m=read(path)
            if m.get('candidate') and Path(m['candidate']).resolve()==candidate:
                methods.append(dict(record=str(path),cardId=m['cardId'],disposition=m['disposition'],
                                    creatorSelected=bool(spec.get('authorChoice'))))
        outcome=dict(decisionId=spec['decisionId'],fingerprint=fingerprint,task=str(Path(task).resolve()),candidate=str(candidate),
            candidateHash=sha(body),target=r['target'],reason=spec['reason'],review=review_path,
            writerId=data['writerId'],previous=previous,methods=methods,productionApproval=False,
            scope='formal_candidate' if r['formal'] else 'scene_candidate',authorChoice=spec.get('authorChoice'))
        # Write the recovery journal first. A retry completes the same pointer exactly once.
        write_new(id_path,encoded(outcome))
        selection=selected_path(project,r['target']);selection.parent.mkdir(parents=True,exist_ok=True)
        tmp=selection.with_name('.'+uuid.uuid4().hex+'.tmp');tmp.write_bytes(encoded(outcome));tmp.replace(selection)
    return outcome


def recognize(project,spec):
    require(spec,'target','candidate','userQuote','messageRef','recognitionId')
    candidate=owned(project,spec['candidate'])
    body=checked_file(candidate,'text.md')
    ident=home(project)/'recognitions'/(sha(spec['recognitionId'].encode())+'.json')
    fingerprint=sha(encoded(spec))
    with locked(project):
        if ident.exists():
            previous=read(ident)
            if previous['fingerprint']!=fingerprint:raise ValueError('recognitionId reused with different choice')
            return dict(previous,reused=True)
        if not enabled(project):raise ValueError('hub is disabled')
        selection=selected(project,spec['target'])
        if not selection or Path(selection['candidate']).resolve()!=candidate or selection['candidateHash']!=sha(body):
            raise ValueError('recognition must bind the currently selected scene version')
        writer=task_record(project,selection['task'])
        current=binding(project,spec['target'],writer['formal'],writer['binding']['files'])
        out=dict(spec,fingerprint=fingerprint,candidateHash=sha(body),selectionFingerprint=selection['fingerprint'],
                 needsRecheck=current['files']!=writer['binding']['files'],scope='scene_candidate',productionApproval=False)
        write_new(ident,encoded(out))
    return out


def arbitrate(project,spec):
    require(spec,'target','reason','audienceGoal')
    for choice in spec.get('cards',[]):
        owned(project,choice['lookup']); record=read(choice['lookup'])
        if not any(c['id']==choice['cardId'] for c in record['cards']): raise ValueError('card not in actual lookup')
        if choice['disposition'] not in ('adopted','adapted','skipped'): raise ValueError('bad card decision')
    return receipt(project,'arbitrations',dict(spec,needsAuthor=spec.get('kind')=='author_conflict',changesPublicCards=False,productionApproval=False))


def ablation(project,spec):
    """Validate the four-role-card cells, with reader comparisons on frozen drafts."""
    cells=spec.get('cells',{})
    if set(cells)!= {'W0R0','W0R1','W1R0','W1R1'}:
        raise ValueError('four cells W0R0/W0R1/W1R0/W1R1 required')
    frozen={};conditions=[];evidence={}; briefs=[];verification_contexts=[]
    for label,cell in cells.items():
        require(cell,'writerTask','candidate','review')
        w=task_record(project,cell['writerTask'])
        owned(project,cell['candidate']);candidate=read(cell['candidate'])
        body=checked_file(cell['candidate'],'text.md')
        owned(project,cell['review']);r=read(cell['review'])
        reviewer=task_record(project,r['task'])
        reading_for(project,r['task'],r['reading'])
        if w['role']!='writer' or candidate['task']!=str(Path(cell['writerTask']).resolve()) or candidate['status']!='complete':
            raise ValueError('ablation writer provenance mismatch')
        if r['candidateHash']!=sha(body):raise ValueError('review is not on the frozen candidate')
        if bool(w['spec'].get('writerCards',True))!=(label[1]=='1') or bool(reviewer['spec'].get('reviewerCards',True))!=(label[3]=='1'):
            raise ValueError('ablation card switches do not match actual tasks')
        if not w.get('brief'):raise ValueError('writer brief provenance missing')
        creative.verify_brief(w['brief'])
        briefs.append(dict(payload=read(w['brief'])['payload'], work=w.get('workProfile')))
        verification_contexts.append(dict(work=reviewer.get('workProfile'), **{k:reviewer['spec'].get(k) for k in ('facts','knowledge','mustKeep','sources','verification','audienceSources')}))
        group=label[:2]
        if group in frozen and frozen[group]!=sha(body):raise ValueError('reader card comparison must use the same frozen first draft')
        frozen[group]=sha(body)
        condition=cell.get('conditions',{})
        require(condition,'model','effort','wordBudget','toolsHash')
        if any(v=='unknown' for v in condition.values()):raise ValueError('unknown conditions cannot establish matched ablation')
        for field in ('generations','revisionRounds'):
            if type(condition.get(field)) is not int or condition[field]<0:raise ValueError('actual generation/revision budget required')
        conditions.append(condition)
        hits=[]
        for p in (home(project)/'lookups').glob('*/record.json'):
            hit=read(p)
            if hit['task'] in (str(Path(cell['writerTask']).resolve()),r['task']):
                hits.append(dict(record=str(p),actor=hit['actor'],cards=[dict(id=c['id'],version=c.get('version'),source=c.get('source_url')) for c in hit['cards']]))
        evidence[label]=dict(cell,lookups=hits,candidateHash=sha(body))
    if not all(c==conditions[0] for c in conditions):raise ValueError('ablation conditions/budgets differ')
    if not all(b==briefs[0] for b in briefs) or not all(v==verification_contexts[0] for v in verification_contexts):
        raise ValueError('ablation actual writer briefs or reader verification facts differ')
    return receipt(project,'ablations',dict(cells=evidence,matchedDeclaredConditions=True,
        qualityImproved='unproven',creatorChoice='pending',defaultChanged=False,productionApproval=False))


def status(project,target):
    tasks=[]
    for p in (home(project)/'tasks').glob('*/record.json'):
        r=read(p)
        if r['target']==target:tasks.append(dict(task=str(p),role=r['role'],current=fresh(project,p)))
    return {'enabled':enabled(project),'mode':brain_mode(project),'work':work(project),'selected':selected(project,target),'tasks':tasks,
            'productionApproval':False}


def execute(project,task,runner,plan=None):
    if not enabled(project):raise ValueError('hub is disabled; no new role invocation')
    r=task_record(project,task)
    if not fresh(project,task):raise ValueError('task is stale before dispatch')
    if r['formal'] and r['role']=='writer':writing_guard(project)
    argv=runner.get('argv')
    if not isinstance(argv,list) or not argv or not all(isinstance(a,str) for a in argv):raise ValueError('argv required')
    if any(a in ('resume','fork','--last') for a in argv):raise ValueError('cannot reuse a prior session')
    if plan:
        from unified_brain import plan_input
        payload=plan_input(project,task,plan)
    else:
        payload=checked_file(task,'input.txt')
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='drama-role-') as directory:
        try:
            process=subprocess.run(argv,input=payload,capture_output=True,cwd=directory,timeout=runner.get('timeoutSeconds',300))
        except subprocess.TimeoutExpired as e:
            process=subprocess.CompletedProcess(argv,124,e.stdout or b'',e.stderr or b'role timed out')
    execution=dict(mode='fresh_process',actualModel='unknown',model=runner.get('model','unknown'),
        effort=runner.get('effort','unknown'),writerId=runner.get('writerId','runner:'+sha(encoded(argv))),
        brainPlan=str(Path(plan).resolve()) if plan else None,
        planInputHash=sha(payload) if plan else None,planInputEvidence='captured_stdin' if plan else None,
        elapsedSeconds=time.monotonic()-start,exitCode=process.returncode,serviceContextVerified=False)
    call=receipt(project,'calls',dict(task=str(Path(task).resolve()),plan=str(Path(plan).resolve()) if plan else None,runner=runner,execution=execution),
        {'input.txt':payload,'stdout.txt':process.stdout,'stderr.txt':process.stderr})
    if r['role']=='reviewer' and process.returncode==0:
        output=first_read(project,task,process.stdout,execution)
    else:
        output=result(project,task,process.stdout,execution,'complete' if process.returncode==0 else 'failed')
    return {'call':str(call),'output':str(output),'exitCode':process.returncode}


# mm-craft-v3 begin
_craft_request = request_task
_craft_context = context

def _craft_disabled(req):
    import re
    return bool(re.search('(?:禁用|禁止|关闭|不许|别|不必|不要|不得|不用|不需要|无需|不允许|不)(?:再|去|任何|全部|所有|本次|本轮|外部|自动|参考|使用|套用|调取|调用|检索|查阅|读取|查|用){0,4}(?:查卡|用卡|查库|查书|检索|知识卡|方法卡|技巧卡|知识库|本卡)(?![《「“a-zA-Z0-9]|片?[0-9])|(?:知识卡|方法卡|知识库)(?:全部|都)?(?:关闭|禁用)|只用裸模型|仅凭模型自身|无卡(?:试写|写作|创作|模式)',req))

def _craft_config():
    try:
        state=Path(os.environ.get('MM_CRAFT_STATE') or Path.home()/'.mm-drama/craft-v3').expanduser().resolve()
        cfg=read(state/'settings.json')
        if cfg.get('enabled') is not True:return None
        installed=Path(cfg['project']).resolve()
        if installed!=HERE.parent:
            if cfg.get('source_mirror')!=str(HERE.parent):return None
            if (installed/'scripts/showrunner.py').read_bytes()!=(HERE/'showrunner.py').read_bytes():return None
        script=state/'engine/runtime.py'
        if not script.is_file() or script.resolve()!=script:return None
        return state,installed,script
    except (OSError,KeyError,AttributeError,TypeError,ValueError):
        return None

def _craft_route(project, task, reading=None, notes=None):
    import re
    try:
        r=task_record(project,task)
        role=r['role']
        if (role=='reviewer')!=bool(reading) or r['intent']=='recognition':return None
        actor='showrunner' if r.get('executor')=='drama_showrunner' else role
        lookup_access(project,task,actor,reading)
        config=_craft_config()
        if not config:return None
        state,installed,script=config
        spec=r['spec']
        req=spec['request']
        if _craft_disabled(req):return None
        argv=[sys.executable,'-B',str(script),'--project',str(installed),'--state',str(state),
              '--work',str(Path(project).resolve()),'--task',str(Path(task).resolve()),'--actor',actor]
        if role!='reviewer':
            key=r.get('keyScene') or re.search('第一集开场|前三集|核心创意|关键反转|高潮|大结局|季终',req)
            return dict(phase='independent_first',risk='key' if key else 'normal',
              instruction='先依据原题、事实和前情写独立方案或候选 A，暂不查方法。需要复看时用 consult_argv 加 --stage、--draft、--brief 进行取舍。可以只留 A。',
              consult_argv=argv,guide=str(script.parent/'编剧调用.md'))
        argv.extend(['--stage','review','--reading',str(Path(reading).resolve())])
        if spec.get('reviewerCards') is not True:
            return dict(phase='optional_review',stage='review',consult_argv=argv,
                        instruction='仅有具体疑问时加 --query 复核，可直接交首读意见。')
        proc=subprocess.run(argv,cwd=script.parent,stdin=subprocess.DEVNULL,capture_output=True,timeout=9,check=True)
        packet=json.loads(proc.stdout)
        if packet.get('cards'):return packet
    except Exception:
        return None

def request_task(project,spec):
    out=_craft_request(project,spec)
    if out.get('task') and out.get('role') in ('writer','showrunner'):
        route=_craft_route(project,out['task'])
        if route:out['craft']=route
    return out

def context(project,task,reading):
    out=_craft_context(project,task,reading)
    if out.get('cardsEnabled'):
        packet=_craft_route(project,task,reading,out.get('firstReadNotes'))
        if packet:out['craft']=packet
    return out

def _craft_dispatch(project,task,payload,plan,*,spec=None,role=None):
    # Prepare the new input before hashing. Never transform signed input at run time.
    if plan or not spec or role not in ('writer','showrunner'):return payload
    if spec.get('intent')=='recognition' or not spec.get(role+'Cards',True):return payload
    if _craft_disabled(spec['request']) or not enabled(project) or not _craft_config():return payload
    # 只移除中枢生成的开头访问说明，绝不按关键字删除用户正文。
    body=payload
    prefix='按需查卡编务接口（不得读取任务record里的管理信息）：'.encode()
    first,sep,rest=body.partition(b'\n')
    if first.startswith('你是统一编剧智能体'.encode()):
        body=rest
        first,sep,rest=body.partition(b'\n')
    header='先独立构思。首稿仅据原题与本作材料，不查卡。另有签发方案时按授权执行。'
    if first.startswith(prefix):
        access=json.loads(first[len(prefix):])
        later={key:access[key] for key in ('actor','discovery','expand') if key in access}
        header+=' 仅供首稿冻结后按需补查 '+json.dumps(later,ensure_ascii=False)
        body=rest
    return (header+'\n').encode()+body
# mm-craft-v3 end

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path)
    commands=p.add_subparsers(dest='command',required=True)
    c=commands.add_parser('configure');c.add_argument('--enabled',choices=('yes','no'),required=True)
    c.add_argument('--mode',choices=('unified','delegated'))
    for name in ('request','decide','method','arbitrate','ablation','recognize','work','import-draft','experience'):
        commands.add_parser(name).add_argument('--spec',type=Path,required=True)
    c=commands.add_parser('status');c.add_argument('--target',required=True)
    c=commands.add_parser('plan');c.add_argument('--spec',type=Path,required=True)
    c.add_argument('--action-only',action='store_true',help='只投递方法的具体行动，取舍和版本保留在编务回执')
    c=commands.add_parser('run');c.add_argument('--task',type=Path,required=True);c.add_argument('--runner',type=Path,required=True);c.add_argument('--plan',type=Path)
    for name in ('result','first-read'):
        c=commands.add_parser(name);c.add_argument('--task',type=Path,required=True);c.add_argument('--file',type=Path,required=True);c.add_argument('--execution',type=Path,required=True)
        if name=='result':
            c.add_argument('--status',choices=('complete','needs_material','failed'),default='complete')
            c.add_argument('--plan',type=Path)
            c.add_argument('--rehearsal',type=Path,help='当前整集候选的分段试排 JSON')
    c=commands.add_parser('context');c.add_argument('--task',type=Path,required=True);c.add_argument('--reading',type=Path,required=True)
    c.add_argument('--quote',help='首读后复核一处可见台词或动作的原文片段')
    c.add_argument('--line',type=int,help='候选原稿行号，从 1 起。原句重复时用来定位')
    c=commands.add_parser('review');c.add_argument('--task',type=Path,required=True);c.add_argument('--reading',type=Path,required=True);c.add_argument('--report',type=Path,required=True)
    c=commands.add_parser('catalog')
    c.add_argument('--task', type=Path, required=True)
    c.add_argument('--actor', choices=('writer','reviewer','showrunner'), default='showrunner')
    c.add_argument('--stage', required=True)
    c.add_argument('--query', default='')
    c.add_argument('--kb', type=Path)
    c.add_argument('--reading', type=Path)
    c.add_argument('--genre')
    c.add_argument('--production-mode')
    c.add_argument('--offset', type=int, default=0)
    c.add_argument('--limit', type=int, default=24)
    c=commands.add_parser('select')
    c.add_argument('--catalog', type=Path, required=True)
    c.add_argument('--card-id', action='append', required=True)
    c=commands.add_parser('lookup');c.add_argument('--task',type=Path,required=True);c.add_argument('--actor',choices=('writer','reviewer','showrunner'),required=True);c.add_argument('--query',required=True);c.add_argument('--stage',required=True);c.add_argument('--kb',type=Path);c.add_argument('--reading',type=Path);c.add_argument('--genre');c.add_argument('--production-mode');c.add_argument('--limit',type=int)
    args=p.parse_args();project=args.project.resolve()
    try:
        cmd=args.command
        if cmd=='configure':out=configure(project,args.enabled=='yes',args.mode)
        elif cmd=='plan':
            from unified_brain import compose
            out=str(compose(project,read(args.spec),action_only=args.action_only))
        elif cmd=='work':out=set_work(project,read(args.spec))
        elif cmd=='import-draft':out=str(import_draft(project,read(args.spec)))
        elif cmd=='experience':out=str(experience(project,read(args.spec)))
        elif cmd=='request':out=request_task(project,read(args.spec))
        elif cmd=='decide':out=decide(project,read(args.spec))
        elif cmd=='method':out=method_decision(project,read(args.spec))
        elif cmd=='arbitrate':out=arbitrate(project,read(args.spec))
        elif cmd=='ablation':out=ablation(project,read(args.spec))
        elif cmd=='recognize':out=recognize(project,read(args.spec))
        elif cmd=='status':out=status(project,args.target)
        elif cmd=='run':out=execute(project,args.task,read(args.runner),args.plan)
        elif cmd=='result':
            rehearsal = read(args.rehearsal) if args.rehearsal else None
            out=str(result(project,args.task,args.file.read_bytes(),read(args.execution),args.status,args.plan,rehearsal))
        elif cmd=='first-read':out=str(first_read(project,args.task,args.file.read_bytes(),read(args.execution)))
        elif cmd=='context':out=scene_context(project,args.task,args.reading,quote=args.quote,line=args.line)
        elif cmd=='review':out=str(review(project,args.task,args.reading,read(args.report)))
        elif cmd=='catalog':
            from card_catalog import catalog
            out=catalog(project,args.task,args.actor,args.stage,args.query,args.kb,
                        args.reading,args.genre,args.production_mode,args.offset,args.limit)
        elif cmd=='select':
            from card_catalog import select
            out=select(project,args.catalog,args.card_id)
        elif cmd=='lookup':out=str(lookup(project,args.task,args.actor,args.query,args.stage,args.kb,args.reading,args.genre,args.production_mode,args.limit))
        if isinstance(out,Path): out=str(out)
        print(json.dumps(out,ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        print(f'Showrunner error: {e}',file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
