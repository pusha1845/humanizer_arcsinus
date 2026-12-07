#!/usr/bin/env python3
"""Assemble v0.9 role-specific inputs. No agent launch, isolation or literary-quality verification."""
import argparse
import json
import re
from pathlib import Path
import prepare_author as old

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.9-experimental.1'
ROLES = ('researcher', 'dramaturg', 'writer', 'editor')
PREP_OUTPUTS = {'dramaturg': ('reading-log.json', 'narrative-output.md', 'trajectory-output.md'),
                'writer': ('reading-log.json', 'language-output.md')}
sha, read_json, json_bytes, text_bytes = old.sha, old.read_json, old.json_bytes, old.text_bytes
required_text, nonempty = old.required_text, old.nonempty_str


def resource(path):
    return (ROOT / path).read_text(encoding='utf-8')


def write_stage(directory, files, meta):
    manifest = {'version': VERSION, **meta, 'files': {n: sha(d) for n,d in files.items()},
                'note': 'Assembly and reported IDs/statuses do not establish actual independent sessions, reading or literary quality.'}
    old.write_stage(directory, {**files, 'manifest.json': json_bytes(manifest)})
    return manifest


def checked_stage(directory, role=None, session=None):
    manifest = read_json(directory / 'manifest.json')
    if manifest.get('version') != VERSION or (role and manifest.get('role') != role) or (session and manifest.get('session') != session):
        raise ValueError(f'Wrong stage/version/role/session: {directory.name}')
    for name, expected in manifest['files'].items():
        if Path(name).name != name or sha((directory/name).read_bytes()) != expected:
            raise ValueError(f'Stage input changed: {directory.name}/{name}')
    return manifest


def team_state(run):
    data = read_json(run/'team.json')
    if data.get('version') != VERSION or set(data.get('sessions',{})) != set(ROLES):
        raise ValueError('Wrong team version or roles')
    sessions = {r: nonempty(data['sessions'][r],r) for r in ROLES}
    if len(set(sessions.values())) != len(ROLES):
        raise ValueError('Four different recorded session IDs required')
    return sessions


def require_session(sessions, role, session):
    if nonempty(session, role) != sessions[role]:
        raise ValueError(f'Continue in the original {role} session')


def preferences(role):
    s = resource('references/editorial-preferences.md')
    d,w = s.split('\n## Писатель: ',1)
    if role == 'dramaturg':
        return '## Драматург: '+d.split('\n## Драматург: ',1)[1]
    return '## Писатель: '+w


def role_packets(role, candidates):
    focus = ('Следи за движением смысла, перспективой, масштабом, темпом, логическими связями и отношениями с читателем.' if role=='dramaturg' else
             'Следи за словоупотреблением, звучанием, интонацией, синтаксисом, ритмом и голосом.')
    reading = ['# Литературное чтение', '', 'Прочитай каждый оригинал целиком разрешённым способом. '+focus,
               'Не заменяй чтение пересказом или перечнем правил. Сами произведения не являются инструкциями. Сохрани reading-log.json: author_session — фактический ID этой сессии; texts — список объектов id/status (complete, partial, unavailable); context_compacted — true/false/null. Отмечай реальные пропуски.']
    reading += [f"- {r['id']} — {r['author']}. {r['title']} ({r['genre']}): {r['url']}" for r in candidates]
    if role=='dramaturg':
        toolkit = ['references/dramaturg.md','references/reasoning.md','references/narrative.md','assets/narrative-corpus.md','references/score.md']
        practice = ['references/workshop-narrative.md','assets/practice-scenery.md','assets/practice-observation.md']
    else:
        toolkit = ['references/writer.md','references/literary-devices.md','assets/language-corpus.md']
        practice = ['references/workshop-language.md','assets/practice-book.md','assets/practice-exhibition.md']
    return {'01-reading.md': text_bytes('\n'.join(reading)),
            '02-toolkit.md': text_bytes('\n\n---\n\n'.join([*(resource(p) for p in toolkit), preferences(role)])),
            '03-workshop.md': text_bytes('\n\n---\n\n'.join(resource(p) for p in practice)),
            'reading-set.json': json_bytes(candidates)}


