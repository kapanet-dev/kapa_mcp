# SPDX-License-Identifier: AGPL-3.0-only
"""AST mutation inventory: each actual gate predicate gets a rejecting witness.

A newly introduced gate without a witness fails CI. The mutant removes only
that gate. End-to-end tests exercise placement, ordering and provenance separately.
"""
import ast
import hashlib
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

TOOLS=Path(__file__).resolve().parents[1]/'tools'
sys.path.insert(0,str(TOOLS))
import stage_candidate as sc
import promote_candidate as pc


def witnesses(tmp):
    f=tmp/'f';f.write_bytes(b'x');g=tmp/'g';g.write_bytes(b'y');fake=SimpleNamespace(is_symlink=lambda:True)
    invalid='0'*64; ident=dict(repo=pc.REPO,workflow=sc.WF,tag='v0.3.0',commit='a'*40,artifact_sha256=invalid,run=1,attempt=1,artifact_id=1)
    return {
        'baseline wheel digest':dict(actual=invalid,BASELINE={'sha256':'1'*64}),'installed revision':dict(actual='x',expected='y'),
        'knowledge skills pin':dict(lock={'commit':'x','vendor':{'commit':'y'}},skills='x'),
        'vendor bytes':dict(blob=b'x',approved=invalid),'identity fields':dict(actual={},expected=ident),
        'producer':dict(expected=dict(ident,repo='other')),'invalid release identity':dict(expected=dict(ident,tag='main')),
        'invalid Actions identity':dict(expected=dict(ident,attempt=0)),"f'wrong {k}'":dict(actual=dict(ident,run=2),expected=ident,k='run'),
        'wrong archive bytes':dict(archive=f,expected=ident),'asset name':dict(name='../escape'),
        'missing asset':dict(p=fake),'wrong release bytes':dict(q=f,p=f,info={'size':1,'sha256':invalid}),
        'stable tag required':dict(tag='main'),'snapshot set':dict(layout='other',pins=dict.fromkeys(sc.LAYOUT_REPOSITORIES)),
        'invalid pin':dict(pin={'url':'bad'},url='expected',rev='a'*40),
        'invalid parent network namespace':dict(sys=SimpleNamespace(platform='win32'),parent='4:11'),
        'unchanged network namespace':dict(network_namespace_id=lambda:'4:11',parent='4:11'),
        'loopback-only namespace required':dict(interfaces={'lo','eth0'}),
        'destination exists':dict(destination=tmp),'slots':dict(locks={'A':1}),
        'wrong release destination':dict(info={'url':'bad'},url='expected'),
        'unexpected staging contents':dict(entries=['a','a'],members={'a'}),
        'invalid API IDs':dict(run_id=1,attempt=0,aid=2),
        'unsuccessful or unexpected attempt':dict(run=dict(id=1,run_attempt=1,repository={'full_name':pc.REPO},path=sc.WF,event='workflow_dispatch',status='completed',conclusion='failure',head_sha='a'*40),run_id=1,attempt=1,workflow=sc.WF,receipt=ident),
        'unowned artifact':dict(a=dict(id=1,workflow_run={'id':999,'head_sha':'a'*40},expired=False,name='candidate-1-1',digest='sha256:'+invalid),aid=1,run_id=1,prefix='candidate',attempt=1,receipt=ident),
        'downloaded artifact digest':dict(p=f,receipt=ident),'protected candidate tag':dict(c=ident,tag='main'),
        'tag target':dict(api=SimpleNamespace(get=lambda _:dict(sha='b'*40)),tag='v0.3.0',c=ident),
        'staging ref':dict(run={'head_branch':'main'},tag='v0.3.0'),
        'authorization artifact contents':dict(z=SimpleNamespace(namelist=lambda:['x'])),
        'unexpected proof contents':dict(z=SimpleNamespace(namelist=lambda:['x'])),
        'U4 evidence digest':dict(raw=b'x',approval={'evidence_sha256':invalid}),
        'row set':dict(keys=[]),'unsupported platform':dict(keys=['linux/riscv64']),'unhashed lock':dict(m=None),
        'row resolution':dict(m=None,names=[],pins={'alpha':'1.0'}),'conflicting row wheel':dict(q=f,p=g),
        'no rehearsal row':dict(row=None),'missing v2 payload':dict(z=SimpleNamespace(namelist=lambda:['closures.json'])),
        'v2 publication disabled':dict(mode='publish',V2_PUBLICATION=False),
        'ledger inside trial directory':dict(outside=lambda ledger,directory:False,ledger=None,directory=tmp),
        'release wheel':dict(name='wrong.whl',tag='v0.3.0'),
        'release identity':dict(release={'id':1},approval={'release_id':2},tag='v0.3.0'),
        'attach requires draft':dict(release={'draft':False}),
        'immutable release required':dict(mode='publish',release={'draft':False,'immutable':False}),
        'release asset digest':dict(remote={},p=f),
        'stable release id':dict(rid=1,approval={'release_id':1}),
        'protected stable release':dict(r={'id':1,'draft':True,'immutable':True},rid=1),
        'stable record asset':dict(found=[],stable=invalid),
        'stable record digest':dict(raw=b'x',stable=invalid),
    }


def gates():
    for module in ('stage_candidate','staged_handoff','promote_candidate','u4_trial'):
        for n in ast.walk(ast.parse((TOOLS/(module+'.py')).read_text('utf8'))):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='need':
                label=n.args[1]; name=label.value if isinstance(label,ast.Constant) else ast.unparse(label)
                yield module,name,n


@pytest.mark.parametrize('module,label,node',list(gates()),ids=[f'{m}:{s}' for m,s,_ in gates()])
def test_no_surviving_gate_mutant(module,label,node,tmp_path):
    env={**vars(sc),**vars(pc),**witnesses(tmp_path)[label]}
    original=compile(ast.Expression(node),module,'eval')
    with pytest.raises(ValueError):eval(original,env)
    # The same rejecting test must fail when its registered gate is removed.
    mutant=compile(ast.fix_missing_locations(ast.Expression(ast.Constant(None))),module,'eval')
    with pytest.raises(pytest.fail.Exception):
        with pytest.raises(ValueError):eval(mutant,env)
