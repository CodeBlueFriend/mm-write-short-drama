#!/usr/bin/env python3
"""Opt-in creative workflow: bounded briefs, immutable evidence and anonymous selection.

This tool never approves a screenplay or changes the production model.
"""
from __future__ import annotations
import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import episode_focus


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def required(obj, *fields):
    for field in fields:
        if not isinstance(obj.get(field), str) or not obj[field].strip():
            raise ValueError(f'{field} must be a nonempty string')


def store(root, kind, data, files=None):
    directory = root / kind / uuid.uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in (files or {}).items():
        (directory / name).write_bytes(content)
    record = dict(data, schemaVersion='1.0.0', createdAt=datetime.now(timezone.utc).isoformat())
    (directory / 'record.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
    return directory / 'record.json'


def snapshot(root, stage, path, metadata):
    content = Path(path).read_bytes()
    return store(root, 'snapshots', dict(stage=stage, sha256=digest(content), metadata=metadata), {'text.md':content})


def snapshot_text(record):
    record = Path(record)
    data = read_json(record)
    content = record.with_name('text.md').read_bytes()
    if digest(content) != data['sha256']:
        raise ValueError('snapshot was modified')
    return content


def source_excerpt(project, spec):
    project=project.resolve()
    required(spec, 'path', 'kind')
    if spec['kind'] not in ('previous', 'scene', 'original'):
        raise ValueError('source kind must be previous/scene/original')
    path = (project / spec['path']).resolve()
    path.relative_to(project)
    if any(p in ('reviews', '.drama', 'context-packs') for p in path.relative_to(project).parts):
        raise ValueError('management/review material is not a writer source')
    content = path.read_bytes()
    source = content.decode('utf-8-sig')
    lines = source.splitlines(keepends=True)
    start, end = spec.get('start', 1), spec.get('end', len(lines))
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        raise ValueError('invalid source line range')
    excerpt=''.join(lines[start-1:end])
    if spec['kind'] in ('previous','scene'):
        from workflow_lib import actor_lines
        # The selection can begin inside a hidden section or multiline comment.
        visible = {number for number, _ in actor_lines(source)}
        if (any(n not in visible for n in range(start, end+1))
                or re.search(r'^\s*#{1,6}\s*(本集控制信息|本集连续性更新|改编记录)',excerpt,re.M)):
            raise ValueError('writer excerpt contains maintenance or hidden comments; select clean scene lines')
    return dict(path=str(path), sha256=digest(content), start=start, end=end,
                kind=spec['kind'], text=excerpt)


def build_brief(project, root, spec):
    required(spec, 'request', 'scene', 'stopAt')
    scope = spec.get('scope', 'formal' if (project/'.drama/project-state.json').exists() else 'trial')
    if scope not in ('formal','trial'): raise ValueError('scope must be formal/trial')
    if scope == 'formal':
        from workflow_lib import writing_errors
        errors=writing_errors(project)
        if errors: raise ValueError('formal writing blocked: '+ '; '.join(errors))
    episode = spec.get('episode', 1)
    if type(episode) is not int or episode < 1:
        raise ValueError('episode must be positive')
    sources = [source_excerpt(project, s) for s in spec.get('sources', [])]
    if episode > 1 and not any(s['kind']=='previous' for s in sources):
        previous = project / 'episodes' / f'EP{episode-1:03d}.md'
        if previous.exists():
            lines = previous.read_text(encoding='utf-8-sig').splitlines(keepends=True)
            starts = [i+1 for i,line in enumerate(lines) if re.match(r'^\s*(?:#{1,6}\s*)?\d+-\d+\s',line)]
            if not starts:
                raise ValueError('cannot locate previous scene; specify exact previous source lines')
            end=next((i for i in range(starts[-1],len(lines)) if re.match(r'^\s*#{1,6}\s+',lines[i])),len(lines))
            sources.append(source_excerpt(project,dict(path=str(previous.relative_to(project)),kind='previous',start=starts[-1],end=end)))
        elif not spec.get('missingPreviousReason'):
            raise ValueError('previous scene missing; provide missingPreviousReason, never invent it')
    method = spec.get('method')
    if method:
        required(spec,'difficulty')
        required(method,'path')
        from knowledge_lib import read_card
        path=Path(method['path']).expanduser().resolve()
        card=read_card(path); card.pop('_path',None)
        method=dict(card,path=str(path),sourceSha256=digest(path.read_bytes()),text=path.read_text())
        if method['status'] != 'active':
            raise ValueError('only active methods may enter a brief')
    payload = {k:spec[k] for k in ('request','scene','stopAt','facts','knowledge','mustKeep','freeSpace','intentionalUnknown','missingFacts','missingPreviousReason','styleReference','difficulty') if k in spec}
    if spec.get('character') and spec.get('sceneType'):
        selected=preferences(root,spec['character'],spec['sceneType'])
        payload['selectedPreference']=[dict(reason=r['reason'],userQuote=r['userQuote'],
             reference=snapshot_text(r['choice']).decode()) for r in selected]
    payload.update(sources=sources, method=method)
    if 'episode' in spec:
        payload['episode'] = episode
    focus, inputs = episode_focus.prepare(project, spec, scope == 'formal')
    if focus:
        payload['episodeFocus'] = focus
        payload['episodeGuidance'] = episode_focus.guidance(focus)
    unit = '本集' if episode_focus.whole(focus) else '本场'
    text = (f'# {unit}主笔简报\n\n' + json.dumps(payload, ensure_ascii=False, indent=2)
            + '\n\n初稿后，有疑处从对手那边听一遍。遮住下一句，他原本打算怎么办？刚听进哪个词或看见什么，才这样接、这样躲？'
              '若让步，为什么肯让到这一步？若帮忙，怎么知道该怎么帮？先前的顾忌还影响哪一步？默契和留白可以成立。只在授权范围内改，原句好就留。'
            + f'\n直接返回{unit}正文，不附作者解释。\n')
    return store(root,'briefs',dict(episode=episode, scope=scope, payload=payload, episodeInputs=inputs, inputHash=digest(text.encode())), {'input.txt':text.encode()})


def verify_brief(path):
    p = Path(path); record = read_json(p); text=p.with_name('input.txt').read_bytes()
    if digest(text) != record['inputHash']:
        raise ValueError('brief input was modified')
    episode_focus.verify(record.get('episodeInputs', {}))
    method=record['payload'].get('method')
    if method and digest(Path(method['path']).read_bytes())!=method['sourceSha256']:
        raise ValueError('method changed; rebuild brief')
    for s in record['payload']['sources']:
        if digest(Path(s['path']).read_bytes()) != s['sha256']:
            raise ValueError('source changed; rebuild brief')
    return text


def revision(root, spec):
    required(spec,'before','after','readerFeeling','problem','writer')
    before=snapshot_text(spec['before']); after=Path(spec['after']).read_bytes()
    a,b=before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True)
    ranges=spec.get('allowedLines',[])
    for r in ranges:
        if len(r)!=2 or any(type(n) is not int for n in r) or not 1<=r[0]<=r[1]<=len(a):
            raise ValueError('invalid allowed line range')
    changes=[]
    for tag,i,j,k,l in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
        if tag=='equal': continue
        covered = any(lo-1<=i and j<=hi and (i<j or i<hi) for lo,hi in ranges)
        if not covered: raise ValueError(f'change outside authorized lines: {i+1}:{j}')
        changes.append(dict(before=[i+1,j], after=[k+1,l], old=''.join(a[i:j]),new=''.join(b[k:l])))
    for quote in spec.get('mustKeep',[]):
        if quote not in before.decode() or before.decode().count(quote)!=after.decode().count(quote):
            raise ValueError('locked quote changed or absent in baseline')
    return store(root,'revisions',dict(spec=spec,sha256=digest(after),beforeHash=digest(before),afterHash=digest(after),changes=changes,
                 semanticReview='pending',productionApproval=False),{'text.md':after,'original.md':before})


