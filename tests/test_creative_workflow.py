import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS=Path(__file__).resolve().parents[1]/'mm-write-short-drama/scripts'
sys.path.insert(0,str(SCRIPTS))
import creative_workflow as c

class CreativeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.project=Path(self.temp.name);self.root=self.project/'.drama/creative'
        self.file=self.project/'draft.md';self.file.write_text('母亲拿起笔。\n女儿：先算你的。\n母亲把笔放下。\n')
        self.snap=c.snapshot(self.root,'draft',self.file,{'model':'unknown'})
    def brief(self,**kwargs):
        spec=dict(request='看母女结工钱',scene='饭桌边',stopAt='结账结束',scope='trial');spec.update(kwargs)
        return c.build_brief(self.project,self.root,spec)
    def test_brief_omits_management_answers(self):
        (self.project/'reviews').mkdir();(self.project/'reviews/answer.md').write_text('THE_ANSWER')
        p=self.brief(facts=['钱已经付清'],freeSpace=['动作由主笔决定'])
        text=c.verify_brief(p).decode();self.assertNotIn('THE_ANSWER',text)
        self.assertIn('钱已经付清',text);self.assertNotIn('method-decision',text)
        with self.assertRaises(ValueError):self.brief(sources=[dict(path='reviews/answer.md',kind='scene')])
    def test_previous_scene_is_complete_not_character_cutoff(self):
        (self.project/'episodes').mkdir()
        old=self.project/'episodes/EP001.md';old.write_text('## 1-1 日 内 前厅\n前场\n## 1-2 日 内 后厅\n'+ '动作。'*20000+'\n女儿：我付你的钱。\n## 本集连续性更新\n审稿答案不能给主笔\n')
        p=self.brief(episode=2);data=c.read_json(p)
        self.assertIn('我付你的钱',data['payload']['sources'][0]['text'])
        self.assertNotIn('前场',data['payload']['sources'][0]['text'])
        self.assertNotIn('审稿答案',data['payload']['sources'][0]['text'])
        old.write_text('new source')
        with self.assertRaises(ValueError):c.verify_brief(p)
    def test_missing_previous_is_explicit(self):
        with self.assertRaises(ValueError):self.brief(episode=2)
        p=self.brief(episode=2,missingPreviousReason='创作者尚未提供上一集')
        self.assertIn('尚未提供',c.verify_brief(p).decode())
    def test_formal_does_not_bypass_outline(self):
        with self.assertRaises((ValueError,FileNotFoundError)):self.brief(scope='formal')
    def test_snapshot_is_independent_of_later_draft(self):
        self.file.write_text('改稿');self.assertIn('先算你的',c.snapshot_text(self.snap).decode())
        self.snap.with_name('text.md').write_text('tamper')
        with self.assertRaises(ValueError):c.snapshot_text(self.snap)
    def test_revision_range_and_locked_line(self):
        self.file.write_text('母亲拿起笔。\n女儿：你还没领。\n母亲把笔放下。\n')
        spec=dict(before=str(self.snap),after=str(self.file),readerFeeling='解释过多',problem='换成行动',writer='drama_writer',allowedLines=[[2,2]],mustKeep=['母亲拿起笔。'])
        p=c.revision(self.root,spec);self.assertEqual(len(c.read_json(p)['changes']),1)
        self.assertFalse(c.read_json(p)['productionApproval'])
        self.file.write_text('母亲离开。\n女儿：你还没领。\n母亲把笔放下。\n')
        with self.assertRaises(ValueError):c.revision(self.root,spec)
    def test_preference_is_confirmed_scoped_and_replaceable(self):
        spec=dict(character='母亲',sceneType='结工钱',choice=str(self.snap),reason='在人前保住面子',userQuote='我选这版',messageRef='test:user:1',confirmed=True)
        c.preference(self.root,spec);spec['reason']='新反馈';c.preference(self.root,spec)
        self.assertEqual(c.preferences(self.root,'母亲','结工钱')[0]['reason'],'新反馈')
        self.assertEqual(c.preferences(self.root,'母亲','离别'),[])
        spec['confirmed']=False
        with self.assertRaises(ValueError):c.preference(self.root,spec)
    def test_editorial_is_not_fact_approval(self):
        p=c.editorial(self.root,dict(draft=str(self.snap),reader='test',keep='母亲拿起笔。',firstLoss='无',causalAction='母亲把笔放下。',hardIssues=[dict(quote='先算你的',problem='待核金额')]))
        self.assertFalse(c.read_json(p)['productionApproval'])
    def experiment(self,story='story1'):
        item=dict(draft=str(self.snap),model='test-model',effort='medium',factsHash='facts',toolsHash='none',wordBudget='100',generations=1,revisionRounds=0,elapsedSeconds=1)
        spec=dict(storyId=story,sceneType='结账',candidates={r:dict(item) for r in 'ABC'})
        return spec
    def test_anonymous_packet_excludes_mapping(self):
        p=c.blind(self.root,self.experiment());reader=p.parent/'reader'
        self.assertFalse((reader/'record.json').exists());self.assertEqual(len(list(reader.glob('*.md'))),3)
        e=c.read_json(p);label=next(k for k,v in e['mapping'].items() if v=='C')
        vote=c.vote(self.root,dict(experiment=str(p),reader='test',readerKind='creator',choice=label,quote='母亲拿起笔。',reason='愿意拍',messageRef='synthetic:test'))
        self.assertEqual(c.read_json(vote)['route'],'C')
    def test_vote_evidence_is_bound_to_selected_candidate(self):
        spec=self.experiment();self.file.write_text('只在A的句子。')
        spec['candidates']['A']['draft']=str(c.snapshot(self.root,'draft',self.file,{}))
        p=c.blind(self.root,spec);e=c.read_json(p);label=next(k for k,v in e['mapping'].items() if v=='C')
        with self.assertRaises(ValueError):c.vote(self.root,dict(experiment=str(p),reader='test',readerKind='creator',choice=label,quote='只在A的句子。',reason='test',messageRef='synthetic'))
    def test_unfair_or_unknown_experiments_rejected(self):
        s=self.experiment();s['candidates']['C']['generations']=2
        with self.assertRaises(ValueError):c.blind(self.root,s)
        s=self.experiment();s['candidates']['A']['model']='unknown'
        with self.assertRaises(ValueError):c.blind(self.root,s)
    def test_gate_requires_evidence_and_does_not_promote(self):
        self.assertFalse(c.gate(self.root,{})['eligibleForCreatorDecision'])
        votes=[]
        for i in range(8):
            p=c.blind(self.root,self.experiment(str(i)));e=c.read_json(p)
            label=next(k for k,v in e['mapping'].items() if v=='C')
            votes.append(str(c.vote(self.root,dict(experiment=str(p),reader='synthetic',readerKind='creator',choice=label,quote='母亲拿起笔。',reason='test fixture',messageRef='synthetic'))))
        drafts=[str(c.snapshot(self.root,'episode',self.file,{'origin':'synthetic'})) for _ in range(3)]
        spec=dict(votes=votes,continuity=dict(episodesRead=3,drafts=drafts,newHardErrors=0,evidence='synthetic test'),advantageOverBQuotes=[dict(bDraft=str(self.snap),cDraft=str(self.snap),bQuote='母亲拿起笔。',cQuote='母亲拿起笔。',reason='synthetic fixture only')])
        result=c.gate(self.root,spec);self.assertTrue(result['eligibleForCreatorDecision']);self.assertFalse(result['defaultChanged'])
        spec['developmentStoryIds']=['0']
        with self.assertRaises(ValueError):c.gate(self.root,spec)
    def test_methods_use_actual_card_status_and_snapshot(self):
        from knowledge_lib import iter_cards, render_card
        card=next(iter(iter_cards(SCRIPTS.parent/'knowledge-base')))
        card.pop('_path',None)
        path=self.project/'card.md';card['status']='draft';path.write_text(render_card(card))
        with self.assertRaises(ValueError):self.brief(difficulty='行动重复',method={'path':str(path)})
        card['status']='active';path.write_text(render_card(card))
        p=self.brief(difficulty='行动重复',method={'path':str(path)})
        self.assertEqual(c.read_json(p)['payload']['method']['text'],path.read_text())
        path.write_text('changed')
        with self.assertRaises(ValueError):c.verify_brief(p)
    def test_failed_and_timed_out_dispatch_keep_evidence(self):
        self.root.mkdir(parents=True,exist_ok=True);(self.root/'config.json').write_text('{"route":"lightweight"}')
        p=self.brief();runner=self.project/'runner.json'
        for code,timeout in [('import sys; print("failed");sys.exit(3)',10),('import time;time.sleep(2)',0.02)]:
            runner.write_text(json.dumps(dict(argv=[sys.executable,'-c',code],timeoutSeconds=timeout)))
            result=subprocess.run([sys.executable,str(SCRIPTS/'creative_workflow.py'),str(self.project),'dispatch','--brief',str(p),'--runner',str(runner)],capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            record=Path(json.loads(result.stdout)['record'])
            self.assertEqual(record.with_name('input.txt').read_bytes(),c.verify_brief(p))
            self.assertIn(c.read_json(record)['exitCode'],(3,124))
    def test_dispatch_records_exact_stdin_and_output_without_shell(self):
        self.root.mkdir(parents=True,exist_ok=True);(self.root/'config.json').write_text('{"route":"lightweight"}')
        p=self.brief();runner=self.project/'runner.json';runner.write_text(json.dumps(dict(argv=[sys.executable,'-c','import sys; data=sys.stdin.read(); print("正文：母亲收起钥匙。")'],model='fixture',effort='none')))
        result=subprocess.run([sys.executable,str(SCRIPTS/'creative_workflow.py'),str(self.project),'dispatch','--brief',str(p),'--runner',str(runner)],capture_output=True,text=True,check=True)
        record=Path(json.loads(result.stdout)['record']);data=c.read_json(record)
        self.assertEqual(record.with_name('input.txt').read_bytes(),c.verify_brief(p))
        self.assertIn('正文',c.snapshot_text(record).decode());self.assertEqual(data['actualModel'],'unknown')
        self.assertFalse((self.project/'episodes').exists())

if __name__=='__main__':unittest.main()
