#!/usr/bin/env python3
"""
AQA Economics (7136 / 7135) bank export -> boards/aqa/data/*.json and public/img/<bundle>/*.webp.

    python3 scripts/export_aqa.py --bank "<Economics/AQA/Question Bank folder>" [--images]

The bank is the AQA Economics question bank app (data/index.js + data/img/*.js). Differences from the Edexcel export (export.py):
- groups (Context 1/2, Essay 1-3, Paper 3 investigation) have several stem crops (extracts plus insert pages): `stemCrops`;
  `stemName` is the group's name and `stemGroup` its id (used by the mock builder to keep groups whole);
- the generic 15- and 25-mark levels grid is a separate crop: `gridCrop`;
- format: Essay = the Section B essays (feature ESSAY), Extended response = other levels-marked parts (9/10-mark,
  the 25-mark data-response questions and the investigation);
- the bank stores identical crops once, so a crop's folder comes from its own file name, not from the paper.
"""
import argparse, base64, io, json, pathlib, re
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOARD = ROOT / 'boards' / 'aqa'
LEVEL = {'AS and A level': 'AS & A level', 'partly A level only': 'Partly A level only', 'A level only': 'A level only'}

def label(l):
    return str(int(l)) if str(l).isdigit() else str(l)

def bundle_of(name):
    return '_'.join(pathlib.Path(name).stem.split('_')[:2])

def crop(name):
    return f"/img/{bundle_of(name)}/{pathlib.Path(name).stem}.webp" if name else None