def preference(root,spec):
    required(spec,'character','sceneType','choice','reason','userQuote','messageRef')
    chosen=snapshot_text(spec['choice'])
    if not spec.get('confirmed') is True: raise ValueError('exploration is not a confirmed preference')
    return store(root,'preferences',dict(spec,chosenHash=digest(chosen),projectScope=str(root.parent.parent)))


def preferences(root,character,scene_type):
    records=[read_json(p) for p in (root/'preferences').glob('*/record.json')]
    matching=[r for r in records if r['character']==character and r['sceneType']==scene_type]
    return sorted(matching,key=lambda r:r['createdAt'])[-1:] # latest feedback supersedes, never global


def editorial(root,spec):
    required(spec,'draft','reader','keep','firstLoss','causalAction')
    content=snapshot_text(spec['draft']).decode()
    for field in ('keep','causalAction'):
        if spec[field] not in content: raise ValueError(f'{field} must quote actual draft')
    for issue in spec.get('hardIssues',[]):
        required(issue,'quote','problem')
        if issue['quote'] not in content: raise ValueError('hard issue needs draft evidence')
    return store(root,'editorial',dict(spec,draftHash=digest(content.encode()),literaryOnly=True,productionApproval=False))


def blind(root,spec):
    required(spec,'storyId','sceneType')
    candidates=spec.get('candidates',{})
    if set(candidates)!=set('ABC'): raise ValueError('experiment requires A/B/C')
    conditions=[]; texts={}
    for route,item in candidates.items():
        required(item,'draft','model','effort','factsHash','toolsHash','wordBudget')
        if any(item[k]=='unknown' for k in ('model','effort','factsHash','toolsHash','wordBudget')):
            raise ValueError('unknown conditions cannot establish a matched comparison')
        for key in ('generations','revisionRounds'):
            if type(item.get(key)) is not int or item[key]<0: raise ValueError('record actual generation/revision counts')
        if item['generations']<1: raise ValueError('at least one generation required')
        if not isinstance(item.get('elapsedSeconds'),(int,float)) or item['elapsedSeconds']<0:
            raise ValueError('record elapsed cost')
        conditions.append({k:item[k] for k in ('model','effort','factsHash','toolsHash','wordBudget','generations','revisionRounds')})
        texts[route]=snapshot_text(item['draft'])
    if not all(c==conditions[0] for c in conditions): raise ValueError('unmatched conditions; retain as ecological comparison separately')
    labels=list('甲乙丙'); import secrets; secrets.SystemRandom().shuffle(labels)
    mapping=dict(zip(labels,'ABC')); files={label+'.md':texts[route] for label,route in mapping.items()}
    record=store(root,'experiments',dict(spec,mapping=mapping,conditionsDeclared=True,qualityVerdict='pending'),None)
    public=record.parent/'reader'; public.mkdir()
    for name,content in files.items(): (public/name).write_bytes(content)
    (public/'questions.txt').write_text('明天花自己的钱拍，你选哪版？允许持平、都退。\n圈一处原文说明理由；角色为何此刻改主意？集尾是否想继续看？\n')
    return record


