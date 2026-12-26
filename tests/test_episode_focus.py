"""Writer handoff fixtures, with no claims of artistic or production approval."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/'mm-write-short-drama/scripts'
sys.path.insert(0, str(SCRIPTS))
import creative_workflow as creative
import showrunner as hub


class EpisodeFocusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        hub.configure(self.root, True)
        self.matrix = self.root/'06-episode-matrix.csv'
        self.matrix.write_text('episode,turn,in_episode_payoff,next_action,source\n'
                               'EP001,转折一,结果一,行动二,管理备注\n'
                               '2,转折二,结果二,错误的续季计划,来源\n', encoding='utf-8-sig')
        (self.root/'.drama/production-specs.json').write_text(json.dumps(dict(
            duration=dict(minSeconds=60,maxSeconds=75,targetSeconds=None), userQuote='PRIVATE')))
        (self.root/'.drama/episode-plan.json').write_text('{"plannedTotalEpisodes":2}')

    def task(self, **extra):
        spec = dict(request='试写首集', target='episode:1', **extra)
        return hub.request_task(self.root, spec)['task']

    def test_trial_limit_reaches_real_stdin_but_never_reader(self):
        focus = dict(promise='何时离开', payoff='藏起船票', nextAction='退票',
                     ending='serial', targetSeconds=65)
        task = self.task(episode=1, episodeFocus=focus)
        runner = dict(argv=[sys.executable,'-c','print("draft")'],writerId='fixture')
        dispatched = hub.execute(self.root, task, runner)
        packet = hub.checked_file(dispatched['call'],'input.txt').decode()
        self.assertIn('藏起船票', packet)
        self.assertIn('65',packet)
        self.assertNotIn('转折一', packet)
        self.assertNotIn('PRIVATE',packet)
        review = self.task(intent='diagnosis',candidate=str(dispatched['output']),episodeFocus=focus)
        self.assertNotIn('藏起船票', hub.checked_file(review,'input.txt').decode())

    def test_revision_keeps_context_and_retry_identity(self):
        original = self.task(episode=1,episodeFocus=dict(ending='closed',payoff='划掉名字'))
        candidate = hub.result(self.root,original,b'one',dict(writerId='fixture'))
        args = dict(intent='revision',candidate=str(candidate),allowedLines=[[1,1]],writerId='fixture',
                    readerFeeling='fixture',problem='fixture',requestId='retry')
        task = self.task(**args)
        self.assertIn('划掉名字',hub.checked_file(task,'input.txt').decode())
        self.assertEqual(task,self.task(**args))
        with self.assertRaises(ValueError):
            self.task(**dict(args,requestId='change',episode=2))

    def test_delegated_episode_and_actual_previous_action(self):
        hub.configure(self.root, True, 'delegated')
        episodes = self.root/'episodes'
        episodes.mkdir()
        (episodes/'EP001.md').write_text('## 1-1 日 内 家\n▲把窗锁上。\n## 本集连续性更新\n内部说明')
        t = self.task(episode=2, episodeFocus=dict(ending='serial', payoff='决定留下'))
        self.assertEqual(hub.read(t)['executor'], 'drama_writer')
        text = hub.checked_file(t, 'input.txt').decode()
        self.assertIn('把窗锁上', text)
        self.assertIn('决定留下', text)
        self.assertNotIn('内部说明', text)
        self.assertNotIn('转折二', text)

    def test_invalid_or_conflicting_focus(self):
        for focus in [dict(ending='closed', nextAction='待续'),dict(targetSeconds=True),
                      dict(targetSeconds=-1),dict(ending='maybe'),dict(rank='spoiler'),dict(payoff=' ')]:
            with self.subTest(focus=focus), self.assertRaises(ValueError):
                self.task(episodeFocus=focus)

    @patch('workflow_lib.writing_errors', return_value=[])
    def test_formal_selective_input_and_change_detection(self, _):
        t = self.task(intent='continuation',episode=1)
        brief = hub.read(t)['brief']
        payload = hub.read(brief)['payload']
        self.assertEqual(payload['episode'],1)
        self.assertEqual(payload['episodeFocus']['duration']['maxSeconds'],75)
        text = creative.verify_brief(brief).decode()
        for expected in ['结果一','行动二','转折一']:
            self.assertIn(expected,text)
        for hidden in ['管理备注','PRIVATE','结果二','转折二']:
            self.assertNotIn(hidden,text)
        self.matrix.write_text('episode,turn\n1,新版转折\n')
        self.assertFalse(hub.fresh(self.root,t))
        with self.assertRaises(ValueError):
            creative.verify_brief(brief)
        old = self.task(episode=1,scope='formal')
        self.assertIn('新版转折',hub.checked_file(old,'input.txt').decode())
        self.matrix.write_text('episode,turn\nEP001,甲\n1,乙\n')
        with self.assertRaises(ValueError):
            self.task(episode=1,scope='formal')

    @patch('workflow_lib.writing_errors', return_value=[])
    def test_final_and_no_implicit_first_episode(self, _):
        t = self.task(scope='formal')
        self.assertNotIn('转折一',hub.checked_file(t,'input.txt').decode())
        t = self.task(scope='formal',episode=2,missingPreviousReason='试验夹具')
        focus = hub.read(hub.read(t)['brief'])['payload']['episodeFocus']
        self.assertEqual(focus['ending'],'closed')
        self.assertNotIn('next_action',focus['matrix'])
        self.assertIn('结果二',focus['matrix'].values())
        with self.assertRaises(ValueError):
            self.task(scope='formal',episode=1,episodeFocus=dict(targetSeconds=90))
