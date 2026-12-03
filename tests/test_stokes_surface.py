"""Verify the surface lab against independent polynomial antiderivatives."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MODULE = './web/math/stokes-surface/model.mjs'


def node(script):
    return subprocess.check_output(
        ['node', '--input-type=module', '--eval', script], cwd=ROOT, text=True
    )


def test_closed_forms_and_oriented_incidences_through_all_controls():
    script = """
import assert from 'node:assert/strict';
import {build,DENOMINATOR} from './web/math/stokes-surface/model.mjs';
let count=0;
for(const n of [8,16])for(const hole of [false,true])for(const reverse of [false,true])
 for(const relief of [-2,-1,0,1,2])for(const tilt of [-1,0,1])for(const diagonal of [false,true])
 for(const [field,integrand] of [['shear',1],['coupled',2],['sideways',tilt],['potential',0]]){
   const m=build({n,hole,reverse,relief,tilt,diagonal,field}),sign=reverse?-1:1;
   // On the flat spanning plane z = tilt*(x-1), the projected domain has
   // centroid (1,0) and area 16 (or 12 with the hole).
   const expected=sign*(hole?12:16)*integrand*DENOMINATOR;
   assert.equal(m.flux,expected||0);assert.equal(m.boundary,expected||0);
   assert.equal(m.loops.length,hole?2:1);
   assert.equal(m.loops[0].area,16*sign);assert.equal(m.loops[0].total,16*sign*integrand*DENOMINATOR||0);
   if(hole){assert.equal(m.loops[1].area,-4*sign);assert.equal(m.loops[1].total,-4*sign*integrand*DENOMINATOR||0);}
   assert.equal(m.faces.length,hole?3*n*n/2:2*n*n);
   for(const f of m.faces){assert.ok(Number.isSafeInteger(f.flux));assert.equal(f.flux||0,f.uses.reduce((s,u)=>s+u.integral,0));}
   for(const e of m.edges){assert.ok(e.uses.length===1||e.uses.length===2);if(e.uses.length===2){
     const [a,b]=e.uses;assert.equal(a.a,b.b);assert.equal(a.b,b.a);assert.equal(a.integral+b.integral,0);
   }}
   count++;
 }
console.log(count);
"""
    assert int(node(script)) == 960


def reference_edge(a, b, field):
    x, y, z = a
    X, Y, Z = b
    if field == 'potential':
        return X*Y*Z-x*y*z
    if field == 'shear':
        return (Y-y)*(X+x)/2
    if field == 'sideways':
        return (Y-y)*(Z+z)/2
    # Integrate the monomial expansion along the segment, independent of
    # the runtime's endpoint/midpoint quadrature and common integer scale.
    x_squared = (x*x+x*X+X*X)/3
    xy = (2*x*y+x*Y+X*y+2*X*Y)/6
    return (Y-y)*(x_squared+(Z+z)/2)+(Z-z)*xy


def test_local_work_and_flux_against_fraction_antiderivatives():
    script = """
import {build,Q,DENOMINATOR,fields} from './web/math/stokes-surface/model.mjs';
const out={};
for(const field of Object.keys(fields)){
 const {vertices,faces}=build({field,relief:-2,tilt:1,reverse:true,diagonal:true,hole:true});
 out[field]={Q,DENOMINATOR,vertices,faces:faces.map(f=>({ids:f.ids,edge:f.uses.map(e=>e.integral),flux:f.flux}))};
}
console.log(JSON.stringify(out));
"""
    for name, data in json.loads(node(script)).items():
        points = [tuple(Fraction(c, data['Q']) for c in v) for v in data['vertices']]
        for f in data['faces']:
            a,b,c = [points[i] for i in f['ids']]
            work = [reference_edge(a,b,name),reference_edge(b,c,name),reference_edge(c,a,name)]
            assert [Fraction(k,data['DENOMINATOR']) for k in f['edge']] == work
            assert Fraction(f['flux'],data['DENOMINATOR']) == sum(work)
