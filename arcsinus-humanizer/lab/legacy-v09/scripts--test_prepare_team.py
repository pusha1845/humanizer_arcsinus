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
        self.score={'topic':self.topic,'dramaturg_session':self.sessions['dramaturg'],'intent':'Смысловой замысел','narrator':'Проверенная перспектива','entry':'Начать с детали','exit':'Уточнить результат','movements':[{'id':'M01','meaning':'Рассмотреть факт','reader_change':'Новое понимание','connection':'Вход','handling':'Замедление','basis':['F01'],'links':[]},{'id':'M02','meaning':'Развить мысль','reader_change':'Уточнение','connection':'Вернуться к основанию','handling':'Сменить масштаб','basis':[],'links':['M01']}]}
    def warm(self,override=None):
        values={r+'_session':s for r,s in self.sessions.items()};values.update(override or {})
        p.warmup(argparse.Namespace(run=self.run,dramaturg_reading_set=None,writer_reading_set=None,**values))
    def prep(self,role=None,status='complete',compacted=False):
        for r in p.PREP_OUTPUTS:
            if role and r!=role:continue
            directory=self.run/(r+'-preparation');rs=p.read_json(directory/'reading-set.json')
            (directory/'reading-log.json').write_bytes(p.json_bytes({'author_session':self.sessions[r],'texts':[{'id':x['id'],'status':status} for x in rs],'context_compacted':compacted}))
            for f in p.PREP_OUTPUTS[r][1:]: (directory/f).write_text('Тестовый артефакт; не работа агента.',encoding='utf-8')
    def reveal(self,allow=False,session=None,profile='business'):
        p.reveal(argparse.Namespace(run=self.run,dramaturg_session=session or self.sessions['dramaturg'],topic=self.topic,facts=self.facts,profile=profile,requirements=None,narrator_facts=None,allow_degraded=allow))
    def design(self):
        d=self.run/'dramaturgy';(d/'route-work.md').write_text('Тестовые варианты маршрута; не передавать писателю.',encoding='utf-8');(d/'score.json').write_bytes(p.json_bytes(self.score))
    def compose(self,session=None):p.compose(argparse.Namespace(run=self.run,writer_session=session or self.sessions['writer']))
    def complete(self):self.warm();self.prep();self.reveal();self.design();self.compose()
    def test_role_boundaries(self):
        self.warm()
        for role in p.PREP_OUTPUTS:
            d=self.run/(role+'-preparation'); joined='\n'.join(f.read_text(encoding='utf-8') for f in d.iterdir())
            self.assertNotIn(self.topic,joined);self.assertNotIn(self.raw['cards'][0]['text'],joined)
            self.assertNotIn('Александр Обысов',joined)
        d=(self.run/'dramaturg-preparation'/'02-toolkit.md').read_text();w=(self.run/'writer-preparation'/'02-toolkit.md').read_text()
        self.assertIn('# Коллекция цельных повествований',d);self.assertNotIn('# Коллекция языкового опыта',d)
        self.assertIn('# Коллекция языкового опыта',w);self.assertNotIn('# Коллекция цельных повествований',w)
        self.assertNotIn('## Писатель: русский язык',d);self.assertNotIn('## Драматург: развитие мысли',w)
        self.assertFalse((self.run/'writing').exists())
    def test_complete_flow(self):
        self.warm();self.prep();self.reveal();self.assertFalse((self.run/'writing').exists())
        with self.assertRaises(OSError):self.compose()
        self.design();self.compose();w=self.run/'writing'
        self.assertEqual((w/'03-article.md').read_text(),f'Напиши статью на тему «{self.topic}».\n')
        self.assertIn('Александр Обысов',(w/'01-context.md').read_text())
        self.assertIn('Уточнение',(w/'02-score.md').read_text())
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
    def test_score_fields_and_references(self):
        p.validate_score(self.score,self.topic,self.sessions['dramaturg'],self.raw)
        m=self.score['movements'][0];m['links']=['M02']
        with self.assertRaises(ValueError):p.validate_score(self.score,self.topic,self.sessions['dramaturg'],self.raw)
        m['links']=[];m['basis']=['BAD']
        with self.assertRaises(ValueError):p.validate_score(self.score,self.topic,self.sessions['dramaturg'],self.raw)
        m['basis']=['F01'];m['heading']='Готовый заголовок'
        with self.assertRaises(ValueError):p.validate_score(self.score,self.topic,self.sessions['dramaturg'],self.raw)
    def test_score_wrong_session_or_topic(self):
        with self.assertRaises(ValueError):p.validate_score(self.score,'other',self.sessions['dramaturg'],self.raw)
        with self.assertRaises(ValueError):p.validate_score(self.score,self.topic,self.sessions['writer'],self.raw)
    def test_updated_facts_before_compose(self):
        self.warm();self.prep();self.reveal();self.design()
        original=(self.run/'dramaturgy'/'fact-cards.json').read_bytes()
        self.raw['cards'][0]['text']='Уточнённая фактура';self.facts.write_bytes(p.json_bytes(self.raw))
        self.score['exit']='Уточнённый замысел';new=self.base/'new-score.json';new.write_bytes(p.json_bytes(self.score))
        a=argparse.Namespace(run=self.run,writer_session=self.sessions['writer'],facts=self.facts,score=None,narrator_facts=None)
        with self.assertRaises(ValueError):p.compose(a)
        a.score=new;p.compose(a)
        self.assertEqual((self.run/'dramaturgy'/'fact-cards.json').read_bytes(),original)
        self.assertIn('Уточнённая фактура',(self.run/'writing'/'01-context.md').read_text())
        self.assertIn('Уточнённый замысел',(self.run/'writing'/'02-score.md').read_text())
    def test_revision_versioning(self):
        self.complete();old=(self.run/'writing'/'score.json').read_bytes();self.score['exit']='Новый замысел';new=self.base/'new.json';new.write_bytes(p.json_bytes(self.score))
        a=argparse.Namespace(run=self.run,writer_session=self.sessions['writer'],revision='r01',facts=self.facts,score=new,narrator_facts=None);p.revise(a)
        self.assertEqual((self.run/'writing'/'score.json').read_bytes(),old)
        self.assertIn('Новый замысел',(self.run/'revisions'/'r01'/'02-score.md').read_text())
        with self.assertRaises(ValueError):p.revise(a)
        a.revision='r03'
        with self.assertRaises(ValueError):p.revise(a)
    def test_required_context_and_author_profile(self):
        self.warm();self.prep();self.reveal(profile='engineering');self.design();self.compose()
        self.assertIn('Артём Потёмин',(self.run/'writing'/'01-context.md').read_text());self.assertIn('Не считать доказанным прогноз.',(self.run/'writing'/'01-context.md').read_text())
if __name__=='__main__':unittest.main()
