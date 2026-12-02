"""Reproduce the phonics bank from its pinned dictionary, recordings and source records."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / 'docs/sound-steps'
ASSETS = ROOT / 'web/reference-media/lesson-sources/sound-steps'
BANK = ASSETS / 'words.json'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(*, check_decode=False):
    source = json.loads((SOURCES / 'sources.json').read_bytes())
    raw = gzip.decompress((SOURCES / 'cmudict.dict.gz').read_bytes())
    if sha(raw) != source['dictionary']['sha256']:
        raise ValueError('Dictionary source differs')
    pronunciations = dict(line.split(' ', 1) for line in raw.decode('latin1').splitlines())
    entries = []
    for word, record in source['records'].items():
        if not re.fullmatch('[a-z]+', word):
            raise ValueError('Unexpected word identifier')
        credit = record['audio']
        original = SOURCES / 'original-audio' / (word + '.ogg')
        if sha(original.read_bytes()) != credit['sourceSHA256']:
            raise ValueError('Original recording differs: ' + word)
        path = ASSETS / (word + '.wav')
        with wave.open(str(path)) as audio:
            channels = audio.getnchannels()
            rate = audio.getframerate()
            frames = audio.getnframes()
            if audio.getsampwidth() != 2 or audio.getcomptype() != 'NONE':
                raise ValueError('Expected signed 16-bit PCM')
            pcm = audio.readframes(frames)
        if check_decode:
            decoded = subprocess.check_output(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i', str(original),
                                               '-fflags', '+bitexact', '-flags:a', '+bitexact', '-c:a', 'pcm_s16le',
                                               '-f', 's16le', '-'])
            if decoded != pcm:
                raise ValueError('Decoded original differs: ' + word)
        samples = struct.unpack('<' + str(frames * channels) + 'h', pcm)
        peaks = []
        for i in range(64):
            part = samples[(i*frames//64)*channels:((i+1)*frames//64)*channels]
            peaks.append([min(part), max(part)])
        graphemes = re.findall(r'ch|sh|.', word)
        phones = pronunciations[word].split()
        if len(graphemes)!=3 or len(phones)!=3 or not phones[1].endswith('1'):
            raise ValueError('Word does not have the reviewed three-sound mapping: ' + word)
        entry = dict(word=word,graphemes=graphemes,phones=phones,
                     audio=dict(file=path.name,rate=rate,frames=frames,channels=channels,pcmSHA256=sha(pcm),
                                sha256=sha(path.read_bytes()),peaks=peaks),credit=credit)
        if 'photo' in record:
            image = record['photo']
            path = ASSETS / (word + '.jpg')
            if sha(path.read_bytes()) != image['sourceSHA256']:
                raise ValueError('Original photograph differs: ' + word)
            entry.update(photo=dict(file=path.name,alt=image['alt'],width=image['width'],height=image['height'],
                                    sha256=image['sourceSHA256']),
                         photoCredit={k:v for k,v in image.items() if k not in ('alt','width','height')})
        entries.append(entry)
    return dict(version=1,dictionary=source['dictionary'],words=entries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true',help='Regenerate the owned word bank')
    parser.add_argument('--check-decode',action='store_true',help='Compare every PCM sample with an independent FFmpeg decode')
    args=parser.parse_args()
    payload=(json.dumps(build(check_decode=args.check_decode),ensure_ascii=False,separators=(',',':'))+'\n').encode()
    if args.write:BANK.write_bytes(payload)
    elif payload!=BANK.read_bytes():raise SystemExit('Distributed word bank differs from the original sources')
    print('Verified 25 recordings and four photographs:',sha(payload))
