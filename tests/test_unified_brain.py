"""Behavioral checks of the unified knowledge/LLM boundary, not writing quality."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'mm-write-short-drama/scripts'
sys.path.insert(0,str(SCRIPTS))
import showrunner as h
import unified_brain as b
from knowledge_lib import ensure_layout, render_card


class UnifiedBrainTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.project=Path(self.temp.name).resolve();h.configure(self.project,True)

    def task(self,**extra):
        return Path(h.request_task(self.project,dict(request='试写交接的一场',target='scene:1',**extra))['task'])

    def consult(self,task):
        return h.lookup(self.project,task,'showrunner','言语行动','dialogue',limit=2)

    def spec(self,task,lookup=None):
        cards=h.read(lookup)['cards'] if lookup else []
        return dict(task=str(task),problem='人物只解释没有争取',strategy='用借还物件争取留下',
                    expectedEffect='观众能看见双方改变策略',lookups=[str(lookup)] if lookup else [],
                    choices=[dict(cardId=c['id'],disposition='adapted',reason='按本场任务取舍',
                                  appliesBecause='对话正在争取对方做事',exceptionCheck='本场没有需要保留的故意空话',
                                  action='将解释改成一次请求与拒绝') for c in cards],noCardReason='这一局部直接依据原题')

    def test_new_unified_and_legacy_configuration(self):
        self.assertEqual(h.brain_mode(self.project),'unified')
        self.assertEqual(h.read(self.task())['executor'],'drama_showrunner')
        (h.home(self.project)/'config.json').write_text('{"enabled":true}')
        self.assertEqual(h.brain_mode(self.project),'delegated')
        h.configure(self.project,False);self.assertEqual(h.brain_mode(self.project),'delegated')
        h.configure(self.project,True,'unified');self.assertEqual(h.brain_mode(self.project),'unified')
        with self.assertRaises(ValueError): h.configure(self.project,True,'unknown')

    def test_plan_uses_actual_cards_and_preserves_base_input(self):
        task=self.task(); original=h.checked_file(task,'input.txt')
        lookup=self.consult(task);self.assertTrue(h.read(lookup)['cards'])
        plan=b.compose(self.project,self.spec(task,lookup))
        packet=b.plan_input(self.project,task,plan)
        self.assertIn('言语行动',packet.decode());self.assertIn('一次请求与拒绝',packet.decode())
        self.assertEqual(h.checked_file(task,'input.txt'),original)
        self.assertFalse(h.read(plan)['creatorSelected']);self.assertEqual(h.read(plan)['actualUse'],'unverified')
        out=h.execute(self.project,task,dict(argv=[sys.executable,'-c','import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())'],writerId='fixture'),plan)
        self.assertEqual(h.checked_file(out['call'],'input.txt'),packet)
        self.assertEqual(h.read(out['output'])['execution']['brainPlan'],str(plan))
        self.assertEqual(h.read(out['output'])['execution']['planInputEvidence'],'captured_stdin')
        self.assertEqual(h.read(out['output'])['execution']['actualModel'],'unknown')

    def test_mode_change_keeps_revision_with_original_executor(self):
        h.configure(self.project,True,'delegated')
        task=self.task()
        candidate=h.result(self.project,task,'原稿。'.encode(),dict(writerId='original-writer'))
        h.configure(self.project,True,'unified')
        revision=self.task(intent='revision',candidate=str(candidate),writerId='original-writer',
                           readerFeeling='fixture',problem='fixture',allowedLines=[[1,1]])
        self.assertEqual(h.read(revision)['executor'],'drama_writer')
        self.assertEqual(h.read(revision)['brainMode'],'delegated')

    def test_conversation_import_plan_binding_is_explicitly_declared(self):
        task=self.task();plan=b.compose(self.project,self.spec(task))
        output=h.result(self.project,task,'本会话直接写的候选。'.encode(),dict(writerId='fixture',mode='same_conversation'),plan=plan)
        execution=h.read(output)['execution']
        self.assertEqual(execution['planInputEvidence'],'declared')
        self.assertEqual(execution['planInputHash'],h.sha(b.plan_input(self.project,task,plan)))
        other=self.task()
        with self.assertRaises(ValueError):h.result(self.project,other,b'candidate',dict(writerId='fixture'),plan=plan)

    def test_skipping_every_card_and_zero_card_are_valid(self):
        task=self.task();lookup=self.consult(task);spec=self.spec(task,lookup)
        for choice in spec['choices']:choice.update(disposition='skipped',reason='人物故意敷衍，保留空话')
        plan=b.compose(self.project,spec)
        self.assertEqual(h.read(plan)['adoptedCardIds'],[])
        self.assertNotIn('将解释改成一次请求与拒绝',b.plan_input(self.project,task,plan).decode())
        spec=self.spec(task);b.compose(self.project,spec)
        del spec['noCardReason']
        with self.assertRaises(ValueError):b.compose(self.project,spec)

    def test_retrieving_same_card_for_different_questions_is_not_version_conflict(self):
        task=self.task();one=self.consult(task)
        two=h.lookup(self.project,task,'showrunner','言语行动 具体回应','dialogue',limit=2)
        cards=b.evidence(self.project,task,[one,two])
        spec=self.spec(task,one)
        spec['lookups']=[str(one),str(two)]
        template=spec['choices'][0]
        spec['choices']=[dict(template,cardId=key) for key in cards]
        self.assertTrue(b.compose(self.project,spec).exists())

    def test_exceptions_missing_and_invented_cards_rejected(self):
        task=self.task();lookup=self.consult(task);spec=self.spec(task,lookup)
        del spec['choices'][0]['exceptionCheck']
        with self.assertRaises(ValueError):b.compose(self.project,spec)
        spec=self.spec(task,lookup);spec['choices'][0]['cardId']='MADE-UP'
        with self.assertRaises(ValueError):b.compose(self.project,spec)
        spec=self.spec(task,lookup);spec['choices'].append(dict(spec['choices'][0]))
        with self.assertRaises(ValueError):b.compose(self.project,spec)

    def test_wrong_task_private_project_and_mutated_plan_rejected(self):
        one=self.task();two=self.task();lookup=self.consult(one)
        with self.assertRaises(ValueError):b.compose(self.project,self.spec(two,lookup))
        plan=b.compose(self.project,self.spec(one,lookup))
        with self.assertRaises(ValueError):b.plan_input(self.project,two,plan)
        other=self.project/'other';other.mkdir();h.configure(other,True)
        with self.assertRaises(ValueError):b.compose(other,self.spec(one,lookup))
        plan.with_name('input.txt').write_text('modified')
        with self.assertRaises(ValueError):b.plan_input(self.project,one,plan)

    def test_reader_cannot_be_primed_or_bypass_first_read(self):
        task=self.task();candidate=h.result(self.project,task,'甲：先还给我。'.encode(),dict(writerId='fixture'))
        rt=self.task(intent='diagnosis',candidate=str(candidate))
        self.assertEqual(h.read(rt)['executor'],'drama_reviewer')
        with self.assertRaises(ValueError):self.consult(rt)
        with self.assertRaises(ValueError):b.compose(self.project,self.spec(rt))
        first=h.first_read(self.project,rt,b'fixture reading',dict(mode='same_conversation'))
        hit=h.lookup(self.project,rt,'showrunner','言语行动','dialogue',reading=first,limit=2)
        self.assertTrue(h.read(hit)['cards'])
        method=dict(task=str(rt),actor='showrunner',lookup=str(hit),cardId=h.read(hit)['cards'][0]['id'],
                    disposition='adapted',reason='首读后核证',candidate=str(candidate),quote='甲：先还给我。',
                    consequence='确认这句话正争取对方行动')
        self.assertTrue(h.method_decision(self.project,method).exists())
        other=h.result(self.project,self.task(),'甲：先还给我。'.encode(),dict(writerId='fixture'))
        with self.assertRaises(ValueError):h.method_decision(self.project,dict(method,candidate=str(other)))
        self.assertNotIn('统一编剧智能体',h.checked_file(rt,'input.txt').decode())

    def test_card_switches_disabled_hub_and_stale_context(self):
        task=self.task(writerCards=False)
        with self.assertRaises(ValueError):self.consult(task)
        no_card=b.compose(self.project,self.spec(task))
        h.configure(self.project,False)
        with self.assertRaises(ValueError):self.consult(task)
        with self.assertRaises(ValueError):h.execute(self.project,task,dict(argv=[sys.executable,'-c','print(1)']),no_card)
        h.configure(self.project,True)
        (self.project/'locked-decisions.md').write_text('author changed lock')
        with self.assertRaises(ValueError):b.plan_input(self.project,task,no_card)
        with self.assertRaises(ValueError):self.consult(task)

    def test_card_versions_and_scope_filters(self):
        kb=ensure_layout(self.project/'knowledge-base')
        card=dict(id='LOCAL-ONE',title='言语行动',rule='言语行动要争取具体回应',priority='optional',
                  status='active',version=1,stage=['dialogue'],genre=['家庭'],production_mode=['live_action'])
        path=kb/'cards/LOCAL-ONE.md';path.write_text(render_card(card))
        task=self.task()
        hit=h.lookup(self.project,task,'showrunner','言语行动','dialogue',kb=kb,genre='悬疑',production_mode='ai_drama',limit=8)
        self.assertNotIn('LOCAL-ONE',[c['id'] for c in h.read(hit)['cards']])
        hit=h.lookup(self.project,task,'showrunner','言语行动','dialogue',kb=kb,genre='家庭',production_mode='live_action',limit=8)
        self.assertIn('LOCAL-ONE',[c['id'] for c in h.read(hit)['cards']])
        plan=b.compose(self.project,self.spec(task,hit));path.write_text(render_card(dict(card,status='draft',version=2)))
        with self.assertRaises(ValueError):b.plan_input(self.project,task,plan)
        with self.assertRaises(ValueError):b.compose(self.project,self.spec(task,hit))

    def test_real_cli_unified_mode_lookup_plan_and_run(self):
        def cli(*args):
            r=subprocess.run([sys.executable,str(SCRIPTS/'showrunner.py'),str(self.project),*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
        cli('configure','--enabled','yes','--mode','unified')
        task=self.task();lookup=cli('lookup','--task',str(task),'--actor','showrunner','--query','言语行动','--stage','dialogue','--limit','2')
        spec=self.project/'plan.json';spec.write_text(json.dumps(self.spec(task,lookup)))
        plan=cli('plan','--spec',str(spec))
        runner=self.project/'runner.json';runner.write_text(json.dumps(dict(argv=[sys.executable,'-c','print("候选正文")'],writerId='fixture')))
        result=cli('run','--task',str(task),'--runner',str(runner),'--plan',plan)
        self.assertEqual(h.read(result['output'])['status'],'complete')
        body=self.project/'conversation.md';body.write_text('当前会话写的候选正文。')
        execution=self.project/'execution.json';execution.write_text(json.dumps(dict(mode='same_conversation',writerId='fixture')))
        declared=cli('result','--task',str(task),'--file',str(body),'--execution',str(execution),'--plan',plan)
        self.assertEqual(h.read(declared)['execution']['planInputEvidence'],'declared')
        method=dict(task=str(task),actor='showrunner',lookup=lookup,cardId=h.read(lookup)['cards'][0]['id'],
                    disposition='adapted',reason='fixture',candidate=result['output'],quote='候选正文',consequence='fixture action')
        spec.write_text(json.dumps(method))
        recorded=cli('method','--spec',str(spec))
        self.assertTrue(Path(recorded).is_file())
        spec.write_text(json.dumps(dict(target='scene:1',reason='fixture',audienceGoal='fixture',cards=[])))
        self.assertTrue(Path(cli('arbitrate','--spec',str(spec))).is_file())

if __name__=='__main__': unittest.main()
