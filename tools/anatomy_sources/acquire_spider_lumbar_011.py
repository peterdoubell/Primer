"""Fetch only the two pinned case members of the versioned SPIDER v4 archives."""
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from remote_zip_source import RemoteZipSource

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT/'.research/spider-lumbar-011'
RECEIPT = ROOT/'docs/spider-lumbar-011/source-members.json'
BASE = 'https://zenodo.org/records/10159290/files/'


class VersionedArchive(RemoteZipSource):
    def fetch(self,start,stop):
        if not 0 <= start <= stop < self.size:
            raise ValueError('Source range outside archive')
        req=Request(f'{self.url}?download=1&part={start}-{stop}',
                    headers={'Range':f'bytes={start}-{stop}','Accept-Encoding':'identity'})
        with urlopen(req,timeout=75) as response:
            if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{stop}/{self.size}':
                raise ValueError('Unexpected source range')
            data=response.read(stop-start+2)
        if len(data)!=stop-start+1:raise ValueError('Truncated range')
        return data


def acquire():
    CACHE.mkdir(parents=True,exist_ok=True)
    receipt={r['archive']:r for r in json.loads(RECEIPT.read_bytes())}
    for kind in ('images','masks'):
        name=kind+'-11_t2_SPACE.mha'
        rec=receipt[kind+'.zip']
        member=rec['members'][name]
        target=CACHE/name
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest()==member['sha256']:continue
        archive=VersionedArchive(BASE+kind+'.zip',rec['archiveSize'])
        if hashlib.sha256(archive.central_directory).hexdigest()!=rec['directorySHA256']:raise ValueError('Directory changed')
        raw=archive.member(kind+'/11_t2_SPACE.mha')
        if hashlib.sha256(raw).hexdigest()!=member['sha256']:raise ValueError('Source member changed')
        target.write_bytes(raw)
    for key,target,md5 in [('overview.csv','overview.csv','f9a808d2cf67844baa32114a1a769fde'),('radiological_gradings.csv','grades.csv','a5b7a6ad7fb4daa0bfa650b716f026f6')]:
        with urlopen(BASE+key,timeout=75) as response:raw=response.read(512*1024)
        if hashlib.md5(raw).hexdigest()!=md5:raise ValueError('Publisher table changed')
        (CACHE/target).write_bytes(raw)

if __name__=='__main__':
    acquire()
