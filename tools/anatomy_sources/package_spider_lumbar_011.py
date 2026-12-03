"""Package the aligned SPIDER 11 T2 SPACE series using a reversible RAS axis permutation."""
import csv
import gzip
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, find_objects
from skimage.measure import marching_cubes

ROOT=Path(__file__).resolve().parents[2]
STUDY='spider-lumbar-011'
INPUT=ROOT/'.research'/STUDY
WEB=ROOT/'web/reference-media/lesson-sources'/STUDY
DOC=ROOT/'docs'/STUDY
SIDE=64
PALETTE=[(212,168,116),(108,174,220),(207,132,164),(147,194,145),
         (195,156,211),(216,185,104),(121,183,175),(178,171,211)]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return (json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode()


def mha(path, expected):
    raw=path.read_bytes()
    if digest(raw)!=expected:raise ValueError('Original MHA member changed')
    header, data=raw.split(b'ElementDataFile = LOCAL\n',1)
    fields=dict(line.split(' = ',1) for line in header.decode('ascii').splitlines())
    if (fields['ElementType'],fields['BinaryDataByteOrderMSB'],fields['CompressedData'],fields['NDims'])!=('MET_SHORT','False','True','3'):
        raise ValueError('Unsupported source encoding')
    if len(data)!=int(fields['CompressedDataSize']):raise ValueError('Truncated MetaImage')
    shape=tuple(map(int,fields['DimSize'].split()))
    matrix=np.fromstring(fields['TransformMatrix'],sep=' ').reshape(3,3).T
    if not np.allclose(matrix,np.eye(3),rtol=0,atol=1e-14):raise ValueError('Expected axis-aligned source grid')
    samples=np.frombuffer(zlib.decompress(data),dtype='<i2').reshape(shape,order='F')
    return samples,fields


def pack():
    WEB.mkdir(parents=True,exist_ok=True)
    archive=json.loads((DOC/'source-members.json').read_bytes())
    files={k:v for a in archive for k,v in a['members'].items()}
    def source(kind):
        name=kind+'-11_t2_SPACE.mha'
        return mha(INPUT/name,files[name]['sha256'])
    im,h=source('images');mask,mh=source('masks')
    spacing=np.fromstring(h['ElementSpacing'],sep=' '); origin=np.fromstring(h['Offset'],sep=' ')
    for key in ['Offset','ElementSpacing','TransformMatrix']:
        if not np.allclose(np.fromstring(h[key],sep=' '),np.fromstring(mh[key],sep=' '),rtol=0,atol=1e-10):
            raise ValueError('Image and label spatial frames differ')
    if im.shape!=mask.shape or im.shape!=(126,512,675):raise ValueError('Source shape mismatch')
    # Increasing source indices are L, P and S. Reverse I/J without interpolation.
    image=im[::-1,::-1,:];native_labels=mask[::-1,::-1,:]
    labels=native_labels.astype(np.uint8)
    if not np.array_equal(labels,native_labels):raise ValueError('Unrepresentable source code')
    affine=np.diag([*spacing,1.0]);affine[:3,3]=[-origin[0]-(im.shape[0]-1)*spacing[0],-origin[1]-(im.shape[1]-1)*spacing[1],origin[2]]

    def write(name,payload):
        data=gzip.compress(payload,compresslevel=6,mtime=0)
        (WEB/name).write_bytes(data)
        return dict(file=name,bytes=len(data),sha256=digest(data),decodedSHA256=digest(payload))

    grade_file=INPUT/'grades.csv'
    overview_file=INPUT/'overview.csv'
    for file,md5 in [(grade_file,'a5b7a6ad7fb4daa0bfa650b716f026f6'),(overview_file,'f9a808d2cf67844baa32114a1a769fde')]:
        if hashlib.md5(file.read_bytes()).hexdigest()!=md5:raise ValueError('Publisher CSV changed')
    with grade_file.open() as f:
        grades=[dict(row) for row in csv.DictReader(f) if row['Patient']=='11']
    with overview_file.open() as f:
        series,=[row for row in csv.DictReader(f) if row['new_file_name']=='11_t2_SPACE']
    codes,counts=np.unique(labels,return_counts=True)
    if set(codes)!={0,100,*range(1,9),*range(201,209)}:raise ValueError('Unexpected source labels')
    objects=find_objects(labels);entries=[]
    for code,count in zip(codes,counts):
        code=int(code)
        if not code:continue
        slices=objects[code-1];low=np.array([s.start for s in slices]);high=np.array([s.stop-1 for s in slices])
        start=np.maximum(0,low-1);stop=np.minimum(im.shape,high+2)
        roi=labels[tuple(slice(a,b) for a,b in zip(start,stop))]==code
        distance=distance_transform_edt(np.pad(roi,1),sampling=spacing)[1:-1,1:-1,1:-1]
        focus=np.array(np.unravel_index(distance.argmax(),roi.shape))+start
        verts,faces,_,_=marching_cubes(roi.astype(np.uint8),level=.5,allow_degenerate=False,gradient_direction='ascent')
        pos=np.ascontiguousarray((verts+start)*spacing,dtype='<f4');indices=np.ascontiguousarray(faces,dtype='<u4')
        mesh=write(f'mesh-{code}.gz',pos.tobytes()+indices.tobytes());mesh.update(vertices=len(pos),triangles=len(indices))
        tissue='disc' if code>200 else 'canal' if code==100 else 'vertebra'
        ordinal=code-200 if tissue=='disc' else code if tissue=='vertebra' else None
        name='Spinal canal' if tissue=='canal' else ('Disc ' if tissue=='disc' else 'Vertebra ')+str(ordinal)
        color=(90,218,220) if tissue=='canal' else PALETTE[ordinal-1]
        if tissue=='disc':color=tuple(min(255,round(.68*c+75)) for c in color)
        entries.append(dict(code=code,name=name,tissue=tissue,ordinal=ordinal,color=color,voxelCount=int(count),
                            boundsIndex=[low.tolist(),high.tolist()],focus=focus.tolist(),mesh=mesh,
                            touchesGridEdge=bool(np.any(low==0) or np.any(high==np.array(im.shape)-1))))
    bricks=[]
    for k in range(0,im.shape[2],SIDE):
        for j in range(0,im.shape[1],SIDE):
            for i in range(0,im.shape[0],SIDE):
                sl=np.s_[i:i+SIDE,j:j+SIDE,k:k+SIDE]
                sample=image[sl].ravel(order='F');cells=np.zeros((sample.size,4),dtype=np.uint8)
                cells[:,:2]=sample.astype('<i2').view(np.uint8).reshape(-1,2)
                cells[:,2]=labels[sl].ravel(order='F')
                row=write(f'brick-{i}-{j}-{k}.gz',cells.tobytes());row.update(start=[i,j,k],size=list(image[sl].shape));bricks.append(row)
    selected={k:series[k] for k in ['new_file_name','subset','num_vertebrae','num_discs','EchoTime','RepetitionTime',
                                      'MagneticFieldStrength','SliceThickness','SpacingBetweenSlices','SeriesDescription','MRAcquisitionType']}
    manifest=dict(id=STUDY,encoding='int16-le+two-labels',shape=list(im.shape),spacingMm=spacing.tolist(),affine=affine.tolist(),
                  originalImageSHA256=digest(im.tobytes(order='F')),originalMaskSHA256=digest(mask.tobytes(order='F')),
                  originalHeader=h,originalMaskHeader=mh,series=selected,grades=grades,
                  brickSize=SIDE,bricks=bricks,labels=entries)
    blob=json_bytes(manifest);(ROOT/'web/radiology/lumbar-source-mri/manifest.json').write_bytes(blob)
    print(len(bricks),'bricks;',len(entries),'surfaces;',sum(r['mesh']['triangles'] for r in entries),'triangles;',digest(blob))

if __name__=='__main__':
    pack()
