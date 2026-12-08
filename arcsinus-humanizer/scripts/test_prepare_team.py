#!/usr/bin/env python3
"""Technical fixtures only, never claim that an agent actually read or wrote them."""
import argparse
import tempfile
import unittest
from pathlib import Path
import prepare_team as p

class TeamTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.run=self.base/'run';self.topic='Уникальная тема 42xyz'
        self.sessions={r:r+'-actual-fixture' for r in p.ROLES}
        self.facts=self.base/'facts.json'
        self.raw={'sources':[{'id':'S01','title':'Источник','locator':'https://example.com','kind':'документация','status':'checked'}], 'cards':[{'id':'F01','source_ids':['S01'],'text':'Уникальная фактура 42xyz','limits':'Не считать доказанным прогноз.','locator':'раздел 1'}]}
        self.facts.write_bytes(p.json_bytes(self.raw))
        self.concept='Мой замысел для писателя.\n\nХочу проверить связь двух наблюдений. В середине меняется сам вопрос.\n\n  Свободный текст, даже с необычными пробелами.\n'
    def warm(self,override=None):
        values={r+'_session':s for r,s in self.sessions.items()};values.update(override or {})
        p.warmup(argparse.Namespace(run=self.run,dramaturg_reading_set=None,writer_reading_set=None,**values))
    def prep(self,role=None,status='complete',compacted=False):
        for r in p.PREP_OUTPUTS:
            if role and r!=role:continue
            directory=self.run/(r+'-preparation');rs=p.read_json(directory/'reading-set.json')
            (directory/'reading-log.json').write_bytes(p.json_bytes({'author_session':self.sessions[r],'texts':[{'id':x['id'],'status':status} for x in rs],'context_compacted':compacted}))
            for f in p.PREP_OUTPUTS[r][1:]: (directory/f).write_text('Тестовый артефакт; не работа агента.',encoding='utf-8')
        e=self.run/'editorial';e.mkdir(exist_ok=True);(e/'calibration.md').write_text('Отдельная калибровка редактора, учебный артефакт.',encoding='utf-8')
    def reveal(self,allow=False,session=None,profile='business'):
        p.reveal(argparse.Namespace(run=self.run,dramaturg_session=session or self.sessions['dramaturg'],topic=self.topic,facts=self.facts,profile=profile,requirements=None,narrator_facts=None,allow_degraded=allow))
    def design(self):
        d=self.run/'dramaturgy';(d/'route-work.md').write_text('Тестовые варианты маршрута; не передавать писателю.',encoding='utf-8');(d/'concept.md').write_bytes(self.concept.encode('utf-8'));(d/'evidence-notes.md').write_text('Служебная проверка F01; не передавать писателю.',encoding='utf-8')
    def compose(self,session=None,dramaturg=None):p.compose(argparse.Namespace(run=self.run,writer_session=session or self.sessions['writer'],dramaturg_session=dramaturg or self.sessions['dramaturg']))
    def complete(self):self.warm();self.prep();self.reveal();self.design();self.compose()
    def test_role_boundaries(self):
        self.warm()
        for role in p.PREP_OUTPUTS:
            d=self.run/(role+'-preparation'); joined='\n'.join(f.read_text(encoding='utf-8') for f in d.iterdir())
            self.assertNotIn(self.topic,joined);self.assertNotIn(self.raw['cards'][0]['text'],joined)
            self.assertNotIn('Александр Обысов',joined)
        d=(self.run/'dramaturg-preparation'/'02-toolkit.md').read_text();w=(self.run/'writer-preparation'/'02-toolkit.md').read_text()
        self.assertIn('# Драматург — v0.11',d);self.assertIn('# Писатель — v0.11',w)
        for packet in (d,w):
            self.assertNotIn('# Коллекция цельных повествований',packet);self.assertNotIn('# Коллекция языкового опыта',packet)
        self.assertNotIn('## Писатель: русский язык',d);self.assertNotIn('## Драматург: развитие мысли',w)
        self.assertFalse((self.run/'writing').exists())
    def test_real_reading_workshops_no_synthetic_payloads(self):
        self.warm()
        for role in p.PREP_OUTPUTS:
            directory=self.run/(role+'-preparation')
            packet=(directory/'03-workshop.md').read_text(encoding='utf-8')
            self.assertEqual(packet.strip(),p.resource('references/workshop-'+('narrative' if role=='dramaturg' else 'language')+'.md').strip())
            self.assertIn('локатор',packet)
            for asset in ('practice-scenery.md','practice-observation.md','practice-book.md','practice-exhibition.md','language-corpus.md','narrative-corpus.md'):
                raw=p.resource('assets/'+asset).strip()
                self.assertNotIn(raw,packet)
                self.assertNotIn(raw,(directory/'02-toolkit.md').read_text(encoding='utf-8'))
        self.assertEqual(p.VERSION,'0.11-experimental.1')
    def test_complete_flow(self):
        self.warm();self.prep();self.reveal();self.assertFalse((self.run/'writing').exists())
        with self.assertRaises(OSError):self.compose()
        self.design();self.compose();w=self.run/'writing'
        self.assertEqual((w/'03-article.md').read_text(),f'Напиши статью на тему «{self.topic}».\n')
        self.assertIn('Александр Обысов',(w/'01-context.md').read_text())
        self.assertEqual((w/'02-concept.md').read_bytes(),self.concept.encode('utf-8'));self.assertFalse((w/'02-score.md').exists())
        self.assertNotIn('Служебная проверка F01','\n'.join(x.read_text() for x in w.iterdir()))
        self.assertNotIn('Тестовые варианты маршрута','\n'.join(x.read_text() for x in w.iterdir()))
        self.assertEqual((w/'fact-cards.json').read_bytes(),(self.run/'dramaturgy'/'fact-cards.json').read_bytes())
        with self.assertRaises(ValueError):self.compose()
    def test_duplicate_ids(self):
        with self.assertRaises(ValueError):self.warm({'writer_session':self.sessions['dramaturg']})
    def test_wrong_sessions(self):
        self.warm();self.prep()
        with self.assertRaises(ValueError):self.reveal(session='wrong')
        self.reveal();self.design()
        with self.assertRaises(ValueError):self.compose(session=self.sessions['dramaturg'])
    def test_missing_workshop(self):
        self.warm();self.prep();(self.run/'dramaturg-preparation'/'trajectory-output.md').unlink()
        with self.assertRaises(OSError):self.reveal()
    def test_incomplete_and_unknown_reading(self):
        self.warm();self.prep();self.prep('writer',status='partial',compacted=None)
        with self.assertRaises(ValueError):self.reveal()
        self.reveal(allow=True);self.design();self.compose()
        reasons=p.read_json(self.run/'writing'/'manifest.json')['degraded_reasons'];self.assertEqual(len(reasons),2);self.assertTrue(all('writer:' in x for x in reasons))
    def test_tampering_preparation(self):
        self.warm();self.prep();self.reveal();self.design();(self.run/'writer-preparation'/'language-output.md').write_text('changed')
        with self.assertRaises(ValueError):self.compose()
    def test_tampering_facts(self):
        self.warm();self.prep();self.reveal();self.design();(self.run/'dramaturgy'/'fact-cards.json').write_text('{}')
        with self.assertRaises(ValueError):self.compose()
    def test_no_serialized_score_and_no_shape_requirements(self):
        f=self.base/'concept.md';f.write_text('{"movements": []}',encoding='utf-8')
        with self.assertRaises(ValueError):p.concept_bytes(f)
        f.write_text('Одна свободная мысль без заголовков.',encoding='utf-8');self.assertEqual(p.concept_bytes(f),f.read_bytes())
        f.write_text('   ',encoding='utf-8')
        with self.assertRaises(ValueError):p.concept_bytes(f)
        f=self.base/'score.json';f.write_text('text',encoding='utf-8')
        with self.assertRaises(ValueError):p.concept_bytes(f)
    def test_wrong_dramaturg_confirmation(self):
        self.warm();self.prep();self.reveal();self.design()
        with self.assertRaises(ValueError):self.compose(dramaturg='not-original')
    def test_missing_calibration(self):
        self.warm();self.prep();(self.run/'editorial'/'calibration.md').unlink()
        with self.assertRaises(OSError):self.reveal()
    def test_missing_evidence_notes(self):
        self.warm();self.prep();self.reveal();self.design();(self.run/'dramaturgy'/'evidence-notes.md').unlink()
        with self.assertRaises(OSError):self.compose()
    def test_updated_facts_before_compose(self):
        self.warm();self.prep();self.reveal();self.design()
        original=(self.run/'dramaturgy'/'fact-cards.json').read_bytes()
        self.raw['cards'][0]['text']='Уточнённая фактура';self.facts.write_bytes(p.json_bytes(self.raw))
        new=self.base/'new-concept.md';new.write_text('Уточнённый замысел',encoding='utf-8');notes=self.base/'new-evidence.md';notes.write_text('Уточнённое основание',encoding='utf-8')
        a=argparse.Namespace(run=self.run,writer_session=self.sessions['writer'],dramaturg_session=self.sessions['dramaturg'],facts=self.facts,concept=None,evidence_notes=None,narrator_facts=None)
        with self.assertRaises(ValueError):p.compose(a)
        a.concept=new;a.evidence_notes=notes;p.compose(a)
        self.assertEqual((self.run/'dramaturgy'/'fact-cards.json').read_bytes(),original)
        self.assertIn('Уточнённая фактура',(self.run/'writing'/'01-context.md').read_text())
        self.assertEqual((self.run/'writing'/'02-concept.md').read_bytes(),new.read_bytes())
        self.assertNotIn('Уточнённое основание','\n'.join(f.read_text() for f in (self.run/'writing').iterdir()))
    def test_revision_versioning(self):
        self.complete();old=(self.run/'writing'/'02-concept.md').read_bytes();new=self.base/'new.md';new.write_text('Новый замысел',encoding='utf-8');notes=self.base/'notes.md';notes.write_text('Новое основание',encoding='utf-8')
        a=argparse.Namespace(run=self.run,writer_session=self.sessions['writer'],dramaturg_session=self.sessions['dramaturg'],revision='r01',facts=self.facts,concept=new,evidence_notes=notes,narrator_facts=None);p.revise(a)
        self.assertEqual((self.run/'writing'/'02-concept.md').read_bytes(),old)
        self.assertEqual((self.run/'revisions'/'r01'/'02-concept.md').read_bytes(),new.read_bytes())
        with self.assertRaises(ValueError):p.revise(a)
        a.revision='r03'
        with self.assertRaises(ValueError):p.revise(a)
    def test_revision_detects_changed_original_concept(self):
        self.complete();(self.run/'dramaturgy'/'concept.md').write_text('changed')
        a=argparse.Namespace(run=self.run,writer_session=self.sessions['writer'],dramaturg_session=self.sessions['dramaturg'],revision='r01',facts=self.facts,concept=self.run/'dramaturgy'/'concept.md',evidence_notes=self.run/'dramaturgy'/'evidence-notes.md',narrator_facts=None)
        with self.assertRaises(ValueError):p.revise(a)
    def test_editor_preparation_excludes_topic_and_other_roles(self):
        self.warm();packet=(self.run/'editor-preparation'/'01-calibration.md').read_text()
        self.assertNotIn(self.topic,packet);self.assertNotIn(self.raw['cards'][0]['text'],packet);self.assertNotIn('Александр Обысов',packet)
    def test_required_context_and_author_profile(self):
        self.warm();self.prep();self.reveal(profile='engineering');self.design();self.compose()
        self.assertIn('Артём Потёмин',(self.run/'writing'/'01-context.md').read_text());self.assertIn('Не считать доказанным прогноз.',(self.run/'writing'/'01-context.md').read_text())
if __name__=='__main__':unittest.main()