def vote(root,spec):
    required(spec,'experiment','reader','readerKind','choice','quote','reason','messageRef')
    if spec['readerKind'] not in ('creator','independent'): raise ValueError('reader kind required')
    e=read_json(spec['experiment'])
    if spec['choice'] not in (*e['mapping'],'tie','reject'): raise ValueError('invalid anonymous choice')
    labels=[spec['choice']] if spec['choice'] in e['mapping'] else list(e['mapping'])
    bodies=[]
    for label in labels:
        route=e['mapping'][label]
        original=snapshot_text(e['candidates'][route]['draft'])
        body=(Path(spec['experiment']).parent/'reader'/f'{label}.md').read_bytes()
        if body!=original: raise ValueError('anonymous candidate was modified')
        bodies.append(body.decode())
    if not any(spec['quote'] in t for t in bodies): raise ValueError('vote requires actual text evidence')
    return store(root,'votes',dict(spec,storyId=e['storyId'],route=e['mapping'].get(spec['choice'],spec['choice']),
                  informed=bool(spec.get('informed',False))))


def gate(root,spec):
    # User evidence and held-out whole stories are required; engineering success is separate.
    votes=[read_json(p) for p in spec.get('votes',[])]
    eligible=[v for v in votes if v['readerKind']=='creator' and not v['informed']]
    stories={v['storyId'] for v in eligible}
    if len(stories)!=len(eligible): raise ValueError('one creator decision per held-out story')
    if stories.intersection(spec.get('developmentStoryIds',[])): raise ValueError('development/holdout story leakage')
    wins=sum(v['route']=='C' for v in eligible); losses=sum(v['route']=='A' for v in eligible)
    continuity=spec.get('continuity',{})
    continuous=continuity.get('drafts',[])
    actual=[]
    for record in continuous:
        actual.append(snapshot_text(record).decode())
    if len(continuous)!=len(set(continuous)): raise ValueError('duplicate continuous episode snapshot')
    quotes=spec.get('advantageOverBQuotes',[])
    for item in quotes:
        if not isinstance(item,dict): raise ValueError('B comparison needs bDraft/cDraft/bQuote/cQuote/reason')
        required(item,'bDraft','cDraft','bQuote','cQuote','reason')
        if item['bQuote'] not in snapshot_text(item['bDraft']).decode() or item['cQuote'] not in snapshot_text(item['cDraft']).decode():
            raise ValueError('B comparison quote is not in supplied drafts')
    complete=all(v['route'] in ('A','C','tie') for v in eligible) and len(stories)>=8 and len(actual)>=3 and continuity.get('episodesRead',0)==len(actual) and continuity.get('newHardErrors')==0 and bool(continuity.get('evidence')) and bool(spec.get('advantageOverBQuotes'))
    return dict(eligibleForCreatorDecision=bool(complete and wins>=spec.get('minWins',5) and losses<=spec.get('maxLosses',1)),
                heldOutStories=len(stories), cWins=wins, aWins=losses, evidenceComplete=complete,
                defaultChanged=False, qualityImproved='unproven', note='Declared evidence requires creator review; no automatic model promotion.')


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('project',type=Path)
    sub=p.add_subparsers(dest='command',required=True)
    c=sub.add_parser('configure'); c.add_argument('--route',choices=('legacy','lightweight'),required=True)
    for name in ('brief','revision','preference','editorial','blind','vote','gate'):
        sub.add_parser(name).add_argument('--spec',type=Path,required=True)
    c=sub.add_parser('snapshot');c.add_argument('--stage',required=True);c.add_argument('--file',type=Path,required=True);c.add_argument('--metadata',type=Path)
    c=sub.add_parser('preferences');c.add_argument('--character',required=True);c.add_argument('--scene-type',required=True)
    c=sub.add_parser('dispatch');c.add_argument('--brief',type=Path,required=True);c.add_argument('--runner',type=Path,required=True)
    args=p.parse_args(); project=args.project.expanduser().resolve(); root=project/'.drama'/'creative'
    try:
        if args.command=='configure':
            root.mkdir(parents=True,exist_ok=True)
            config={'route':args.route,'defaultModelChanged':False}
            (root/'config.json').write_text(json.dumps(config)+'\n'); result=config
        elif args.command=='brief':
            if not (root/'config.json').exists() or read_json(root/'config.json')['route']!='lightweight': raise ValueError('opt in using configure --route lightweight')
            result=str(build_brief(project,root,read_json(args.spec)))
        elif args.command=='snapshot':result=str(snapshot(root,args.stage,args.file,read_json(args.metadata) if args.metadata else {'model':'unknown','effort':'unknown','origin':'unknown'}))
        elif args.command=='preferences':result=preferences(root,args.character,args.scene_type)
        elif args.command=='dispatch':
            if not (root/'config.json').exists() or read_json(root/'config.json')['route']!='lightweight': raise ValueError('lightweight route is not enabled')
            brief_record=read_json(args.brief)
            if brief_record['scope']=='formal':
                from workflow_lib import writing_errors
                errors=writing_errors(project)
                if errors: raise ValueError('formal writing blocked: '+ '; '.join(errors))
            payload=verify_brief(args.brief); runner=read_json(args.runner)
            argv=runner.get('argv')
            if not isinstance(argv,list) or not argv or not all(isinstance(a,str) for a in argv):raise ValueError('runner argv list required')
            if any(a in ('resume','fork','--last') for a in argv): raise ValueError('reused session is not isolated dispatch')
            started=time.monotonic()
            with __import__('tempfile').TemporaryDirectory(prefix='drama-writer-') as directory:
                try:
                    run=subprocess.run(argv,input=payload,capture_output=True,cwd=directory,timeout=runner.get('timeoutSeconds',300))
                except subprocess.TimeoutExpired as exc:
                    run=subprocess.CompletedProcess(argv,124,exc.stdout or b'',exc.stderr or b'writer timed out')
            data=dict(sha256=digest(run.stdout),brief=str(args.brief),inputHash=digest(payload),runner=runner,exitCode=run.returncode,
                      elapsedSeconds=time.monotonic()-started,model=runner.get('model','unknown'),effort=runner.get('effort','unknown'),
                      actualModel='unknown',hiddenContext='unknown',isolation='fresh process and working directory',productionApproval=False)
            result=str(store(root,'dispatches',data,{'input.txt':payload,'text.md':run.stdout,'stderr.txt':run.stderr}))
            print(json.dumps({'record':result,'exitCode':run.returncode},ensure_ascii=False));return 0 if run.returncode==0 else 2
        else:
            spec=read_json(args.spec)
            result=gate(root,spec) if args.command=='gate' else str(globals()[args.command](root,spec))
        print(json.dumps(result,ensure_ascii=False)); return 0
    except (ValueError,OSError,KeyError,TypeError,subprocess.TimeoutExpired) as e:
        print(f'Creative workflow error: {e}',file=sys.stderr);return 2

if __name__=='__main__': raise SystemExit(main())