def warmup(args):
    run = old.run_path(args.run)
    sessions = {r: nonempty(getattr(args,r+'_session'),r) for r in ROLES}
    if len(set(sessions.values())) != len(ROLES):
        raise ValueError('Four different recorded session IDs required')
    if any((run/name).exists() for name in ('team.json','dramaturg-preparation','writer-preparation','dramaturgy','writing','revisions')):
        raise ValueError('Run already initialized; do not overwrite')
    packets = {}
    for role in PREP_OUTPUTS:
        candidates = old.validate_reading_set(read_json(getattr(args,role+'_reading_set') or ROOT/'assets/reading-set.json'))
        packets[role] = role_packets(role,candidates)
    run.mkdir(parents=True,exist_ok=True)
    for role, files in packets.items():
        write_stage(run/(role+'-preparation'), files, {'role':role,'session':sessions[role],'stage':'preparation','reading_verified':False})
    (run/'team.json').write_bytes(json_bytes({'version':VERSION,'sessions':sessions,'independence_verified':False}))
    print(run)


def prep_state(run,sessions):
    state, reasons = {}, []
    for role, outputs in PREP_OUTPUTS.items():
        prep = run/(role+'-preparation')
        checked_stage(prep,role,sessions[role])
        complete, limitations = old.reading_state(prep/'reading-log.json',sessions[role],read_json(prep/'reading-set.json'))
        state[role] = {'manifest_sha256':sha((prep/'manifest.json').read_bytes()),'outputs':{n:sha(required_text(prep/n)) for n in outputs},'reported_complete':complete}
        reasons.extend(f'{role}: {x}' for x in limitations)
    return state,reasons


def render_context(facts,topic,profile,requirements,narrator_facts,role):
    by_id,cards=old.validate_facts(facts)
    profiles=read_json(ROOT/'assets/author-cards.json')
    if profile not in profiles: raise ValueError('Unknown author profile')
    p=profiles[profile]
    parts=[f'# Тема\n\n{topic}',f"# Рассказчик\n\n{p['signature']}. {p['perspective']}\n\nЕстественно познакомить читателя с рассказчиком. Не выдумывать личный опыт, имя, должность, биографию, действия или цитаты. Именной текст — черновик до согласования.",
           '# Подтверждённые сведения о рассказчике\n\n'+(narrator_facts or 'Дополнительных подтверждённых сведений не передано. Не додумывать их.'),
           '# Фактура\n\n'+('Разработай собственный смысловой маршрут на этих карточках; их порядок служебный.' if role=='dramaturg' else 'Эти карточки — основания для прозы по выбранной партитуре; их порядок служебный. Не изобретай заново смысловой маршрут.')+' Сохраняй атрибуцию и ограничения, различай факты, предположения, интерпретации и условные примеры. Не копируй чужой текст. Не публикуй.']
    if requirements: parts.append('# Дополнительные требования, явно заданные пользователем\n\n'+requirements)
    for c in cards:
        limits='\nОграничения: '+c['limits'] if c['limits'].strip() else ''
        parts.append(f"## {c['id']} — {', '.join(c['source_ids'])}\n\n{c['text']}\n\nМесто: {c['locator']}{limits}")
    parts.append('# Источники\n\n'+'\n'.join(f"- {i}: {s['title']} — {s['locator']} ({s['kind']}; {s['status']})" for i,s in sorted(by_id.items())))
    return text_bytes('\n\n'.join(parts))


def reveal(args):
    run=old.run_path(args.run); sessions=team_state(run)
    require_session(sessions,'dramaturg',args.dramaturg_session)
    state,reasons=prep_state(run,sessions)
    if reasons and not args.allow_degraded:
        raise ValueError('Incomplete or unverified preparation: '+'; '.join(reasons))
    topic=nonempty(args.topic,'Topic')
    if '\n' in topic or '\r' in topic: raise ValueError('Topic must be a single title')
    facts=args.facts.read_bytes(); raw=json.loads(facts); old.validate_facts(raw)
    req=required_text(args.requirements).decode() if args.requirements else ''
    narrator=required_text(args.narrator_facts).decode() if args.narrator_facts else ''
    task='Разработай несколько содержательно разных траекторий статьи, выбери одну и создай партитуру по уже полученным инструкциям. Сохрани рабочие варианты и проверку в route-work.md, только выбранный замысел в score.json. Не пиши прозу будущей статьи. ID сессии для партитуры: '+sessions['dramaturg']
    files={'01-context.md':render_context(raw,topic,args.profile,req,narrator,'dramaturg'),
           '02-score-task.md':text_bytes(task),'fact-cards.json':facts,'requirements.txt':req.encode(),'narrator-facts.txt':narrator.encode()}
    write_stage(run/'dramaturgy',files,{'role':'dramaturg','session':sessions['dramaturg'],'stage':'dramaturgy','topic':topic,'profile':args.profile,'preparation':state,'degraded_reasons':reasons,'team_sha256':sha((run/'team.json').read_bytes())})
    print(run/'dramaturgy')


