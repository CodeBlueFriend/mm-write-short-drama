"""Exercise the public CLI and actual, versioned card files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/'mm-write-short-drama/scripts'
sys.path.insert(0, str(SCRIPTS))
import card_catalog as cc
import showrunner as hub
import unified_brain as brain
from knowledge_lib import BUILTIN_KB, read_card, render_card


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root/'story'
        self.project.mkdir()
        self.kb = self.root/'knowledge-base'
        (self.kb/'cards').mkdir(parents=True)
        self.key = 'RULE-B90982742F'
        self.path = self.kb/'cards'/(self.key+'.md')
        shutil.copy(BUILTIN_KB/'cards'/self.path.name, self.path)
        hub.configure(self.project, True)
        self.task = hub.request_task(self.project, dict(request='试写餐桌戏',target='scene:1'))['task']

    def cli(self, *args):
        data = subprocess.check_output([sys.executable, SCRIPTS/'showrunner.py', self.project, *args])
        return Path(json.loads(data))

    def menu(self, **kw):
        return cc.catalog(self.project, self.task, 'showrunner', 'dialogue', **kw)

    def edit(self, **kw):
        card = read_card(self.path)
        del card['_path']
        self.path.write_text(render_card(dict(card, **kw)), encoding='utf-8')

    def test_semantic_choice_without_keyword_hit_and_compact_input(self):
        menu = self.cli('catalog','--task',self.task,'--stage','dialogue','--query','ZXQ99')
        items = hub.read(menu)['items']
        self.assertEqual(items[0]['card_origin'], 'personal')
        self.assertEqual(sum(item['id']==self.key for item in items), 1)
        lookup = self.cli('select','--catalog',menu,'--card-id',self.key)
        card = hub.read(lookup)['cards'][0]
        self.assertEqual(card['_path'], str(self.path))
        spec = dict(task=str(self.task), problem='母亲重复', strategy='女儿先收碗',
                    expectedEffect='留下吃饭', lookups=[str(lookup)],
                    alternative=dict(action='打破碗',cost='吵醒孩子',whyRejected='破坏静默'),
                    choices=[dict(cardId=self.key, disposition='adapted', reason='劝说',
                                  appliesBecause='要人留下', exceptionCheck='无锁句', action='换个请求')])
        plan = brain.compose(self.project, spec)
        packet = brain.plan_input(self.project, self.task, plan).decode()
        self.assertIn(card['rule'], packet)
        self.assertIn(card['exceptions'][0], packet)
        for excluded in (str(self.path), '打破碗', 'positive_example', 'search_terms'):
            self.assertNotIn(excluded, packet)
        self.edit(title='已变更')
        with self.assertRaises(ValueError):
            brain.plan_input(self.project, self.task, plan)

    def test_draft_cannot_resurface_as_bundled(self):
        self.edit(status='draft')
        self.assertNotIn(self.key, [i['id'] for i in hub.read(self.menu())['items']])
        hit = hub.lookup(self.project,self.task,'showrunner','言语行动','dialogue')
        self.assertNotIn(self.key, [c['id'] for c in hub.read(hit)['cards']])

    def test_page_and_version_boundaries(self):
        page = self.menu(limit=1)
        with self.assertRaises(ValueError):
            cc.select(self.project, self.menu(offset=1), [self.key])
        with self.assertRaises(ValueError):
            cc.select(self.project, page, [self.key, self.key])
        self.edit(rule='已换方法')
        with self.assertRaises(ValueError):
            cc.select(self.project, page, [self.key])
        self.edit(genre=['family'])
        other = hub.read(self.menu(genre='crime'))['items']
        self.assertEqual([i['card_origin'] for i in other if i['id'] == self.key], ['builtin'])

    def test_actual_writer_and_reader_packets(self):
        text = hub.checked_file(self.task, 'input.txt').decode()
        self.assertIn('"actor": "showrunner"', text)
        self.assertIn('catalog --stage', text)
        self.assertIn('select --catalog', text)
        hub.configure(self.project, True, 'delegated')
        delegated = hub.request_task(self.project,dict(request='试写',target='scene:3'))['task']
        self.assertIn('"actor": "writer"', hub.checked_file(delegated,'input.txt').decode())

    def test_access_and_anonymous_reading(self):
        task = hub.request_task(self.project,dict(request='试写',target='scene:2',writerCards=False))['task']
        self.assertNotIn(b'catalog', hub.checked_file(task,'input.txt'))
        with self.assertRaises(ValueError):
            cc.catalog(self.project, task, 'showrunner', 'dialogue')
        draft = hub.result(self.project,self.task,b'text',dict(writerId='test'))
        review = hub.request_task(self.project,dict(request='审核',target='scene:1',
                                                  intent='diagnosis',candidate=str(draft)))['task']
        with self.assertRaises(ValueError):
            cc.catalog(self.project, review, 'showrunner', 'review')
        self.assertNotIn(b'catalog', hub.checked_file(review,'input.txt'))
        reading = hub.first_read(self.project, review, b'first', dict(mode='same_conversation'))
        self.assertIn('catalog', hub.context(self.project,review,reading)['lookup']['discovery'])
        menu = cc.catalog(self.project, review, 'reviewer', 'review', reading=reading)
        self.assertEqual(hub.read(cc.select(self.project,menu,[self.key]))['actor'], 'reviewer')
        hub.configure(self.project,False)
        with self.assertRaises(ValueError):
            cc.select(self.project,menu,[self.key])
