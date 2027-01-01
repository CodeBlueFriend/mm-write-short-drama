"""Check what each role actually sees, without scoring a script's quality."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'mm-write-short-drama' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent / 'evals' / 'fixtures'))
import creative_workflow as creative
import showrunner as hub
import workflow_lib as workflow
from workflow_fixture import confirm, finish_review, seed


TEXT = """## 1-1 日 内 车站
甲：走吧。
▲乙拉住行李车。

甲：晚点了。
乙：你还等谁？
<!-- 内部批注 -->
▲甲掏出一张票。
乙：走吧。
甲：你先上。
## 1-2 日 外 站台
甲：走吧。
## 本集连续性更新
账本答案
"""


class SceneExchangeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, MM_CRAFT_STATE=str(self.root / 'empty-state'))
        env.start()
        self.addCleanup(env.stop)
        hub.configure(self.root, True)

    def task(self, **extra):
        spec = dict(request='试写车站这一场', target='scene:1', writerCards=False)
        spec.update(extra)
        return hub.request_task(self.root, spec)['task']

    def reading(self):
        candidate = hub.result(self.root, self.task(), TEXT.encode(), dict(writerId='fixture'))
        task = self.task(intent='diagnosis', candidate=str(candidate), reviewerCards=False,
                         facts=['作者说明'])
        notes = hub.first_read(self.root, task, '我以为他会走。'.encode(),
                               dict(mode='same_conversation'))
        return task, notes

    def test_brief_reaches_both_writers_once_without_expanding_revision_scope(self):
        for mode, executor in [('unified', 'drama_showrunner'), ('delegated', 'drama_writer')]:
            hub.configure(self.root, True, mode)
            with self.subTest(mode=mode):
                scene = self.task()
                episode = self.task(episode=1, episodeFocus=dict(wholeEpisode=True))
                candidate = hub.result(self.root, scene, TEXT.encode(), dict(writerId='fixture'))
                revision = self.task(intent='revision', candidate=str(candidate), writerId='fixture',
                                     readerFeeling='没接住', problem='只改一句', allowedLines=[[6, 6]])
                for task in (scene, episode, revision):
                    record = hub.read(task)
                    self.assertEqual(record['executor'], executor)
                    brief = creative.verify_brief(record['brief']).decode()
                    self.assertEqual(brief.count('遮住下一句'), 1)
                    packet = hub.checked_file(task, 'input.txt').decode()
                    self.assertEqual(packet.count('遮住下一句'), 1)
                    self.assertEqual(packet.count('为什么肯让到这一步'), 1)
                    self.assertIn(brief, packet)
                with self.assertRaises(ValueError):
                    hub.result(self.root, revision, TEXT.replace('晚点了', '来了').encode(),
                               dict(writerId='fixture'))
                self.assertEqual(creative.snapshot_text(candidate), TEXT.encode())

    def test_no_second_pass_prompt_or_hidden_data_in_first_read(self):
        task, notes = self.reading()
        packet = hub.checked_file(task, 'input.txt').decode()
        context = hub.context(self.root, task, notes)
        self.assertIn('对手', context['sceneCheck'])
        self.assertIn('有代价的让步', context['sceneCheck'])
        self.assertNotIn('exchange', context)
        self.assertEqual(context['verification']['facts'], ['作者说明'])
        self.assertEqual(context['firstReadNotes'], '我以为他会走。')
        self.assertIn('你还等谁？', packet)
        for private in ('作者说明', '账本答案', '内部批注', '遮住下一句', context['sceneCheck']):
            self.assertNotIn(private, packet)

    def test_exact_substring_keeps_original_lines_and_omits_blanks_and_comments(self):
        task, notes = self.reading()
        found = hub.scene_context(self.root, task, notes, quote='还等谁')['exchange']
        self.assertEqual(found['line'], 6)
        lines = TEXT.splitlines()
        self.assertEqual(found['rows'], [dict(line=i, text=lines[i - 1]) for i in (3, 5, 6, 8, 9)])
        self.assertEqual(hub.scene_context(self.root, task, notes, line=6)['exchange'], found)
        self.assertEqual(hub.checked_file(notes, 'notes.md'), '我以为他会走。'.encode())

    def test_packet_excludes_hidden_lines_even_when_selection_skips_heading(self):
        raw = ('## 本集控制信息\n本段仅编剧可见\n## 1-1 日 内 车站\n甲：走吧。\n'
               '<!--\n批注正文\n-->\n乙：你先去。\n')
        (self.root / 'previous.md').write_text(raw, encoding='utf-8')
        candidate = hub.result(self.root, self.task(), TEXT.encode(), dict(writerId='fixture'))
        def diagnosis(n):
            return self.task(intent='diagnosis', candidate=str(candidate),
                             audienceSources=[dict(path='previous.md', start=n, end=n)])
        for n in (2, 6, 7):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, 'maintenance'):
                diagnosis(n)
        packet = hub.checked_file(diagnosis(8), 'input.txt').decode()
        self.assertIn('乙：你先去。', packet)
        self.assertNotIn('批注正文', packet)
        self.assertNotIn('本段仅编剧可见', packet)

    def test_cast_list_is_not_a_turn_and_compact_heading_ends_a_scene(self):
        raw = ('## 1-1 日 内 排练室\n人物：小何、教练\n▲教练点头。\n'
               '小何：我上。\n##1-2 日 外 操场\n▲队员散开。\n')
        found = hub.scene_exchange(raw, quote='小何')
        self.assertEqual([r['line'] for r in found['rows']], [3, 4])
        self.assertEqual(hub.scene_exchange(raw, line=6)['rows'], [dict(line=6, text='▲队员散开。')])
        with self.assertRaises(ValueError):
            hub.scene_exchange(raw, line=2)

    def test_repeated_dialogue_needs_coordinates_and_never_crosses_a_scene(self):
        task, notes = self.reading()
        with self.assertRaisesRegex(ValueError, 'line'):
            hub.scene_context(self.root, task, notes, quote='甲：走吧。')
        last = hub.scene_context(self.root, task, notes, quote='甲：走吧。', line=12)['exchange']
        self.assertEqual(last['line'], 12)
        self.assertEqual(last['rows'], [dict(line=12, text='甲：走吧。')])
        prior = hub.scene_context(self.root, task, notes, quote='你先上')['exchange']
        self.assertEqual([r['line'] for r in prior['rows']], [8, 9, 10])

    def test_cli_requires_disambiguation_and_reports_original_coordinates(self):
        task, notes = self.reading()
        command = [sys.executable, '-B', str(SCRIPTS / 'showrunner.py'), str(self.root),
                   'context', '--task', str(task), '--reading', str(notes), '--quote', '甲：走吧。']
        ambiguous = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(ambiguous.returncode, 0)
        self.assertIn('line', ambiguous.stderr)
        success = subprocess.run(command + ['--line', '2'], capture_output=True, text=True)
        self.assertEqual(success.returncode, 0, success.stderr)
        context = json.loads(success.stdout)
        self.assertEqual(context['exchange']['line'], 2)
        self.assertEqual([r['line'] for r in context['exchange']['rows']], [2, 3, 5])
        self.assertEqual(context['sceneCheck'], workflow.SCENE_CHECK)

    def test_rejects_unseen_blank_and_conflicting_selectors(self):
        task, notes = self.reading()
        invalid = [dict(quote=q) for q in ('', '   ', '内部批注', '账本答案', '不存在')]
        invalid.extend(dict(line=i) for i in (0, 4, 7, 14, 15, True, 6.0))
        invalid.append(dict(quote='还等谁', line=5))
        for selector in invalid:
            with self.subTest(selector=selector), self.assertRaises(ValueError):
                hub.scene_context(self.root, task, notes, **selector)

    def test_loose_headings_do_not_disclose_notes_or_hide_a_speaker(self):
        text = ('\ufeff### 本集控制信息：\n保密\n1-1 夜 内 大厅\n**夜班员：请进。**\n'
                '内景 门厅 夜\n她进门。\n本集连续性更新\n保密\n')
        rows = hub.scene_exchange(text, quote='请进')['rows']
        self.assertEqual(rows, [dict(line=4, text='**夜班员：请进。**')])
        self.assertNotIn('保密', str(workflow.actor_lines(text)))
        self.assertEqual(hub.scene_exchange(text, line=6)['rows'], [dict(line=6, text='她进门。')])

    def test_context_requires_same_task_and_fresh_reading(self):
        task, notes = self.reading()
        _, other = self.reading()
        with self.assertRaises(ValueError):
            hub.scene_context(self.root, task, other, line=6)
        (self.root / 'locked-decisions.md').write_text('更新约定', encoding='utf-8')
        with self.assertRaises(ValueError):
            hub.scene_context(self.root, task, notes, quote='你先上')

    def test_review_accepts_existing_format_but_rejects_non_actor_quotes(self):
        task, notes = self.reading()
        report = dict(reviewer='fixture', recommendation='preserve', keep='你先上。', firstLoss=None)
        issue = dict(quote='晚点了。', kind='taste', audienceEffect='读得慢', problem='用词')
        for hidden in ('内部批注', '账本答案'):
            with self.assertRaises(ValueError):
                hub.review(self.root, task, notes, dict(report, keep=hidden))
            with self.assertRaises(ValueError):
                hub.review(self.root, task, notes, dict(report, issues=[dict(issue, quote=hidden)]))
        saved = hub.review(self.root, task, notes, dict(report, issues=[issue]))
        self.assertFalse(hub.read(saved)['productionApproval'])

    def test_formal_review_exposes_scene_check_only_in_second_pass(self):
        project = self.root / 'formal'
        seed(project)
        confirm(project)
        for stage in ('batch', 'final'):
            with self.subTest(stage=stage):
                session, _ = finish_review(project, stage, ['001', '002'])
                for chunk in session['chunks']:
                    body = (project / chunk['path']).read_text(encoding='utf-8')
                    self.assertNotIn(workflow.SCENE_CHECK, body)
                    self.assertNotIn('遮住下一句', body)
                record = workflow.read_json(workflow.session_path(project, session['sessionId']))
                context = (project / record['contextPath']).read_text(encoding='utf-8')
                self.assertEqual(context.count(workflow.SCENE_CHECK), 1)