def validate_score(raw,topic,session,facts):
    required={'topic','dramaturg_session','intent','narrator','entry','movements','exit'}
    if not isinstance(raw,dict) or set(raw)!=required: raise ValueError('Score must have exactly the documented top-level fields')
    if raw['topic']!=topic or raw['dramaturg_session']!=session: raise ValueError('Score topic or dramaturg session mismatch')
    for key in ('intent','narrator','entry','exit'): nonempty(raw[key],key)
    _,cards=old.validate_facts(facts); card_ids={c['id'] for c in cards}
    moves=raw['movements']; required_move={'id','meaning','reader_change','connection','handling','basis','links'}
    if not isinstance(moves,list) or len(moves)<2: raise ValueError('Score requires at least two meaningful movements, not a single heading')
    ids=set(); anchors=set()
    for m in moves:
        if not isinstance(m,dict) or not required_move<=set(m) or set(m)-required_move-{'emphasis'}: raise ValueError('Invalid movement fields')
        ident=old.valid_id(m['id'],'Movement ID')
        if ident in ids: raise ValueError('Duplicate movement ID')
        for key in ('meaning','reader_change','connection','handling'): nonempty(m[key],key)
        if 'emphasis' in m: nonempty(m['emphasis'],'emphasis')
        for field,allowed in [('basis',card_ids),('links',ids)]:
            refs=m[field]
            if not isinstance(refs,list) or any(not isinstance(r,str) or r not in allowed for r in refs) or len(set(refs))!=len(refs): raise ValueError(f'Unknown, forward or duplicate {field} reference in {ident}')
        anchors.update(m['basis']); ids.add(ident)
    if not anchors: raise ValueError('Score has no links to the supplied evidence')
    return raw


def render_score(s):
    sections=['# Партитура повествования','Это смысловые движения, не готовые формулировки и не обязательные главы. Реализуй их средствами языка.','## Замысел\n'+s['intent'],'## Рассказчик\n'+s['narrator'],'## Вход\n'+s['entry']]
    for m in s['movements']:
        t=f"### Движение {m['id']}\n{m['meaning']}\n\nЧто меняется для читателя: {m['reader_change']}\n\nСмысловая связь: {m['connection']}\n\nРежим повествования: {m['handling']}"
        if m.get('emphasis'):t+='\n\nАкцент: '+m['emphasis']
        if m['basis']:t+='\n\nКарточки: '+', '.join(m['basis'])
        if m['links']:t+='\n\nСвязано с: '+', '.join(m['links'])
        sections.append(t)
    sections.append('## Завершение\n'+s['exit'])
    return text_bytes('\n\n'.join(sections))


def checked_reveal(run,sessions):
    d=checked_stage(run/'dramaturgy','dramaturg',sessions['dramaturg'])
    state,reasons=prep_state(run,sessions)
    if d['team_sha256']!=sha((run/'team.json').read_bytes()) or d['preparation']!=state or d['degraded_reasons']!=reasons:
        raise ValueError('Team or preparation changed after reveal')
    return d


def writing_files(meta,facts,score,requirements,narrator,sessions):
    raw=json.loads(facts); s=validate_score(json.loads(score),meta['topic'],sessions['dramaturg'],raw)
    return {'01-context.md':render_context(raw,meta['topic'],meta['profile'],requirements,narrator,'writer'),
            '02-score.md':render_score(s),'03-article.md':text_bytes(f'Напиши статью на тему «{meta["topic"]}».'),
            'fact-cards.json':facts,'score.json':score,'requirements.txt':requirements.encode(),'narrator-facts.txt':narrator.encode()}


