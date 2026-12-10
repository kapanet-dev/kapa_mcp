# SPDX-License-Identifier: AGPL-3.0-only
"""Offline negative cases and mutation checks; no network or publishing permissions."""
import hashlib
import inspect
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import stage_candidate as stage
import staged_handoff as transfer


def fixture(tmp):
    archive = tmp/'staging.zip'; data = b'one frozen wheel'
    with ZipFile(archive,'w') as z:
        locks = {}
        for slot in stage.slots():
            z.writestr(slot+'/x.whl',data)
            locks[slot] = {'files':{'x.whl':{'size':len(data),'sha256':hashlib.sha256(data).hexdigest(),
                'url':f'https://github.com/kapanet-dev/kapa_mcp/releases/download/v1.2.3/{slot}-x.whl'}}}
        z.writestr('closures.json',json.dumps(locks))
    identity = dict(repo='kapanet-dev/kapa_mcp',workflow=stage.WF,run=48,attempt=2,tag='v1.2.3',commit='1'*40,
                    artifact_id=125,artifact_sha256=stage.digest(archive))
    return archive, identity


@pytest.mark.parametrize('key,wrong',[('artifact_id',126),('run',49),('attempt',1),('tag','v0.0.1'),('commit','2'*40),('workflow','other'),('repo','other')])
def test_identity_rejection_and_mutation(tmp_path,key,wrong):
    archive,expected=fixture(tmp_path); actual=dict(expected,**{key:wrong})
    with pytest.raises(ValueError,match='wrong '+key): stage.check_identity(expected,actual,archive)
    # Disabling this individual comparison must admit the swapped artifact/run/tag.
    src=inspect.getsource(stage.check_identity).replace('for k in expected:',f'for k in set(expected) - {{{key!r}}}:')
    ns=vars(stage).copy(); exec(src,ns); ns['check_identity'](expected,actual,archive)


def test_mutated_zip(tmp_path):
    archive,expected=fixture(tmp_path); archive.write_bytes(archive.read_bytes()+b'x')
    with pytest.raises(ValueError,match='archive bytes'): stage.check_identity(expected,expected,archive)
    ns=vars(stage).copy();exec(inspect.getsource(stage.check_identity).replace("digest(archive) == expected['artifact_sha256']",'True'),ns)
    ns['check_identity'](expected,expected,archive)


def test_exact_export(tmp_path):
    archive,expected=fixture(tmp_path); dest=tmp_path/'release'
    transfer.handoff(expected,expected,archive,dest)
    with ZipFile(archive) as z:
        for slot in stage.slots(): assert (dest/(slot+'-x.whl')).read_bytes()==z.read(slot+'/x.whl')
        assert (dest/'closures.json').read_bytes()==z.read('closures.json')


@pytest.mark.parametrize('path,guard',[
    ('publish-pypi.yml','APPROVED_HANDOFF: ${{ vars.APPROVED_HANDOFF }}'),
    ('publish-pypi.yml','tools/promote_candidate.py publish'),
    ('publish-pypi.yml','publish:\n    needs: build'),
    ('publish-mcp-registry.yml',"github.event.workflow_run.conclusion == 'success'"),
    ('candidate-stage.yml',"github.ref_type == 'tag' && startsWith(github.ref_name, 'v')"),
    ('candidate-stage.yml','sudo unshare --net'),
    ('publish-pypi.yml',"types: [published]"),('publish-pypi.yml','name: production-release-tag'),
    ('publish-mcp-registry.yml','workflows: [Publish Python distributions]'),
    ('publish-mcp-registry.yml',"github.event.workflow_run.event == 'release'"),
    ('publish-mcp-registry.yml','select(.name == "publish")'),
    ('publish-mcp-registry.yml','cmp "$RUNNER_TEMP/$bundle" "registry-dist/$bundle"'),
    ('candidate-stage.yml','environment: candidate-staging'),('candidate-stage.yml','on: workflow_dispatch'),
    ('candidate-stage.yml','python -I -B tools/stage_candidate.py'),
])
def test_workflow_guard_and_mutation(path,guard):
    text=(ROOT/'.github/workflows'/path).read_text('utf-8')
    def contract(s): assert guard in s
    contract(text)
    with pytest.raises(AssertionError): contract(text.replace(guard,'REMOVED'))


BASELINE={'version':'0.3.0','commit':'1'*40,'wheel':'https://example.invalid/kapa_mcp-0.3.0-py3-none-any.whl','sha256':'2'*64}


