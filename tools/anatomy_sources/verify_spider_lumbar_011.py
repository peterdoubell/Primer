"""Verify SPIDER 11 MRI transport and surfaces against independent SimpleITK source readback.

Use SimpleITK 2.5.8 and NumPy with the original MHA members and publisher CSVs
in .research/spider-lumbar-011. The web reader does not import these packages.
Use --write to regenerate the fixed source-comparison receipt.
"""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import zlib
from pathlib import Path

import numpy as np
import SimpleITK as sitk

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / '.research/spider-lumbar-011'
DOC = ROOT / 'docs/spider-lumbar-011'
ASSETS = ROOT / 'web/reference-media/lesson-sources/spider-lumbar-011'
MANIFEST = ROOT / 'web/radiology/lumbar-source-mri/manifest.json'
OUTPUT = DOC / 'source-comparison.json'
CODES = [*range(1, 9), 100, *range(201, 209)]
AXES = [('ij', 0, 1, 2), ('ik', 0, 2, 1), ('jk', 1, 2, 0)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compressed(name, metadata):
    # The caller supplies a name derived independently from the fixed case grid or code.
    require(metadata['file'] == name, 'Unexpected payload name')
    raw = (ASSETS/name).read_bytes()
    require(len(raw) == metadata['bytes'] and sha(raw) == metadata['sha256'], name+' compressed bytes')
    payload = gzip.decompress(raw)
    require(sha(payload) == metadata['decodedSHA256'], name+' decoded bytes')
    return payload


def source_read(name, metadata):
    path = INPUT/name
    raw = path.read_bytes()
    require(len(raw) == metadata['bytes'] and sha(raw) == metadata['sha256']
            and f'{zlib.crc32(raw):08x}' == metadata['crc32'], name+' archive member')
    image = sitk.ReadImage(str(path))
    require(image.GetDimension() == 3 and image.GetPixelID() == sitk.sitkInt16, name+' original type')
    # Input is LPS. Reorder with ITK's anatomical orientation filter; never interpolate.
    orient = sitk.DICOMOrientImageFilter()
    orient.SetDesiredCoordinateOrientation('RAS')
    oriented = orient.Execute(image)
    require(tuple(orient.GetPermuteOrder()) == (0, 1, 2)
            and tuple(orient.GetFlipAxes()) == (True, True, False), name+' index permutation')
    require(image.GetSize() == oriented.GetSize() == (126,512,675), name+' size')
    source_hash = sha(sitk.GetArrayViewFromImage(image).astype('<i2',copy=False).tobytes())
    return image, oriented, {'memberSHA256':sha(raw),'originalIJKInt16SHA256':source_hash}


def coordinate(index, source, oriented, affine):
    current = tuple(int(i) for i in index)
    point = oriented.TransformIndexToPhysicalPoint(current)
    original = source.TransformPhysicalPointToIndex(point)
    expected = (source.GetWidth()-1-current[0], source.GetHeight()-1-current[1], current[2])
    require(original == expected, 'Source voxel index correspondence')
    xyz = np.multiply(source.TransformIndexToPhysicalPoint(original),[-1,-1,1])
    difference = float(np.max(np.abs(xyz-(affine @ np.array([*current,1]))[:3])))
    require(difference < 1e-9, 'Source RAS affine differs from original ITK physical point')
    return original, [round(float(v),9) for v in xyz]


def verify_bricks(image, mask, manifest):
    entries = {tuple(r['start']):r for r in manifest['bricks']}
    shape = image.shape
    starts = list(itertools.product(*(range(0,s,64) for s in shape)))
    require(set(entries) == set(starts) and len(starts) == len(manifest['bricks']),
            'Missing, overlapping or repeated brick origins')
    names = set()
    cells = 0
    record = np.dtype([('mri','<i2'),('mask','u1'),('reserved','u1')])
    for start in starts:
        name='brick-'+'-'.join(str(n) for n in start)+'.gz'
        entry=entries[start]
        size=tuple(min(64,s-i) for s,i in zip(shape,start))
        require(size == tuple(entry['size']), name+' dimensions')
        original_region=tuple(slice(i,i+n) for i,n in zip(start,size))
        samples=np.frombuffer(compressed(name,entry),dtype=record).reshape(size,order='F')
        require(np.array_equal(samples['mri'],image[original_region]), name+' original MRI value mismatch')
        require(np.array_equal(samples['mask'],mask[original_region]), name+' original label mismatch')
        require(not np.any(samples['reserved']),name+' reserved membership')
        cells += samples.size
        names.add(name)
    require(cells==image.size,'Complete grid coverage')
    return names, {'bricks':len(names),'cellsCompared':int(cells),'allMRIValuesMatchSource':True,
                   'allLabelCodesMatchSource':True,'emptyReservedMembership':True}


def lattice_ids(coords,shape):
    return np.ravel_multi_index(coords.T, tuple(2*s+1 for s in shape))


def surface(code, roi, start, shape, spacing, published):
    name=f'mesh-{code}.gz'; raw=compressed(name,published)
    n=published['vertices']; count=published['triangles']
    require(len(raw)==12*(n+count), name+' buffer length')
    position=np.frombuffer(raw,'<f4',count=3*n).reshape(-1,3).astype(np.float64)
    tri=np.frombuffer(raw,'<u4',offset=12*n).reshape(-1,3).astype(np.int64)
    require(np.all(np.isfinite(position)) and tri.max()<n and np.unique(tri).size==n, name+' indices or coordinates')
    native=position/spacing
    twice=np.rint(2*native).astype(np.int64)
    require(np.max(np.abs(native-twice/2))<5e-5 and np.all(twice>=0)
            and np.all(twice<=2*(shape-1)),name+' physical voxel-centre registration')
    odd=np.sum(twice%2,axis=1)
    require(np.all((odd==1)|(odd==3)),name+' unexpected vertex class')
    edge_ids=[]
    for axis in range(3):
        # Every pair of adjacent source samples with different membership
        # contributes an isosurface crossing exactly halfway along their edge.
        left=[slice(None)]*3;right=left.copy()
        left[axis]=slice(None,-1);right[axis]=slice(1,None)
        crossing=(np.argwhere(roi[tuple(left)]!=roi[tuple(right)])+start)*2
        crossing[:,axis]+=1
        edge_ids.append(lattice_ids(crossing,shape))
    require(np.array_equal(np.sort(lattice_ids(twice[odd==1],shape)),np.sort(np.concatenate(edge_ids))),
            name+' native mask edge crossings')
    # Each face must be wholly within one mixed source cell and the set of
    # these cells must cover the entire source interface, including ambiguity cases.
    limits=tuple(np.array(roi.shape)-1)
    corner_sets=[roi[tuple(slice(bit,bit+d) for bit,d in zip(bits,limits))]
                 for bits in itertools.product(range(2),repeat=3)]
    mixed=np.logical_or.reduce(corner_sets) & ~np.logical_and.reduce(corner_sets)
    points=twice[tri]
    cell=np.minimum((points.min(axis=1)+points.max(axis=1))//4,shape-2)
    require(np.all(points>=2*cell[:,None,:]) and np.all(points<=2*cell[:,None,:]+2),name+' faces outside source cells')
    classified=np.unique(np.ravel_multi_index(cell.T,tuple(shape)))
    original=np.ravel_multi_index((np.argwhere(mixed)+start).T,tuple(shape))
    require(np.array_equal(classified,original),name+' source boundary cell coverage')
    centres=twice[odd==3]//2-start
    if centres.size:
        require(np.all(mixed[tuple(centres.T)]),name+' ambiguity centres outside mixed cells')
    # In ordinary cells the vertex winding points down the gradient of the
    # trilinear binary indicator. Ambiguous cells can use an interior vertex
    # and their piecewise-planar triangulation can depart locally from that gradient.
    local=cell-start
    t=points.mean(axis=1)/2-cell
    gradient=np.zeros_like(t)
    for bits in itertools.product(range(2),repeat=3):
        membership=roi[tuple((local+bits).T)]
        for k in range(3):
            a=(k+1)%3; b=(k+2)%3
            gradient[:,k]+=membership*(1 if bits[k] else -1)*(t[:,a] if bits[a] else 1-t[:,a])*(t[:,b] if bits[b] else 1-t[:,b])
    native_normal=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
    nonnegative=np.einsum('ij,ij->i',native_normal,gradient)>=-1e-10
    exceptional=np.ravel_multi_index(cell[nonnegative].T,tuple(shape))
    ambiguity=np.ravel_multi_index((centres+start).T,tuple(shape))
    require(np.isin(exceptional,ambiguity).all(),name+' unexpected triangle winding in ordinary source cells')
    # Each native mask in this case remains inside the released grid. Check that
    # every edge of EVERY connected mesh component has two oppositely directed uses.
    directed=np.concatenate((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]))
    lo=np.min(directed,axis=1);hi=np.max(directed,axis=1)
    require(np.all(lo<hi),name+' repeated triangle index')
    pair=lo*n+hi
    forward=np.sort(pair[directed[:,0]==lo]);back=np.sort(pair[directed[:,1]==lo])
    require(np.array_equal(forward,back) and (np.diff(forward)>0).all(),name+' open or nonmanifold edge')
    axes=np.cross(position[tri[:,1]]-position[tri[:,0]],position[tri[:,2]]-position[tri[:,0]])
    require(np.all(np.linalg.norm(axes,axis=1)>0),name+' degenerate triangle')
    vol=np.einsum('ij,ij->',position[tri[:,0]]-position.mean(axis=0),axes)/6
    require(vol>0,name+' signed geometry volume')
    return {'file':name,'vertices':n,'triangles':count,'sha256':sha(raw),
            'nativeEdgeCrossings':int(np.sum(odd==1)),'mixedCellCentreVertices':len(centres),
            'verifiedMixedSourceCells':int(np.count_nonzero(mixed)), 'oppositeTwoFaceEdges':int(len(forward)),
            'ordinaryCellWindingFollowsOutwardSourceGradient':True,
            'ambiguousCellTrianglesWithNonnegativeGradientDot':int(nonnegative.sum()),
            'outwardSignedMeshVolumeMm3':round(float(vol),3),
            'boundsRASAxisMmFromGridOrigin':np.round([position.min(axis=0),position.max(axis=0)],6).tolist()}


def subset(code, image, mask, originals, oriented, affine, label):
    shape=np.asarray(image.shape);spacing=np.diag(affine)[:3]
    occupancy=mask==code
    axes=[np.flatnonzero(np.any(occupancy,axis=tuple(j for j in range(3) if j!=i))) for i in range(3)]
    low=np.array([a[0] for a in axes]);high=np.array([a[-1] for a in axes])
    exact_bounds=np.array([low,high])
    require(exact_bounds.tolist()==label['boundsIndex'],f'Label {code} extent')
    cells=int(np.count_nonzero(occupancy))
    contact=bool(np.any(low==0) or np.any(high==shape-1))
    require(cells==label['voxelCount'] and contact==label['touchesGridEdge'],f'Label {code} occupied count or edges')
    require(not contact,f'Label {code} touches a source edge; a closed surface would need separate examination')
    focus=label['focus'];index,ras=coordinate(focus,originals[0],oriented,affine)
    intensity=int(originals[0].GetPixel(index));member=int(originals[1].GetPixel(index))
    require(member==code and int(image[tuple(focus)])==intensity,f'Label {code} native focus')
    extent_start=np.maximum(low-1,0);extent_end=np.minimum(high+2,shape)
    crop=tuple(slice(a,b) for a,b in zip(extent_start,extent_end))
    mesh=surface(code,occupancy[crop],extent_start,shape,spacing,label['mesh'])
    sections=[]
    for plane,h,v,n in AXES:
        # Native reader's unflipped frame stores increasing horizontal index
        # and decreasing vertical index in its rows; display orientation is separate.
        grey=np.take(image,focus[n],axis=n).T[::-1].astype('<i2',copy=False)
        codes=np.take(mask,focus[n],axis=n).T[::-1].astype('u1')
        member_plane=codes==code
        sections.append({'plane':plane,'fixed':focus[n],'width':grey.shape[1],'height':grey.shape[0],
                         'storedMRIInt16SHA256':sha(grey.tobytes()),'allCodesUint8SHA256':sha(codes.tobytes()),
                         'binaryMaskUint8SHA256':sha(member_plane.tobytes()),'selectedCells':int(member_plane.sum()),
                         'selectedAreaMm2':round(float(member_plane.sum()*spacing[h]*spacing[v]),6)})
    return {'code':code,'voxelCount':cells,'focus':focus,'sourceIndex':list(index),'sourceRASmm':ras,
            'sourceStoredMRI':intensity,'sourceCode':member,'boundsRASIndex':exact_bounds.tolist(),
            'tissue':label['tissue'],'sourceOrdinal':label['ordinal'],'touchesAcquisitionEdge':contact,'sourceMaskVolumeMm3':round(float(cells*np.prod(spacing)),3),
            'mesh':mesh,'sections':sections}


def verify():
    m=json.loads(MANIFEST.read_bytes())
    members={n:r for archive in json.loads((DOC/'source-members.json').read_bytes()) for n,r in archive['members'].items()}
    img_name='images-11_t2_SPACE.mha';mask_name='masks-11_t2_SPACE.mha'
    img,im,r1=source_read(img_name,members[img_name]);lab,ma,r2=source_read(mask_name,members[mask_name])
    require(r1['originalIJKInt16SHA256']==m['originalImageSHA256']
            and r2['originalIJKInt16SHA256']==m['originalMaskSHA256'],'Original signed sample fingerprints')
    require(np.allclose(im.GetSpacing(),m['spacingMm'],rtol=0,atol=1e-12),'Source sampling')
    affine=np.asarray(m['affine']);shape=im.GetSize()
    for idx in itertools.product(*[(0,s-1) for s in shape]):
        coordinate(idx,img,im,affine);coordinate(idx,lab,ma,affine)
    image=sitk.GetArrayViewFromImage(im).T;mask=sitk.GetArrayViewFromImage(ma).T
    require(list(shape)==m['shape'] and m['brickSize']==64 and m['encoding']=='int16-le+two-labels','Manifest encoding')
    names,transport=verify_bricks(image,mask,m)
    require([r['code'] for r in m['labels']]==CODES and np.array_equal(np.unique(mask),[0,*CODES]),'Publisher label identities')
    labels=[]
    for row in m['labels']:
        code=row['code']
        tissue='canal' if code==100 else 'disc' if code>200 else 'vertebra'
        ordinal=None if code==100 else code-200 if code>200 else code
        require((row['tissue'],row['ordinal'])==(tissue,ordinal),'Published ordinal semantics')
        label=subset(code,image,mask,(img,lab),im,affine,row)
        labels.append(label);names.add(label['mesh']['file'])
    require({p.name for p in ASSETS.glob('*.gz')}==names,'Extra or missing transport payload')
    grades_path=INPUT/'grades.csv';overview=INPUT/'overview.csv'
    require(hashlib.md5(grades_path.read_bytes()).hexdigest()=='a5b7a6ad7fb4daa0bfa650b716f026f6'
            and hashlib.md5(overview.read_bytes()).hexdigest()=='f9a808d2cf67844baa32114a1a769fde','Publisher CSV bytes')
    with grades_path.open() as inp: grades=[r for r in csv.DictReader(inp) if r['Patient']=='11']
    with overview.open() as inp: row,=[r for r in csv.DictReader(inp) if r['new_file_name']=='11_t2_SPACE']
    require(grades==m['grades'] and [int(r['IVD label']) for r in grades]==list(range(1,9)),'Eight original patient grade rows')
    require(all(m['series'][k]==row[k] for k in m['series']),'Published case metadata')
    return {'schemaVersion':1,'case':'11_t2_SPACE','reader':'SimpleITK; DICOMOrient RAS without interpolation',
            'source':{img_name:r1,mask_name:r2},'shape':list(shape),'spacingMm':list(im.GetSpacing()),
            'originalLPSOriginMm':list(img.GetOrigin()),'originalLPSIndexDirection':list(img.GetDirection()),
            'rasIndexToRASmm':affine.tolist(),
            'geometry':'All eight image and mask corners and all 17 focus points matched original ITK LPS physical coordinates after LPS-to-RAS conversion (tolerance 1e-9 mm). Mesh positions are native axis mm relative to the reindexed grid origin.',
            'transport':transport,'labels':labels,'gradeCSV_SHA256':sha(grades_path.read_bytes()),
            'seriesCSV_SHA256':sha(overview.read_bytes()),'gradeRows':len(grades),'clinicalApproval':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true',help='write the fixed verification receipt')
    args=parser.parse_args()
    result=verify()
    data=json.dumps(result,indent=2)+'\n'
    if args.write:OUTPUT.write_text(data)
    elif OUTPUT.read_text()!=data:raise SystemExit('Stored SPIDER verification receipt differs')
    print(f"Verified {result['transport']['cellsCompared']:,} original samples and labels, {len(result['labels'])} surfaces and {result['gradeRows']} grade rows.")
