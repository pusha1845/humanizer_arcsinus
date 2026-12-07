#!/usr/bin/env python3
"""Technical regression tests. Not a literary evaluation or agent run."""
import argparse
import json
import tempfile
import unittest
from pathlib import Path
import prepare_author as p


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)/'run'
        self.session = 'writer-fixture-01'
        self.topic = 'Тема, которую автор ещё не видел'
        self.facts = Path(self.temp.name)/'facts.json'
        self.raw = {'sources': [
            {'id':'S02','title':'Источник 2','locator':'https://example.com/2','kind':'наблюдение','status':'checked'},
            {'id':'S01','title':'Источник 1','locator':'https://example.com/1','kind':'документация','status':'checked'}],
            'cards': [
            {'id':'F02','source_ids':['S02'],'text':'Содержание второй карточки.','limits':'Не является статистикой.','locator':'раздел 2'},
            {'id':'F01','source_ids':['S01'],'text':'Содержание первой карточки.\n\nВторая строка.','limits':'','locator':'раздел 1'}]}
        self.facts.write_bytes(p.json_bytes(self.raw))

    def warm(self):
        p.warmup(argparse.Namespace(run=self.run, author_session=self.session, reading_set=None))

    def prep_outputs(self, status='complete', compacted=False):
        prep=self.run/'preparation'
        ids=[r['id'] for r in p.read_json(prep/'reading-set.json')]
        (prep/'reading-log.json').write_bytes(p.json_bytes({'author_session':self.session,'texts':[{'id':i,'status':status} for i in ids],'context_compacted':compacted}))
        for name in ['language-output.md','narrative-output.md']:
            (prep/name).write_text('Тестовый непустой артефакт. Не работа модели.',encoding='utf-8')

    def reveal(self, allow=False, session=None, profile='editorial'):
        p.reveal(argparse.Namespace(run=self.run, author_session=session or self.session, topic=self.topic, facts=self.facts, profile=profile, requirements=None, allow_degraded=allow))

    def write(self, session=None):
        p.write_assignment(argparse.Namespace(run=self.run, author_session=session or self.session))

    def test_full_flow_and_minimal_assignment(self):
        self.warm()
        prep=self.run/'preparation'
        for f in prep.iterdir():
            self.assertNotIn(self.topic, f.read_text(encoding='utf-8'))
            self.assertNotIn('Содержание первой карточки', f.read_text(encoding='utf-8'))
        self.assertFalse((self.run/'writing').exists())
        self.prep_outputs(); self.reveal()
        writing=self.run/'writing'
        context=(writing/'05-context.md').read_text(encoding='utf-8')
        self.assertIn(self.topic,context)
        self.assertIn('Редакция arcsinus',context)
        self.assertIn('Не является статистикой.',context)
        self.assertIn('Вторая строка.',context)
        self.assertLess(context.index('## F01'),context.index('## F02'))
        self.assertFalse((writing/'05b-article.md').exists())
        with self.assertRaises(OSError): self.write()
        (writing/'transfer-output.md').write_text('Тестовая проба',encoding='utf-8')
        self.write()
        self.assertEqual((writing/'05b-article.md').read_text(encoding='utf-8'),f'Напиши статью на тему «{self.topic}».\n')
        self.assertEqual(p.read_json(writing/'article-input.manifest.json')['assignment_sha256'],p.sha((writing/'05b-article.md').read_bytes()))
        with self.assertRaises(ValueError): self.write()

    def test_incomplete_reading_needs_explicit_degraded(self):
        self.warm(); self.prep_outputs(status='partial')
        with self.assertRaises(ValueError): self.reveal()
        self.reveal(allow=True)
        self.assertTrue(p.read_json(self.run/'writing'/'manifest.json')['degraded_reasons'])

    def test_unknown_compaction_needs_explicit_degraded(self):
        self.warm(); self.prep_outputs(compacted=None)
        with self.assertRaises(ValueError): self.reveal()
        self.reveal(allow=True)
        self.assertIn('Context compaction unknown',p.read_json(self.run/'writing'/'manifest.json')['degraded_reasons'])

    def test_wrong_session_and_missing_exercises(self):
        self.warm()
        with self.assertRaises(ValueError): self.reveal(session='other')
        self.prep_outputs()
        (self.run/'preparation'/'language-output.md').unlink()
        with self.assertRaises(OSError): self.reveal()

    def test_detect_tampering(self):
        self.warm(); self.prep_outputs()
        path=self.run/'preparation'/'03-language.md'
        path.write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError): self.reveal()

    def test_detect_changed_outputs_and_session_at_write(self):
        self.warm(); self.prep_outputs(); self.reveal()
        (self.run/'writing'/'transfer-output.md').write_text('Test',encoding='utf-8')
        with self.assertRaises(ValueError): self.write('other')
        (self.run/'preparation'/'narrative-output.md').write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError): self.write()

    def test_all_profiles(self):
        for profile, name in [('business','Александр Обысов'),('engineering','Артём Потёмин'),('organization','Ксения Филиппова'),('editorial','Редакция arcsinus')]:
            self.assertIn(name,p.render_context(self.raw,self.topic,profile,'').decode())

    def test_fact_schema_rejects_invalid_links_and_global_thesis(self):
        self.raw['cards'][0]['source_ids']=['unknown']
        with self.assertRaises(ValueError): p.validate_facts(self.raw)
        self.raw['cards'][0]['source_ids']=['S02']
        self.raw['sources'][0]['status']='unavailable'
        with self.assertRaises(ValueError): p.validate_facts(self.raw)
        self.raw['sources'][0]['status']='checked'
        self.raw['thesis']='A pre-written argument'
        with self.assertRaises(ValueError): p.validate_facts(self.raw)

    def test_reading_set_rejects_duplicates_excluded(self):
        rows=p.read_json(p.ROOT/'assets'/'reading-set.json')
        self.assertEqual(len(p.validate_reading_set(rows)),8)
        rows[1]['url']=rows[0]['url']
        with self.assertRaises(ValueError): p.validate_reading_set(rows)
        rows=p.read_json(p.ROOT/'assets'/'reading-set.json')
        rows[0]['url']='https://agima.ru/article'
        with self.assertRaises(ValueError): p.validate_reading_set(rows)

    def test_no_overwrite_or_inside_skill(self):
        self.warm()
        with self.assertRaises(ValueError): self.warm()
        with self.assertRaises(ValueError): p.run_path(p.ROOT/'run')

if __name__=='__main__': unittest.main()
