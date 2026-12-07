"""Synthetic actor/runner tests; none of these fixtures represent a creator's vote."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/'mm-write-short-drama/scripts'
sys.path.insert(0,str(SCRIPTS))
import creative_workflow as c
import showrunner as h

TEXT='## 1-1 日 内 修车铺\n师傅把扳手放下。\n徒弟：我试试。\n师傅把凳子挪开。\n'

class HubTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.project=Path(self.temp.name).resolve();h.configure(self.project,True)
    def task(self,**values):
        spec=dict(request='只试写师徒告别这一场',target='EP001:1-1',scope='trial')
        spec.update(values)
        return Path(h.request_task(self.project,spec)['task'])
    def draft(self,task=None,body=TEXT):
        task=task or self.task()
        return task,h.result(self.project,task,body.encode(),dict(mode='same_conversation',writerId='writer-fixture',actualModel='unknown'))
    def review(self,candidate,**overrides):
        reading_mode=overrides.pop('reading_mode','same_conversation')
        task=self.task(request='只审核这一候选',intent='diagnosis',candidate=str(candidate))
        first=h.first_read(self.project,task,'合成首读：看到师傅挪开凳子，愿意让徒弟试。'.encode(),dict(mode=reading_mode))
        spec=dict(reviewer='fixture',recommendation='preserve',keep='师傅把凳子挪开。',firstLoss='无',issues=[])
        spec.update(overrides)
        review=h.review(self.project,task,first,spec)
        return task,first,review
    def test_plain_entry_route_and_no_duplicate_task(self):
        self.assertEqual(h.infer('不认可这版'),'diagnosis')
        self.assertEqual(h.infer('认可这版但只改两句'),'revision')
        t=self.task(requestId='user:1');again=self.task(requestId='user:1')
        self.assertEqual(t,again);self.assertEqual(len(list((h.home(self.project)/'tasks').glob('*/record.json'))),1)
        with self.assertRaises(ValueError):self.task(requestId='user:1',request='不同请求')
        h.configure(self.project,False)
        self.assertFalse(h.request_task(self.project,dict(request='试写一场',target='x'))['taskCreated'])
        self.assertFalse((self.project/'.drama/project-state.json').exists())
    def test_trial_revision_recognition_vertical_path(self):
        task,candidate=self.draft()
        choice=dict(task=str(task),candidate=str(candidate),reason='保留这一动作',decisionId='select:1')
        h.decide(self.project,choice)
        revised=self.task(request='只改两句其他别动',intent='revision',writerId='writer-fixture',
            readerFeeling='台词太直',problem='减少解释',allowedLines=[[3,3]])
        new=h.result(self.project,revised,TEXT.replace('我试试。','先别走。').encode(),dict(writerId='writer-fixture',mode='same_conversation'))
        result=h.decide(self.project,dict(task=str(revised),candidate=str(new),reason='合成选择',decisionId='select:2',
            authorChoice=dict(userQuote='合成用户：认可这版',messageRef='fixture:user',scope='EP001:1-1')))
        self.assertEqual(result['scope'],'scene_candidate');self.assertFalse(result['productionApproval'])
        self.assertEqual(c.snapshot_text(candidate).decode(),TEXT)
        self.assertEqual(c.snapshot_text(new).decode(),TEXT.replace('我试试。','先别走。'))
    def test_out_of_scope_and_wrong_writer_cannot_submit(self):
        task,candidate=self.draft();h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one'))
        revision=self.task(request='只改两句',intent='revision',writerId='writer-fixture',readerFeeling='生硬',problem='局改',allowedLines=[[3,3]])
        with self.assertRaises(ValueError):h.result(self.project,revision,TEXT.replace('挪开','收走').encode(),dict(writerId='writer-fixture'))
        with self.assertRaises(ValueError):h.result(self.project,revision,TEXT.encode(),dict(writerId='another-writer'))
    def test_locked_line_needs_explicit_scoped_unlock(self):
        task,candidate=self.draft(self.task(mustKeep=['徒弟：我试试。']))
        h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one'))
        common=dict(intent='revision',request='只改一句',writerId='writer-fixture',readerFeeling='重复',problem='简化',allowedLines=[[3,3]])
        r=self.task(**common)
        with self.assertRaises(ValueError):h.result(self.project,r,TEXT.replace('我试试。','别走。').encode(),dict(writerId='writer-fixture'))
        r=self.task(**common,unlockQuotes=['徒弟：我试试。'],unlockUserQuote='合成用户：解锁“徒弟：我试试。”',unlockMessageRef='fixture')
        out=h.result(self.project,r,TEXT.replace('我试试。','别走。').encode(),dict(writerId='writer-fixture'))
        self.assertIn('别走',c.snapshot_text(out).decode())
    def test_review_first_is_anonymous_and_cannot_rewrite(self):
        _,candidate=self.draft()
        t=self.task(request='审稿',intent='diagnosis',candidate=str(candidate),facts=['AUTHOR_ANSWER'],writerRanking='SECRET_RANK')
        body=h.checked_file(t,'input.txt').decode();self.assertNotIn('AUTHOR_ANSWER',body);self.assertNotIn('SECRET_RANK',body)
        with self.assertRaises(ValueError):h.lookup(self.project,t,'reviewer','言语行动','dialogue')
        first=h.first_read(self.project,t,b'Synthetic reading',dict(mode='same_conversation'))
        context=h.context(self.project,t,first);self.assertIn('AUTHOR_ANSWER',context['verification']['facts'])
        self.assertFalse(h.read(first)['independentDeclared'])
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(t),candidate=str(candidate),reason='reviewer writes',decisionId='bad'))
        self.assertEqual(c.snapshot_text(candidate).decode(),TEXT)
    def test_real_search_for_both_roles_and_card_conflict_preserves_library(self):
        task,candidate=self.draft()
        card_dir=SCRIPTS.parent/'knowledge-base';before={str(p):h.sha(p.read_bytes()) for p in card_dir.rglob('*') if p.is_file()}
        w=h.lookup(self.project,task,'writer','言语行动','dialogue')
        wt=h.read(w);self.assertTrue(any(x['id']=='RULE-B90982742F' for x in wt['cards']))
        reviewer,reading,report=self.review(candidate)
        hit=h.lookup(self.project,reviewer,'reviewer','言语行动','dialogue',reading=reading)
        self.assertTrue(any(x['id']=='RULE-B90982742F' for x in h.read(hit)['cards']))
        use=h.method_decision(self.project,dict(task=str(task),actor='writer',lookup=str(w),cardId='RULE-B90982742F',disposition='adapted',reason='合成方法使用',candidate=str(candidate),quote='徒弟：我试试。',consequence='改为争取自己动手'))
        for disposition in ('adopted','skipped'):
            h.arbitrate(self.project,dict(target='scene:'+disposition,reason='按该场承诺取舍',audienceGoal='认出手艺',cards=[dict(lookup=str(w),cardId='RULE-B90982742F',disposition=disposition)]))
        h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='保留',decisionId='one'))
        after={str(p):h.sha(p.read_bytes()) for p in card_dir.rglob('*') if p.is_file()};self.assertEqual(before,after)
        self.assertFalse(h.read(use)['creatorSelected'])
    def test_stale_lock_and_selection_rejected_but_candidate_retained(self):
        task,candidate=self.draft();(self.project/'locked-decisions.md').write_text('新的锁句')
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one'))
        self.assertEqual(c.snapshot_text(candidate).decode(),TEXT)
    def test_concurrent_tasks_cannot_overwrite_selected_revision(self):
        one,a=self.draft();two,b=self.draft()
        h.decide(self.project,dict(task=str(one),candidate=str(a),reason='first wins',decisionId='one'))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(two),candidate=str(b),reason='stale',decisionId='two'))
        self.assertEqual(h.selected(self.project,'EP001:1-1')['candidate'],str(a))
    def test_retry_is_exactly_once_and_recovers_after_pointer_failure(self):
        task,candidate=self.draft();spec=dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one')
        real=Path.replace
        def fail_selection(path, target):
            if '/selections/' in str(target):raise OSError('synthetic crash')
            return real(path,target)
        with patch.object(Path,'replace',fail_selection):
            with self.assertRaises(OSError):h.decide(self.project,spec)
        outcome=h.decide(self.project,spec);self.assertTrue(outcome['recovered'])
        self.assertTrue(h.decide(self.project,spec)['reused'])
        self.assertEqual(len(list((h.home(self.project)/'decisions').glob('*.json'))),1)
    def test_formal_gate_not_replaced_and_key_scene_needs_reviewer(self):
        with self.assertRaises(ValueError):self.task(request='按已确认的大纲续第八集',intent='continuation')
        task,candidate=self.draft(self.task(keyScene=True))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one'))
        _,_,report=self.review(candidate)
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='同会话不能替代独立首读',decisionId='one'))
        _,_,report=self.review(candidate,reading_mode='independent_agent')
        h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='test',decisionId='one'))
        revision=self.task(intent='revision',candidate=str(candidate),keyScene=False,writerId='writer-fixture',
                           readerFeeling='fixture',problem='局部复检',allowedLines=[[3,3]])
        self.assertTrue(h.read(revision)['keyScene'])
        updated=h.result(self.project,revision,TEXT.encode(),dict(writerId='writer-fixture'))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(revision),candidate=str(updated),reason='不能遗漏关键场门',decisionId='revision'))
        self.assertFalse((self.project/'episodes').exists())
    def test_hard_error_cannot_be_bypassed_by_selection(self):
        task,candidate=self.draft()
        _,_,report=self.review(candidate,recommendation='local_revision',issues=[dict(quote='我试试。',audienceEffect='提前知情',problem='和前文冲突',kind='hard',allowedLines=[[3,3]])])
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='喜欢这句',decisionId='bad'))
    def test_three_episode_versions_cannot_reuse_changed_evidence(self):
        (self.project/'episodes').mkdir()
        for n in range(1,4):
            p=self.project/'episodes'/f'EP{n:03d}.md';p.write_text(f'## {n}-1 日 内 修车铺\n徒弟：第{n}次试车。\n')
        task,candidate=self.draft(self.task(episode=3,bindings=['episodes/EP001.md','episodes/EP002.md','episodes/EP003.md']))
        _,_,report=self.review(candidate,issues=[])
        (self.project/'episodes/EP002.md').write_text('改了第二集的因果')
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='三集连读',decisionId='bad'))
    def test_runner_calls_roles_and_preserves_stdin(self):
        task=self.task();runner=dict(argv=[sys.executable,'-c','print("## 1-1 日 内 修车铺\\n师傅收起工具。")'],writerId='writer-fixture')
        output=h.execute(self.project,task,runner)
        self.assertEqual(h.checked_file(output['call'],'input.txt'),h.checked_file(task,'input.txt'))
        candidate=output['output'];review=self.task(request='审一下',intent='diagnosis',candidate=candidate)
        result=h.execute(self.project,review,dict(argv=[sys.executable,'-c','print("合成首读：师傅收起工具，关系结束。")']))
        self.assertEqual(h.read(result['output'])['execution']['actualModel'],'unknown')
        self.assertFalse(h.read(result['output'])['serviceContextVerified'])
    def test_literary_round_is_derived_from_actual_candidate_chain(self):
        task,a=self.draft();h.decide(self.project,dict(task=str(task),candidate=str(a),reason='test',decisionId='a'))
        spec=dict(request='只改一句',intent='revision',writerId='writer-fixture',readerFeeling='解释',problem='同一问题',allowedLines=[[3,3]])
        r=self.task(**spec);b=h.result(self.project,r,TEXT.replace('我试试。','我来。').encode(),dict(writerId='writer-fixture'))
        h.decide(self.project,dict(task=str(r),candidate=str(b),reason='test',decisionId='b'))
        r2=self.task(**spec,literaryRound=1);d=h.result(self.project,r2,TEXT.encode(),dict(writerId='writer-fixture'))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(r2),candidate=str(d),reason='same issue again',decisionId='c'))
    def test_no_forced_praise_when_review_finds_no_keep(self):
        _,candidate=self.draft();_,_,report=self.review(candidate,keep=None,keepReason='合成测试：无值得保留处',recommendation='story_revision')
        self.assertIsNone(h.read(report)['report']['keep'])
    def test_card_ablation_uses_frozen_draft_and_real_role_flags(self):
        cells={}
        condition=dict(model='fixture',effort='none',wordBudget='100',toolsHash='fixture',generations=1,revisionRounds=0)
        for w in (0,1):
            task,candidate=self.draft(self.task(writerCards=bool(w)))
            for r in (0,1):
                rt=self.task(request='审一下',intent='diagnosis',candidate=str(candidate),reviewerCards=bool(r))
                first=h.first_read(self.project,rt,b'fixture notes',dict(mode='same_conversation'))
                report=h.review(self.project,rt,first,dict(reviewer='fixture',recommendation='preserve',keep='师傅把凳子挪开。',firstLoss='无',issues=[]))
                if not r:
                    with self.assertRaises(ValueError):h.lookup(self.project,rt,'reviewer','对白','dialogue',reading=first)
                cells[f'W{w}R{r}']=dict(writerTask=str(task),candidate=str(candidate),review=str(report),conditions=dict(condition))
        report=h.ablation(self.project,dict(cells=cells))
        self.assertEqual(h.read(report)['qualityImproved'],'unproven')
        saved=cells['W1R0']['writerTask']
        other,other_candidate=self.draft(self.task(writerCards=True,facts=['完全不同的事实']))
        for label in ('W1R0','W1R1'):
            rt=self.task(request='审稿',intent='diagnosis',candidate=str(other_candidate),reviewerCards=label[-1]=='1')
            first=h.first_read(self.project,rt,b'notes',dict(mode='same_conversation'))
            r=h.review(self.project,rt,first,dict(reviewer='fixture',recommendation='preserve',keep='师傅把凳子挪开。',firstLoss=None,issues=[]))
            cells[label]=dict(writerTask=str(other),candidate=str(other_candidate),review=str(r),conditions=dict(condition))
        with self.assertRaises(ValueError):h.ablation(self.project,dict(cells=cells))
        cells['W0R1']['conditions']['generations']=2
        with self.assertRaises(ValueError):h.ablation(self.project,dict(cells=cells))
    def test_disabled_hub_does_not_dispatch_even_if_legacy_experiment_enabled(self):
        (self.project/'.drama/creative/config.json').write_text('{"route":"lightweight"}')
        h.configure(self.project,False)
        r=h.request_task(self.project,dict(request='试写',target='scene'))
        self.assertFalse(r['taskCreated'])
        self.assertFalse((h.home(self.project)/'tasks').exists())
    def test_reviewed_selection_retry_is_idempotent(self):
        task,candidate=self.draft(self.task(keyScene=True));_,_,report=self.review(candidate,reading_mode='independent_agent')
        spec=dict(task=str(task),candidate=str(candidate),review=str(report),reason='test',decisionId='one')
        h.decide(self.project,spec);self.assertTrue(h.decide(self.project,spec)['reused'])
    def test_audience_change_at_commit_lock_is_detected(self):
        from contextlib import contextmanager
        task,candidate=self.draft()
        audience=self.project/'previous.md';audience.write_text('前一场关键动作。')
        rt=self.task(request='审稿',intent='diagnosis',candidate=str(candidate),audienceSources=[dict(path='previous.md')])
        first=h.first_read(self.project,rt,b'first read',dict(mode='same_conversation'))
        report=h.review(self.project,rt,first,dict(reviewer='fixture',recommendation='preserve',keep='师傅把凳子挪开。',firstLoss=None,issues=[]))
        original=h.locked
        @contextmanager
        def change_before_lock(project):
            audience.write_text('前文已被作者修改。')
            with original(project):yield
        with patch.object(h,'locked',change_before_lock):
            with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),review=str(report),reason='test',decisionId='one'))
        self.assertIsNone(h.selected(self.project,'EP001:1-1'))
    def test_review_cannot_be_reused_across_equal_text_targets(self):
        one,a=self.draft(self.task(target='scene-a'));_,b=self.draft(self.task(target='scene-b'))
        rt=self.task(request='审稿',intent='diagnosis',target='scene-a',candidate=str(a))
        first=h.first_read(self.project,rt,b'notes',dict(mode='same_conversation'))
        review=h.review(self.project,rt,first,dict(reviewer='fixture',recommendation='preserve',keep='师傅把凳子挪开。',firstLoss=None,issues=[]))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=h.read(b)['task'],candidate=str(b),review=str(review),reason='wrong target',decisionId='one'))
    def test_disabling_keeps_history_but_stops_new_role_and_selection(self):
        task,candidate=self.draft();h.configure(self.project,False)
        self.assertEqual(c.snapshot_text(candidate).decode(),TEXT)
        with self.assertRaises(ValueError):h.execute(self.project,task,dict(argv=[sys.executable,'-c','print(1)']))
        with self.assertRaises(ValueError):h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='test',decisionId='one'))
    def test_creator_can_recognize_current_selection_without_rewriting(self):
        task,candidate=self.draft();h.decide(self.project,dict(task=str(task),candidate=str(candidate),reason='model selection',decisionId='one'))
        recognition=self.task(request='认可这版')
        self.assertEqual(h.read(recognition)['role'],'showrunner')
        spec=dict(target='EP001:1-1',candidate=str(candidate),userQuote='合成用户：认可这版',messageRef='fixture',recognitionId='fixture:recognize')
        outcome=h.recognize(self.project,spec);self.assertFalse(outcome['productionApproval']);self.assertFalse(outcome['needsRecheck'])
        self.assertTrue(h.recognize(self.project,spec)['reused'])
        self.assertEqual(c.snapshot_text(candidate).decode(),TEXT)
    def test_recognition_cannot_apply_to_superseded_version(self):
        task,a=self.draft();h.decide(self.project,dict(task=str(task),candidate=str(a),reason='first',decisionId='one'))
        later,b=self.draft();h.decide(self.project,dict(task=str(later),candidate=str(b),reason='later',decisionId='two'))
        with self.assertRaises(ValueError):h.recognize(self.project,dict(target='EP001:1-1',candidate=str(a),userQuote='合成：认可旧稿',messageRef='fixture',recognitionId='bad'))
    def test_recognition_is_not_implicit_unlock_or_formal_approval(self):
        task,a=self.draft();h.decide(self.project,dict(task=str(task),candidate=str(a),reason='first',decisionId='one'))
        (self.project/'locked-decisions.md').write_text('新锁句')
        result=h.recognize(self.project,dict(target='EP001:1-1',candidate=str(a),userQuote='合成：喜欢旧版',messageRef='fixture',recognitionId='old'))
        self.assertTrue(result['needsRecheck']);self.assertFalse(result['productionApproval'])
    def test_method_use_cannot_borrow_another_candidate(self):
        task,a=self.draft();_,b=self.draft()
        lookup=h.lookup(self.project,task,'writer','言语行动','dialogue')
        with self.assertRaises(ValueError):h.method_decision(self.project,dict(task=str(task),actor='writer',lookup=str(lookup),cardId='RULE-B90982742F',disposition='adopted',reason='test',candidate=str(b),quote='徒弟：我试试。',consequence='wrong source'))
    def test_enabled_and_legacy_cli_entry(self):
        spec=self.project/'request.json';spec.write_text(json.dumps(dict(request='只试写修车铺告别',target='scene')))
        run=subprocess.run([sys.executable,str(SCRIPTS/'showrunner.py'),str(self.project),'request','--spec',str(spec)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(run.stdout)['role'],'writer')
        h.configure(self.project,False)
        run=subprocess.run([sys.executable,str(SCRIPTS/'showrunner.py'),str(self.project),'request','--spec',str(spec)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(run.stdout)['route'],'legacy')

if __name__=='__main__':unittest.main()
