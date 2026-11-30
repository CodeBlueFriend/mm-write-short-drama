"""Cross-work fixtures verify isolation, not literary quality or author preference."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'mm-write-short-drama/scripts'
sys.path.insert(0, str(SCRIPTS))
import showrunner as h
import creative_workflow as c


class WorkBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def project(self, name, start='original', **updates):
        p = self.root / name; p.mkdir(); h.configure(p, True)
        spec = dict(title=name, start=start, authorIntent=name+'的作者意图', genre='喜剧', audience='成年观众')
        spec.update(updates)
        if start != 'original':
            (p/'source.md').write_text('陌生原稿：夜班护士把呼叫器留在桌上。\n', encoding='utf-8')
            spec['sources'] = [dict(path='source.md', kind='original' if start=='adaptation' else 'scene')]
        h.set_work(p, spec)
        return p

    def draft(self, p, text='候选正文。', **extra):
        spec = dict(request='试写一场', target='scene:1', **extra)
        task = Path(h.request_task(p, spec)['task'])
        candidate = h.result(p, task, text.encode(), dict(writerId='fixture', mode='same_conversation'))
        return task, candidate

    def test_three_starts_and_a_b_a_restore(self):
        a = self.project('A独有角色与伏笔', genre='家庭悬疑')
        ta, ca = self.draft(a, 'A独有锁句。', mustKeep=['A独有锁句。'])
        selected = h.decide(a, dict(task=str(ta), candidate=str(ca), reason='合成选择', decisionId='one'))
        b = self.project('B素材改编', start='adaptation', genre='职场喜剧')
        tb, _ = self.draft(b)
        packet = h.checked_file(tb, 'input.txt').decode()
        self.assertNotIn('A独有', packet); self.assertIn('夜班护士', packet)
        d = self.project('C接手旧稿', start='existing_draft', genre='医疗剧情')
        imported = h.import_draft(d, dict(path='source.md'))
        review_task = Path(h.request_task(d, dict(request='诊断陌生草稿', target='scene:1', candidate=str(imported)))['task'])
        self.assertEqual(h.read(review_task)['role'], 'reviewer')
        self.assertNotIn('作者意图', h.checked_file(review_task, 'input.txt').decode())
        self.assertEqual(h.status(a, 'scene:1')['selected'], selected)
        again, _ = self.draft(a, "A独有锁句。")
        self.assertEqual(h.read(again)['before'], str(ca))
        self.assertEqual(c.snapshot_text(ca).decode(), 'A独有锁句。')
        self.assertNotIn('夜班护士', h.checked_file(again,'input.txt').decode())
        self.assertEqual(h.infer('从一句话开发原创'), 'development')
        dev = Path(h.request_task(b,dict(request='素材改编',target='development'))['task'])
        self.assertEqual(h.read(dev)['role'], 'showrunner')
        self.assertIn('夜班护士', h.checked_file(dev,'input.txt').decode())

    def test_foreign_snapshot_and_source_rejected(self):
        a = self.project('A'); b = self.project('B')
        _, ca = self.draft(a)
        with self.assertRaises(ValueError):
            h.request_task(b,dict(request='诊断',target='scene:1',candidate=str(ca)))
        with self.assertRaises(ValueError):
            h.import_draft(b,dict(path='../A/source.md'))
        (a/'source.md').write_text('外来稿件')
        (b/'link.md').symlink_to(a/'source.md')
        with self.assertRaises(ValueError): h.import_draft(b,dict(path='link.md'))

    def test_work_and_sources_change_invalidate_inflight_tasks(self):
        p = self.project('改编',start='adaptation'); task, candidate = self.draft(p)
        old = h.work(p); profile = dict(old['profile'], authorIntent='新的作者意图')
        h.set_work(p,profile)
        self.assertEqual(h.work(p)['workId'],old['workId']); self.assertFalse(h.fresh(p,task))
        new, _ = self.draft(p)
        (p/'source.md').write_text('素材换成别的原文。')
        self.assertFalse(h.fresh(p,new)); self.assertTrue(candidate.exists())

    def test_reader_work_context_only_after_first_read(self):
        p = self.project('旧稿',start='existing_draft')
        _, candidate = self.draft(p)
        t = Path(h.request_task(p,dict(request='诊断',target='scene:1',candidate=str(candidate)))['task'])
        self.assertNotIn('作者意图',h.checked_file(t,'input.txt').decode())
        reading = h.first_read(p,t,b'fixture first read',dict(mode='same_conversation'))
        context = h.context(p,t,reading)
        self.assertIn('作者意图',context['verification']['work']['authorIntent'])
        self.assertIn('夜班护士',context['verification']['workSources'][0]['text'])

    def test_pre_upgrade_task_without_work_remains_current(self):
        p = self.root/'legacy'; p.mkdir(); h.configure(p,True)
        task, _ = self.draft(p)
        old = h.read(task)
        old['binding']['files'].pop('.drama/creative/hub/work.json')
        old.pop('workProfile')
        task.write_bytes(h.encoded(old))
        self.assertTrue(h.fresh(p,task))
        h.set_work(p,dict(title='旧作',start='original',authorIntent='恢复',genre='待定',audience='待定'))
        self.assertFalse(h.fresh(p,task))

    def test_experience_is_explicit_version_bound_proposal(self):
        p = self.project('A'); t, candidate = self.draft(p)
        h.decide(p,dict(task=str(t),candidate=str(candidate),reason='合成选择',decisionId='one'))
        spec = dict(target='scene:1',candidate=str(candidate),quote='候选正文',method='方法示意',
                    conditions='适用于场内对峙',exceptions='不适用于信息揭晓',userQuote='合成用户：同意跨剧复用此方法',messageRef='fixture')
        with self.assertRaises(ValueError): h.experience(p,spec)
        path = h.experience(p,dict(spec,scope='cross_work',confirmed=True))
        self.assertEqual(h.read(path)['status'],'pending_knowledge_ingest')
        self.assertFalse((p/'knowledge-base').exists())
        with self.assertRaises(ValueError): h.experience(p,dict(spec,scope='cross_work',confirmed=True,quote='不存在的原句'))

    def test_cli_work_and_local_import(self):
        p = self.root/'cli'; p.mkdir(); (p/'draft.md').write_text('来稿正文。')
        spec = self.root/'spec.json'
        spec.write_text(json.dumps(dict(title='来稿',start='existing_draft',authorIntent='只诊断',genre='悬疑',audience='成人',sources=[dict(path='draft.md',kind='scene')])))
        call = subprocess.run([sys.executable,str(SCRIPTS/'showrunner.py'),str(p),'work','--spec',str(spec)],capture_output=True,text=True)
        self.assertEqual(call.returncode,0,call.stderr)
        spec.write_text(json.dumps(dict(path='draft.md')))
        call = subprocess.run([sys.executable,str(SCRIPTS/'showrunner.py'),str(p),'import-draft','--spec',str(spec)],capture_output=True,text=True)
        self.assertEqual(call.returncode,0,call.stderr)
        self.assertEqual(c.snapshot_text(json.loads(call.stdout)).decode(),'来稿正文。')

if __name__ == '__main__': unittest.main()
