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
from rehearsal import cue_sheet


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
        self.assertNotIn('pacing', hub.read(dispatched['output']))

    def test_whole_episode_counts_the_return_and_reveals_pacing_only_after_reading(self):
        focus = dict(wholeEpisode=True, targetSeconds=70, charsPerSecond=4, nonverbalSeconds=17.5)
        task = self.task(episode=1, episodeFocus=focus)
        text = '# 第1集\n## 1-1 日 内 家\n甲：你去哪？\n▲她开门。\n乙（低声）：回家。'
        runner = dict(argv=[sys.executable, '-c', f'print({text!r})'], writerId='fixture')
        run = hub.execute(self.root, task, runner)
        delivered = hub.checked_file(run['call'], 'input.txt').decode()
        self.assertIn('210', delivered)
        self.assertIn('本集结束', delivered)
        self.assertNotIn('返回本场正文', delivered)
        candidate = hub.read(run['output'])
        pacing = candidate['pacing']
        self.assertEqual(pacing['spoken_chars'], 5)
        self.assertEqual(pacing['action_text_chars'], 3)
        self.assertEqual(pacing['spoken_budget_min'], 210)
        self.assertEqual(pacing['planned_seconds'], round(5 / 4 + 17.5, 1))
        self.assertFalse(candidate['productionApproval'])
        review = self.task(intent='diagnosis', candidate=run['output'])
        packet = hub.checked_file(review, 'input.txt').decode()
        self.assertIn('你去哪', packet)
        for token in ('spoken_chars', '210', 'nonverbalSeconds', '17.5'):
            self.assertNotIn(token, packet)
        notes = hub.first_read(self.root, review, b'read', dict(mode='same_conversation'))
        self.assertEqual(hub.context(self.root, review, notes)['verification']['pacing'], pacing)

    def test_windows_follow_the_candidate_only_after_anonymous_reading(self):
        text = '甲：我知道。\n▲乙放下筷子。\n乙：行。'
        author = dict(writerId='fixture')
        plan = dict(script_sha256=cue_sheet(text)['script_sha256'], beats=[
            dict(through=2, end=1, holds=[dict(kind='emotion', place='after',
                                             seconds=1, cue='先看筷子停住')]),
            dict(through=3, end=5)])
        task = self.task(episodeFocus=dict(wholeEpisode=True, targetSeconds=5,
                                          charsPerSecond=3, nonverbalSeconds=2))
        output = hub.result(self.root, task, text.encode(), author, rehearsal=plan)
        pacing = hub.read(output)['pacing']
        self.assertEqual(pacing['planned_seconds'], 3.3)
        self.assertEqual(pacing['rehearsal']['short_beats'], [1])
        self.assertEqual(pacing['rehearsal']['target_delta_seconds'], 0)
        self.assertEqual(json.loads(hub.checked_file(output, 'rehearsal.json')), plan)
        review = self.task(intent='diagnosis', candidate=str(output))
        packet = hub.checked_file(review, 'input.txt').decode()
        for token in ('先看筷子停住', 'short_beats', plan['script_sha256']):
            self.assertNotIn(token, packet)
        notes = hub.first_read(self.root, review, b'notes', dict(mode='same_conversation'))
        self.assertEqual(hub.context(self.root, review, notes)['verification']['pacing'], pacing)
        with self.assertRaises(ValueError):
            hub.result(self.root, task, (text+'\n乙：慢点。').encode(), author, rehearsal=plan)
        for invalid in (self.task(), review):
            with self.assertRaises(ValueError):
                hub.result(self.root, invalid, text.encode(), author, rehearsal=plan)
        with self.assertRaises(ValueError):
            hub.result(self.root, task, b'detail', author, 'failed', rehearsal=plan)
        retry = hub.result(self.root, task, text.encode(), author)
        self.assertNotIn('rehearsal', hub.read(retry)['pacing'])

    def test_pacing_is_opt_in_and_never_aggregates_multiple_episodes(self):
        author = dict(writerId='fixture')
        scene = self.task(episodeFocus=dict(wholeEpisode=False, targetSeconds=70))
        self.assertIn('本场结束', hub.checked_file(scene, 'input.txt').decode())
        self.assertNotIn('pacing', hub.read(hub.result(self.root, scene, b'text', author)))
        task = self.task(episodeFocus=dict(wholeEpisode=True))
        plain = hub.read(hub.result(self.root, task, '甲：走。'.encode(), author))
        self.assertEqual(plain['pacing']['spoken_chars'], 1)
        self.assertNotIn('planned_seconds', plain['pacing'])
        for status in ('needs_material', 'failed'):
            self.assertNotIn('pacing', hub.read(hub.result(self.root, task, b'detail', author, status)))
        merged = '# 第1集\n甲：走。\n# 第2集\n乙：快走。\n'.encode()
        result = hub.result(self.root, task, merged, author)
        self.assertEqual(hub.checked_file(result, 'text.md'), merged)
        self.assertEqual(set(hub.read(result)['pacing']), {'warning'})

    @patch('workflow_lib.writing_errors', return_value=[])
    def test_whole_episode_uses_frozen_formal_range_and_single_target(self, _):
        focus = dict(wholeEpisode=True, charsPerSecond=4, nonverbalSeconds=20)
        original = self.task(scope='formal', episodeFocus=focus)
        with self.assertRaises(ValueError):
            self.task(scope='formal', episodeFocus=dict(focus, nonverbalSeconds=76))
        (self.root/'.drama/production-specs.json').write_text(json.dumps(dict(
            duration=dict(minSeconds=80, maxSeconds=80, targetSeconds=80))))
        changed = self.task(scope='formal', episodeFocus=focus)
        for task, current, budgets in ((original, False, (160, 220)), (changed, True, (240, 240))):
            candidate = hub.read(hub.result(self.root, task, '甲：走。'.encode(), dict(writerId='fixture')))
            self.assertEqual(candidate['currentAtReturn'], current)
            pacing = candidate['pacing']
            self.assertEqual((pacing['spoken_budget_min'], pacing['spoken_budget_max']), budgets)

    def test_explicit_target_overrides_upper_bound_for_reserves(self):
        (self.root/'.drama/production-specs.json').write_text(json.dumps(dict(
            duration=dict(minSeconds=60, maxSeconds=100, targetSeconds=80))))
        with self.assertRaisesRegex(ValueError, 'nonverbalSeconds'):
            hub.episode_focus.prepare(self.root, dict(episodeFocus=dict(
                wholeEpisode=True, nonverbalSeconds=85)), True)

    def test_revision_recounts_the_whole_return_without_expanding_an_unmarked_scene(self):
        author = dict(writerId='fixture')
        before = '甲：走。\n乙：去哪？\n'.encode()
        after = '甲：快走。\n乙：去哪？\n'.encode()
        args = dict(intent='revision', allowedLines=[[1, 1]], writerId='fixture',
                    readerFeeling='fixture', problem='fixture')
        focus = dict(wholeEpisode=True, targetSeconds=70)
        scene = hub.result(self.root, self.task(), before, author)
        with self.assertRaises(ValueError):
            self.task(**args, candidate=str(scene), episodeFocus=focus)
        full = hub.result(self.root, self.task(episodeFocus=focus), before, author)
        revision = self.task(**args, candidate=str(full))
        updated = hub.read(hub.result(self.root, revision, after, author))
        self.assertEqual(hub.read(full)['pacing']['spoken_chars'], 3)
        self.assertEqual(updated['pacing']['spoken_chars'], 4)
        self.assertEqual(updated['pacing']['target_max_seconds'], 70)
        self.assertNotIn('planned_seconds', updated['pacing'])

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

    def test_invalid_pacing_assumptions(self):
        focus = dict(wholeEpisode=True, targetSeconds=70)
        for invalid in [dict(wholeEpisode=1), dict(wholeEpisode='true'), dict(charsPerSecond=4),
                        dict(nonverbalSeconds=1), dict(wholeEpisode=True, nonverbalSeconds=0),
                        dict(focus, charsPerSecond=True), dict(focus, charsPerSecond=0),
                        dict(focus, charsPerSecond=float('inf')), dict(focus, nonverbalSeconds=-1),
                        dict(focus, nonverbalSeconds=70.1), dict(focus, nonverbalSeconds=False),
                        dict(focus, nonverbalSeconds=float('nan'))]:
            with self.subTest(focus=invalid), self.assertRaises(ValueError):
                self.task(episodeFocus=invalid)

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