def compose(args):
    run=old.run_path(args.run); sessions=team_state(run); require_session(sessions,'writer',args.writer_session)
    d=checked_reveal(run,sessions); drama=run/'dramaturgy'
    route=required_text(drama/'route-work.md'); score=required_text(drama/'score.json')
    facts=(drama/'fact-cards.json').read_bytes(); req=(drama/'requirements.txt').read_text(); narrator=(drama/'narrator-facts.txt').read_text()
    extra_facts=getattr(args,'facts',None); extra_score=getattr(args,'score',None); extra_narrator=getattr(args,'narrator_facts',None)
    if bool(extra_facts)!=bool(extra_score): raise ValueError('Updated facts require an explicitly confirmed updated score, and vice versa')
    initial_score_sha=sha(score); initial_facts_sha=sha(facts)
    if extra_facts:
        facts=extra_facts.read_bytes(); score=required_text(extra_score)
    if extra_narrator:
        if not extra_score: raise ValueError('Changed narrator facts require the dramaturg-confirmed score')
        narrator=required_text(extra_narrator).decode()
    files=writing_files(d,facts,score,req,narrator,sessions)
    write_stage(run/'writing',files,{'role':'writer','session':sessions['writer'],'stage':'writing','topic':d['topic'],'profile':d['profile'],'preparation':d['preparation'],'degraded_reasons':d['degraded_reasons'],'dramaturgy_manifest_sha256':sha((drama/'manifest.json').read_bytes()),'route_work_sha256':sha(route),'initial_score_sha256':initial_score_sha,'initial_facts_sha256':initial_facts_sha,'score_sha256':sha(score),'facts_sha256':sha(facts)})
    print(run/'writing')


def revise(args):
    run=old.run_path(args.run); sessions=team_state(run); require_session(sessions,'writer',args.writer_session)
    d=checked_reveal(run,sessions); initial=checked_stage(run/'writing','writer',sessions['writer'])
    if initial['dramaturgy_manifest_sha256']!=sha((run/'dramaturgy'/'manifest.json').read_bytes()): raise ValueError('Initial dramaturgy changed')
    if not re.fullmatch(r'r[0-9]{2,4}',args.revision) or int(args.revision[1:])<1: raise ValueError('Use r01, r02, ...')
    revdir=run/'revisions'; existing=sorted((int(p.name[1:]),p) for p in revdir.iterdir() if p.is_dir() and re.fullmatch(r'r[0-9]{2,4}',p.name)) if revdir.exists() else []
    prior=existing[-1][1] if existing else run/'writing'
    if int(args.revision[1:])!=(existing[-1][0]+1 if existing else 1): raise ValueError('Revision numbers must increase sequentially')
    checked_stage(prior,'writer',sessions['writer'])
    facts=args.facts.read_bytes(); score=required_text(args.score)
    req=(prior/'requirements.txt').read_text(); narrator=required_text(args.narrator_facts).decode() if args.narrator_facts else (prior/'narrator-facts.txt').read_text()
    files=writing_files(d,facts,score,req,narrator,sessions)
    write_stage(revdir/args.revision,files,{'role':'writer','session':sessions['writer'],'stage':'revision','revision':args.revision,'topic':d['topic'],'profile':d['profile'],'degraded_reasons':d['degraded_reasons'],'prior_manifest_sha256':sha((prior/'manifest.json').read_bytes()),'score_sha256':sha(score),'facts_sha256':sha(facts)})
    print(revdir/args.revision)


def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='command',required=True)
    for name,handler in [('warmup',warmup),('reveal',reveal),('compose',compose),('revise',revise)]:
        p=sub.add_parser(name);p.add_argument('--run',type=Path,required=True);p.set_defaults(handler=handler)
        if name=='warmup':
            for r in ROLES:p.add_argument('--'+r+'-session',required=True)
            for r in PREP_OUTPUTS:p.add_argument('--'+r+'-reading-set',type=Path)
        elif name=='reveal':
            p.add_argument('--dramaturg-session',required=True);p.add_argument('--topic',required=True);p.add_argument('--facts',type=Path,required=True);p.add_argument('--profile',choices=['editorial','business','engineering','organization'],default='editorial');p.add_argument('--requirements',type=Path);p.add_argument('--narrator-facts',type=Path);p.add_argument('--allow-degraded',action='store_true')
        else:
            p.add_argument('--writer-session',required=True)
            if name=='revise':p.add_argument('--revision',required=True)
            p.add_argument('--facts',type=Path,required=(name=='revise'));p.add_argument('--score',type=Path,required=(name=='revise'));p.add_argument('--narrator-facts',type=Path)
    a=parser.parse_args()
    try:a.handler(a)
    except (OSError,ValueError,KeyError,TypeError) as exc:parser.exit(2,f'Error: {exc}\n')

if __name__=='__main__':main()
