"""Exercise the public skill with an absent or simulated optional runtime."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'mm-write-short-drama' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import card_catalog as catalog
import showrunner as hub
import unified_brain as brain
from knowledge_lib import BUILTIN_KB


class CraftBridgeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.work = self.root / 'work'
        self.work.mkdir()
        self.state = self.root / 'state'
        self.runtime = self.state / 'engine' / 'runtime.py'
        environment = patch.dict(os.environ, MM_CRAFT_STATE=str(self.state))
        environment.start()
        self.addCleanup(environment.stop)
        runner = patch.object(hub.subprocess, 'run')
        self.run_model = runner.start()
        self.addCleanup(runner.stop)
        hub.configure(self.work, True, 'unified')

    def connect(self, **overrides):
        self.runtime.parent.mkdir(parents=True, exist_ok=True)
        self.runtime.touch()
        config = dict(enabled=True, project=str(SCRIPTS.parent))
        config.update(overrides)
        (self.state / 'settings.json').write_text(json.dumps(config), encoding='utf-8')

    def request(self, **overrides):
        spec = dict(request='试写一场，退票窗口快下班了。', target='scene:1', intent='trial')
        spec.update(overrides)
        return hub.request_task(self.work, spec)

    def test_clean_install_and_unavailable_runtime_keep_native_access(self):
        def check_native():
            request = self.request()
            self.assertNotIn('craft', request)
            packet = hub.checked_file(request['task'], 'input.txt').decode()
            self.assertIn('先独立构思', packet)
            self.assertIn('catalog --stage', packet)
            menu = catalog.catalog(self.work, request['task'], 'showrunner', 'dialogue', kb=BUILTIN_KB)
            self.assertTrue(hub.read(menu)['items'])

        check_native()
        self.assertFalse(self.state.exists())
        self.connect(enabled=False)
        check_native()
        self.connect(project=str(self.root / 'other-skill'))
        check_native()
        self.connect()
        self.runtime.unlink()
        check_native()
        self.run_model.assert_not_called()

    def test_bound_skill_defers_lookup_and_preserves_the_original_request(self):
        self.connect()
        question = '请按原句保留“先独立构思”，让售票员改口。'
        for mode, actor in (('unified', 'showrunner'), ('delegated', 'writer')):
            with self.subTest(mode=mode), patch.object(catalog, 'scoped') as read_cards:
                hub.configure(self.work, True, mode)
                request = self.request(request=question, keyScene=True)
                route = request['craft']
                self.assertEqual(route['phase'], 'independent_first')
                self.assertEqual(route['risk'], 'key')
                self.assertNotIn('cards', route)
                args = route['consult_argv']
                self.assertIn(str(self.runtime), args)
                self.assertEqual(args[args.index('--work') + 1], str(self.work))
                self.assertEqual(args[args.index('--actor') + 1], actor)
                self.assertNotIn(question, str(args))
                packet = hub.checked_file(request['task'], 'input.txt').decode()
                self.assertIn(question, packet)
                self.assertIn(f'"actor": "{actor}"', packet)
                self.assertIn('catalog --stage', packet)
                self.assertNotIn('source_note', packet)
                read_cards.assert_not_called()
        self.run_model.assert_not_called()

    def test_no_cards_blocks_both_routes(self):
        self.connect()
        for spec in (dict(writerCards=False), dict(request='别检索，试写。'),
                     dict(request='本轮不要用知识卡。'), dict(request='无卡创作。')):
            with self.subTest(spec=spec):
                request = self.request(**spec)
                self.assertNotIn('craft', request)
                self.assertNotIn(b'catalog', hub.checked_file(request['task'], 'input.txt'))
                with self.assertRaises(ValueError):
                    catalog.catalog(self.work, request['task'], 'showrunner', 'scene', kb=BUILTIN_KB)
        self.run_model.assert_not_called()

    def test_first_read_and_optional_verification(self):
        self.connect()
        candidate = hub.result(self.work, self.request()['task'], '甲：票给我。'.encode(),
                               dict(writerId='fixture'))
        for enabled in (False, None, True):
            with self.subTest(reviewerCards=enabled):
                self.run_model.reset_mock()
                options = {} if enabled is None else dict(reviewerCards=enabled)
                request = self.request(request='只诊断', intent='diagnosis',
                                       candidate=str(candidate), **options)
                self.assertNotIn('craft', request)
                task = request['task']
                self.assertNotIn(b'catalog', hub.checked_file(task, 'input.txt'))
                with self.assertRaises(ValueError):
                    hub.lookup_access(self.work, task, 'reviewer', None)
                reading = hub.first_read(self.work, task, '想知道谁买的票。'.encode(),
                                         dict(mode='same_conversation'))
                self.run_model.assert_not_called()
                self.run_model.return_value.stdout = b'{"cards":["fixture"]}'
                context = hub.context(self.work, task, reading)
                if enabled is True:
                    self.run_model.assert_called_once()
                    self.assertIn(str(reading), self.run_model.call_args.args[0])
                    self.assertEqual(context['craft']['cards'], ['fixture'])
                elif enabled is None:
                    self.run_model.assert_not_called()
                    self.assertEqual(context['craft']['phase'], 'optional_review')
                    self.assertNotIn('cards', context['craft'])
                else:
                    self.run_model.assert_not_called()
                    self.assertNotIn('craft', context)

    def plan_case(self):
        task = self.request()['task']
        original = hub.checked_file(task, 'input.txt')
        menu = catalog.catalog(self.work, task, 'showrunner', 'scene', kb=BUILTIN_KB)
        ids = [item['id'] for item in hub.read(menu)['items'][:2]]
        self.assertEqual(len(ids), 2)
        lookup = catalog.select(self.work, menu, ids)
        action = '售票员把卷帘门又往上推了一尺。'
        choices = [dict(cardId=key, disposition='adapted', reason='保留原先的拒绝',
                        appliesBecause='对手需要改变做法', exceptionCheck='没有更改锁句',
                        action=action) for key in ids]
        spec = dict(task=str(task), lookups=[str(lookup)], problem='改口缺少动作',
                    strategy='先关门再犹豫', expectedEffect='让观众看到选择', choices=choices)
        return task, original, ids, action, spec

    def test_action_only_keeps_receipts_out_of_the_writer_packet(self):
        self.connect()
        task, original, ids, action, spec = self.plan_case()
        plan = brain.compose(self.work, spec, action_only=True)
        packet = brain.plan_input(self.work, task, plan).decode()
        self.assertEqual(packet.count(action), 1)
        self.assertIn('退票窗口快下班了', packet)
        for private in (*ids, str(self.work), '_card_sha256', 'exceptionCheck', 'catalog --stage'):
            self.assertNotIn(private, packet)
        self.assertEqual(hub.read(plan)['adoptedCardIds'], ids)
        self.assertEqual(hub.checked_file(task, 'input.txt'), original)
        self.run_model.assert_not_called()

    def test_native_action_only_cli(self):
        task, original, ids, action, spec = self.plan_case()
        path = self.work / 'plan.json'
        path.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        argv = ['showrunner.py', str(self.work), 'plan', '--action-only', '--spec', str(path)]
        output = StringIO()
        with patch.object(sys, 'argv', argv), redirect_stdout(output):
            self.assertEqual(hub.main(), 0)
        plan = Path(json.loads(output.getvalue()))
        packet = brain.plan_input(self.work, task, plan).decode()
        self.assertEqual(packet.count(action), 1)
        self.assertNotIn('catalog --stage', packet)
        self.assertNotIn('cardId', packet)
        self.assertEqual(hub.read(plan)['adoptedCardIds'], ids)
        self.assertEqual(hub.checked_file(task, 'input.txt'), original)
        self.run_model.assert_not_called()
