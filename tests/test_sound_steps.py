"""Verify the source identities and the complete substitution graph used by the phonics games."""
import hashlib
import json
from pathlib import Path
import subprocess

from tools.language_sources import build_sound_steps as source

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / 'web/language/sound-steps'


def test_all_words_and_photos_trace_to_the_pinned_sources():
    bank = json.loads(source.BANK.read_bytes())
    assert bank == source.build()
    assert hashlib.sha256(source.BANK.read_bytes()).hexdigest() in (READER/'lab.js').read_text()
    assert len(bank['words']) == 25 and len({r['word'] for r in bank['words']}) == 25
    assert {r['word'] for r in bank['words'] if r.get('photo')} == {'cat','cup','fish','ship'}
    assert (READER/'cmudict-license.txt').read_bytes() == (source.SOURCES/'CMUdict-LICENSE.txt').read_bytes()
    for kind in ('audio','photo'):
        originals = {r['revision']:r for r in json.loads((source.SOURCES/(kind+'-file-records.json')).read_bytes())}
        rows = [r for r in bank['words'] if kind in r]
        assert len(originals) == len(rows)
        for row in rows:
            credit = row['credit' if kind=='audio' else 'photoCredit']
            recorded = originals[credit['revision']]
            assert recorded['licenseShortName'] == credit['license']
            assert recorded['sha1'] == credit['sourceSHA1'] and recorded['bytes'] == credit['sourceBytes']
            assert recorded['originalURL'] == credit['originalURL']
            path = source.SOURCES/'original-audio'/(row['word']+'.ogg') if kind=='audio' else source.ASSETS/row['photo']['file']
            assert hashlib.sha1(path.read_bytes()).hexdigest() == recorded['sha1']
    registry = json.loads((ROOT/'web/activities/registry.json').read_bytes())
    for lesson in ('lang.0.phonics','lang.0.rhymes','lang.1.spelling'):
        assert any(r['href']=='/app/language/sound-steps/index.html' for r in registry[lesson])


def test_reader_graph_shortest_trails_and_game_answers_match_dictionary():
    # Use the actual browser model. Floyd–Warshall is independent of the reader's BFS.
    output = subprocess.run(['node','--input-type=module','--eval',"""
import fs from 'node:fs';
import {changedSound,rhymes,shortestTrail,rounds} from './web/language/sound-steps/model.mjs';
const words=JSON.parse(fs.readFileSync('./web/reference-media/lesson-sources/sound-steps/words.json')).words;
console.log(JSON.stringify({pairs:words.flatMap(a=>words.map(b=>({a:a.word,b:b.word,pos:changedSound(a,b),rhyme:rhymes(a,b),trail:shortestTrail(words,a,b)}))),
 games:Object.fromEntries(['picture','change','rhyme','spelling'].map(k=>[k,rounds(words,k,()=>.37)]))}));
"""],cwd=ROOT,check=True,capture_output=True,text=True)
    result = json.loads(output.stdout)
    words = {r['word']:r['phones'] for r in json.loads(source.BANK.read_bytes())['words']}
    def diffs(a,b):
        return [i for i,(x,y) in enumerate(zip(words[a],words[b])) if x!=y]
    dist={(a,b):0 if a==b else 1 if len(diffs(a,b))==1 else 100 for a in words for b in words}
    for k in words:
        for a in words:
            for b in words:dist[a,b]=min(dist[a,b],dist[a,k]+dist[k,b])
    for pair in result['pairs']:
        a,b=pair['a'],pair['b'];changed=diffs(a,b)
        assert pair['pos']==(changed[0] if len(changed)==1 else -1)
        assert pair['rhyme']==(a!=b and words[a][1:]==words[b][1:])
        trail=pair['trail']
        assert trail[0]==a and trail[-1]==b and len(trail)-1==dist[a,b]
        assert all(len(diffs(x,y))==1 for x,y in zip(trail,trail[1:]))
    assert sum(v==1 for v in dist.values())==78
    for mode,items in result['games'].items():
        assert len(items)==(4 if mode=='picture' else 6)
        for q in items:
            assert q['answer'] in q['options'] and len(q['options'])==len(set(q['options']))
            if mode=='picture': assert q['answer']==q['words'][0] and set(q['options'])=={'cat','cup','fish','ship'}
            elif mode=='spelling':
                word,=q['words']
                assert q['pattern'].replace('___',q['answer'])==word
                assert all(q['pattern'].replace('___',option) in words for option in q['options'])
            else:
                a,b=q['words'];index,=diffs(a,b)
                if mode=='rhyme':assert (q['answer']=='Rhyme')==(words[a][1:]==words[b][1:])
                else:assert q['answer']==['beginning','middle','end'][index]