def derive_format(q):
    sk = set(q.get('sk') or []); cmd = set(q.get('cmd') or [])
    if 'F MCQ' in sk: return 'Multiple choice'
    if 'F ESSAY' in sk: return 'Essay'
    if 'F LEVELS' in sk or (q.get('m') or 0) >= 9: return 'Extended response'
    if 'F CALC' in sk or 'Calculate' in cmd: return 'Calculation'
    if 'F DRAW' in sk or 'Draw' in cmd: return 'Diagram'
    if 'Define' in cmd: return 'Definition'
    return 'Short answer'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bank', required=True); ap.add_argument('--images', action='store_true'); ap.add_argument('--quality', type=int, default=72)
    a = ap.parse_args()
    bank = pathlib.Path(a.bank); out = BOARD / 'data'; out.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((BOARD / 'site.config.json').read_text(encoding='utf-8'))
    topics_def = json.loads((BOARD / 'topics.json').read_text(encoding='utf-8'))
    js = (bank / 'data' / 'index.js').read_text(encoding='utf-8'); assert js.startswith('window.QB=')
    QB = json.loads(js[len('window.QB='):].rstrip(';\n'))
    papers = {p['id']: p for p in QB['papers']}
    stems = QB.get('stems') or {}
    skills = QB.get('skills') or {}
    stmt_to_slugs = defaultdict(list)
    for t in topics_def:
        for sid in t['statements']: stmt_to_slugs[sid].append(t['slug'])
    sec_of = {st['id']: s['code'] for s in QB['spec'] for st in s['st']}
    paper_names = cfg.get('paperNames', {})
    pname = lambda p: paper_names.get(f"{p['spec']}-{p['paper']}") or f"Paper {p['paper']}"

    questions, per_paper, weighting = [], defaultdict(list), defaultdict(lambda: defaultdict(int))
    tc = defaultdict(lambda: {'parts': 0, 'marks': 0, 'papers': set(), 'levels': set(), 'essays': 0, 'mcq': 0})
    for q in QB['q']:
        p = papers[q['p']]
        A = [s for sid, r in q.get('st', []) if r == 'A' for s in stmt_to_slugs.get(sid, [])]
        C = [s for sid, r in q.get('st', []) if r == 'C' for s in stmt_to_slugs.get(sid, [])]
        slugs = list(dict.fromkeys(A or C))
        level = 'AS' if p['qual'] == 'AS' else 'A level'
        fmt = derive_format(q)
        stem = stems.get(q.get('sid') or '') or {}
        sk = q.get('sk') or []
        alts = []
        if stem.get('ch'):
            alts = [stems[f"{p['id']}-{x}"]['n'] for x in stem['ch'].split(',') if f"{p['id']}-{x}" in stems]
        imgs = [x for x in (stem.get('img') or '').split(',') if x]
        rec = {'id': q['id'], 'paperId': p['id'], 'bundle': p['prefix'], 'series': p['series'], 'year': p['year'], 'spec': p['spec'],
               'paper': pname(p), 'paperName': p.get('name'), 'question': label(q['l']), 'marks': q['m'], 'level': level,
               'difficulty': None if q.get('d') in (None, 'Not rated') else q['d'], 'facility': q.get('fa'),
               'topics': slugs, 'statements': [s for s, r in q.get('st', []) if r == 'A'], 'context': [s for s, r in q.get('st', []) if r == 'C'],
               'ao': None, 'aoText': None, 'format': fmt, 'commands': q.get('cmd', []),
               'features': [s[2:].lower() for s in sk if s.startswith('F ')],
               'skills': [{'code': s, 'text': skills.get(s, '')} for s in sk if s.startswith('QS')],
               'choice': None, 'sourceLines': '', 'mistakes': q.get('mc', []), 'text': q.get('qt', ''), 'msText': q.get('mt', ''), 'erText': q.get('et') or '',
               'stemId': q.get('sid'), 'stemGroup': q.get('sid'), 'stemName': stem.get('n'), 'stemAlternatives': alts, 'stemText': stem.get('t', '')[:400],
               'stemCrop': crop(imgs[0]) if imgs else None, 'stemCrops': [crop(x) for x in imgs],
               'crop': crop(q.get('qi')), 'msCrop': crop(q.get('mi')), 'gridCrop': crop(q.get('gi')), 'erCrop': None,
               'msBands': [], 'lds': False, 'notCurrentSpec': False, 'specNote': '', 'thirdParty': bool(p.get('tp')),
               'mcqAnswers': [q['ans']] if fmt == 'Multiple choice' and q.get('ans') else None}
        questions.append(rec); per_paper[p['id']].append(rec['id'])
        for s in slugs:
            t = tc[s]; t['parts'] += 1; t['marks'] += q['m']; t['papers'].add(rec['paper']); t['levels'].add(level)
            if fmt == 'Essay' or q['m'] >= 25: t['essays'] += 1
            if fmt == 'Multiple choice': t['mcq'] += 1
        for sid, r in q.get('st', []):
            if r == 'A': weighting[p['id']][sec_of.get(sid, '?')] += q['m']
    (out / 'questions.json').write_text(json.dumps(questions, ensure_ascii=False), encoding='utf-8')

    recs = []
    for pid, p in papers.items():
        recs.append({'id': pid, 'bundle': p['prefix'], 'series': p['series'], 'year': p['year'], 'qual': p['qual'], 'spec': p['spec'],
                     'paperNo': p['paper'], 'paper': pname(p), 'name': p.get('name'), 'total': p.get('total'), 'source': 'third-party copy' if p.get('tp') else 'AQA',
                     'kind': 'specimen' if p['series'] == 'Specimen' else 'exam', 'files': {}, 'thirdParty': bool(p.get('tp')),
                     'slug': f"{p['series'].lower().replace(' ', '-')}-{p['spec']}-{p['paper']}", 'questions': per_paper.get(pid, [])})
    recs.sort(key=lambda r: (-r['year'], r['series'], r['spec'], r['paperNo']))
    (out / 'papers.json').write_text(json.dumps(recs, ensure_ascii=False, indent=0), encoding='utf-8')

    stmt = {st['id']: st for s in QB['spec'] for st in s['st']}
    trec = []
    for t in topics_def:
        c = tc[t['slug']]; ids = t['statements']
        trec.append({'slug': t['slug'], 'name': t['name'], 'group': t['group'], 'strand': t['group'], 'paper': t['group'],
                     'code': ', '.join(sorted({sec_of[i] for i in ids})), 'option': None, 'statements': ids,
                     'statementText': {i: stmt[i]['t'] for i in ids}, 'statementShort': {i: stmt[i]['sh'] for i in ids},
                     'asStatements': [i for i in ids if stmt[i]['lv'] != 'A level only'], 'levels': {i: LEVEL.get(stmt[i]['lv'], stmt[i]['lv']) for i in ids},
                     'parts': c['parts'], 'marks': c['marks'], 'essays': c['essays'], 'mcq': c['mcq'], 'papers': sorted(c['papers']),
                     'asOrA': 'A level only' if all(stmt[i]['lv'] == 'A level only' for i in ids) else ('AS and A level' if all(stmt[i]['lv'] == 'AS and A level' for i in ids) else 'AS and A level (some points A level only)')})
    (out / 'topics.json').write_text(json.dumps(trec, ensure_ascii=False, indent=0), encoding='utf-8')

    spec = [{'code': s['code'], 'title': s['title'], 'paper': None, 'option': None, 'area': s['area'], 'theme': s['theme'], 'aLevelOnly': bool(s['al']),
             'topic': next((t['slug'] for t in topics_def if any(st['id'] in t['statements'] for st in s['st'])), None),
             'statements': [{'id': st['id'], 'short': st['sh'], 'text': st['t'], 'guidance': ' '.join(p['t'] for p in st['pts'] if p['k'] == 'i'),
                             'level': LEVEL.get(st['lv'], st['lv']), 'points': [p for p in st['pts'] if p['k'] != 'i'], 'page': st['pg'], 'aLevelPart': '',
                             'as': st['lv'] != 'A level only', 'topics': stmt_to_slugs.get(st['id'], [])} for st in s['st']]} for s in QB['spec']]
    (out / 'spec.json').write_text(json.dumps(spec, ensure_ascii=False, indent=0), encoding='utf-8')
    (out / 'weighting.json').write_text(json.dumps({'areas': {s['code']: s['title'] for s in QB['spec']}, 'byPaper': {k: dict(v) for k, v in weighting.items()}}, ensure_ascii=False), encoding='utf-8')
    mcq = [x for x in questions if x['format'] == 'Multiple choice']
    print(f"questions {len(questions)} ({sum(1 for x in questions if not x['topics'])} without a topic), papers {len(recs)}, topics {len(trec)}, MCQ answers {sum(1 for x in mcq if x['mcqAnswers'])}/{len(mcq)}")

    if a.images:
        from PIL import Image
        need = {u for x in questions for u in [x['crop'], x['msCrop'], x['gridCrop'], *x['stemCrops']] if u}
        n = 0
        for f in sorted((bank / 'data' / 'img').glob('*.js')):
            m = re.match(r'QBIMG_LOADED\("([^"]+)",(\{.*\})\);?\s*$', f.read_text(encoding='utf-8'), re.S)
            for name, data in json.loads(m.group(2)).items():
                url = crop(name)
                if url not in need: continue
                target = ROOT / 'public' / url.lstrip('/'); target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1]))).convert('RGB').save(target, 'WEBP', quality=a.quality, method=6)
                n += 1; need.discard(url)
        print(f'images {n}; missing {len(need)}', sorted(need)[:10])

if __name__ == '__main__':
    main()