@pytest.mark.parametrize('baseline,order',[(None,['B']),(BASELINE,['A','B','A'])])
def test_rehearsal_order_and_rollback_mutation(tmp_path,monkeypatch,baseline,order):
    monkeypatch.setattr(stage,'BASELINE',baseline)
    (tmp_path/'closures.json').write_text(json.dumps(dict.fromkeys(stage.slots(),{})))
    def probe(fn, sandbox):
        calls=[]
        def launch(*args,**kwargs):
            assert args[2:4]==('-B',stage.ROOT/'tools/stage_probe.py')
            # Only the baseline slot passes its expected version to the probe.
            assert args[6:]==(('A',baseline['version']) if args[6]=='A' else ('B',))
            calls.append(args[6])
        # Preinstalled slots: exercise selection; candidate-stage CI performs real installation.
        for slot in stage.slots(): (sandbox/slot).mkdir(parents=True)
        with monkeypatch.context() as m:
            m.setattr(Path,'mkdir',lambda *a,**kw:None)
            m.setitem(fn.__globals__,'run',launch)
            fn(tmp_path,sandbox)
        assert calls==order
    probe(stage.dry_run,tmp_path/'first')
    if baseline:
        # Dropping the rollback back to A must be detected.
        ns=vars(stage).copy();exec(inspect.getsource(stage.rehearsal_order).replace("('A', 'B', 'A')","('A', 'B')"),ns)
        exec(inspect.getsource(stage.dry_run),ns)
        with pytest.raises(AssertionError): probe(ns['dry_run'],tmp_path/'second')


def test_slots_follow_baseline(monkeypatch):
    assert stage.BASELINE is None and stage.slots()==('B',)
    monkeypatch.setattr(stage,'BASELINE',BASELINE)
    assert stage.slots()==('A','B')
    with pytest.raises(ValueError,match='baseline wheel digest'): stage.check_baseline('0'*64)
    stage.check_baseline('2'*64)


def test_substituted_member_rejected_before_export(tmp_path):
    zip1, expected = fixture(tmp_path)
    zip2 = tmp_path/'corrupt.zip'
    with ZipFile(zip1) as src, ZipFile(zip2,'w') as dst:
        for name in src.namelist():
            data = src.read(name)
            dst.writestr(name,b'X'+data[1:] if name=='B/x.whl' else data)
    # Even when the container identity matches, the tested file digest must match.
    expected['artifact_sha256'] = stage.digest(zip2)
    dest = tmp_path/'release'
    with pytest.raises(ValueError, match='release bytes'): transfer.handoff(expected,expected,zip2,dest)
    assert not dest.exists()
    ns = vars(transfer).copy()
    exec(inspect.getsource(transfer.handoff).replace("digest(p) == info['sha256']",'True'),ns)
    ns['handoff'](expected,expected,zip2,dest)
    assert (dest/'B-x.whl').read_bytes().startswith(b'X')


@pytest.mark.parametrize('parent,interfaces,reason', [
    ('3:20', ['lo'], None),
    ('4:21', ['lo'], None),
    ('4:20', ['lo'], 'unchanged network namespace'),
    ('3:20', ['lo','eth0'], 'loopback-only'),
    ('3:20', [], 'loopback-only'),
])
def test_network_isolation_without_pid1(monkeypatch,parent,interfaces,reason):
    from types import SimpleNamespace
    reads=[]
    class Proc:
        def __init__(self,path):
            if path.startswith('/proc/1/'):
                raise PermissionError(path)
            self.path=path; reads.append(path)
        def stat(self):
            assert self.path=='/proc/self/ns/net'
            return SimpleNamespace(st_dev=4,st_ino=20)
        def read_text(self):
            assert self.path=='/proc/net/dev'
            return 'header\nheader\n'+''.join(i+': 0 0\n' for i in interfaces)
    monkeypatch.setattr(stage,'Path',Proc)
    monkeypatch.setattr(stage,'sys',SimpleNamespace(platform='linux'))
    if reason:
        with pytest.raises(ValueError,match=reason): stage.check_network_isolation(parent)
    else:
        stage.check_network_isolation(parent)
        assert reads==['/proc/self/ns/net','/proc/net/dev']


def test_snapshot_accepts_bundled_layout():
    m=json.loads((ROOT/'src/kapa_mcp/upstream_pins.json').read_text('utf8'))
    stage.check_snapshot(m['layout'],m['repositories'])


@pytest.mark.parametrize('layout,repos',[
    ('kapa_exam-first-second-shared',{'kapa_edu_1','kapa_edu_2','kapa_skills','kapa_knowledge'}),
    ('kapa_exam-first-second-shared',{'kapa_exam','kapa_skills'}),
    (None,{'kapa_exam','kapa_skills','kapa_knowledge'}),
    ('legacy',{'kapa_exam','kapa_skills','kapa_knowledge'})])
def test_snapshot_rejects_other_layouts(layout,repos):
    with pytest.raises(ValueError,match='snapshot set'):
        stage.check_snapshot(layout,dict.fromkeys(repos))
