# SPDX-License-Identifier: AGPL-3.0-only
"""Prepare isolated, content-addressed inputs. Never publish or set a stable pointer."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = 'b23dc7e9e8b95998a634156db94c01c193f611c7'
BASE_WHEEL = 'https://files.pythonhosted.org/packages/4c/43/40dce25ac348738b942efa3c11e72e0dc8e928595a2eb21db042a73018b1/kapa_mcp-0.2.1-py3-none-any.whl'
BASE_HASH = '0dddcd56d5ef4e8fb4ce41041fce1d48aeed99d06b5f5b5bbb74cfe3e584602b'
REPOS = {'kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge'}
WF = '.github/workflows/candidate-stage.yml'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, cwd=None):
    return subprocess.check_output([str(a) for a in args], cwd=cwd)


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(p, obj):
    p.write_bytes((json.dumps(obj, sort_keys=True, separators=(',', ':'))+'\n').encode())


def check_identity(expected, actual, archive):
    """Expected: protected approval record. Actual: trusted Actions API metadata, not zip contents."""
    need(set(expected) == set(actual) == set('repo workflow run attempt tag commit artifact_id artifact_sha256'.split()), 'identity fields')
    need(expected['repo'] == 'kapanet-dev/kapa_mcp' and expected['workflow'] == WF, 'producer')
    need(re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', expected['tag']) and
         re.fullmatch('[a-f0-9]{40}',expected['commit']) and re.fullmatch('[a-f0-9]{64}',expected['artifact_sha256']), 'invalid release identity')
    need(all(type(expected[k]) is int and expected[k] > 0 for k in ('run','attempt','artifact_id')), 'invalid Actions identity')
    for k in expected:
        need(type(actual[k]) is type(expected[k]) and actual[k] == expected[k], f'wrong {k}')
    need(digest(archive) == expected['artifact_sha256'], 'wrong archive bytes')


def export_exact(source, destination, manifest):
    """Copy only tested release files to a new directory; no archive rebuild or glob upload."""
    destination.mkdir(exist_ok=False)
    for name, info in manifest.items():
        need(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.+-]*', name), 'asset name')
        p = source/name
        need(not p.is_symlink() and p.is_file(), 'missing asset')
        q = destination/name
        shutil.copyfile(p, q)
        need(q.stat().st_size == info['size'] and digest(q) == info['sha256'], 'wrong release bytes')


def stage(out, dist, tag, mirrors=None):
    need(re.fullmatch(r'v\d+\.\d+\.\d+',tag), 'stable tag required')
    out.mkdir(exist_ok=False)
    scratch = out.parent/(out.name+'-build'); scratch.mkdir()
    locks = {}
    for slot in ('A','B'):
        assets = out/slot; assets.mkdir()
        work = scratch/slot; work.mkdir()
        if slot == 'A':
            wheel = assets/BASE_WHEEL.rsplit('/',1)[1]
            with urllib.request.urlopen(BASE_WHEEL, timeout=90) as r, wheel.open('xb') as f:
                shutil.copyfileobj(r,f)
            need(digest(wheel) == BASE_HASH, 'baseline wheel digest')
            for name in ('uv.lock','pyproject.toml'):
                (work/name).write_bytes(run('git','show',f'{BASE}:{name}',cwd=ROOT))
        else:
            wheel, = dist.glob('*.whl'); shutil.copyfile(wheel, assets/wheel.name); wheel = assets/wheel.name
            for name in ('uv.lock','pyproject.toml'): shutil.copyfile(ROOT/name,work/name)
        req = work/'requirements.txt'
        run('uv','export','--frozen','--no-dev','--no-emit-project','--format','requirements-txt','--output-file',req,cwd=work)
        run(sys.executable,'-I','-m','pip','--isolated','download','--only-binary=:all:','--require-hashes','--index-url','https://pypi.org/simple','--dest',assets,'-r',req,cwd=work)
        with ZipFile(wheel) as z:
            pins = json.loads(z.read('kapa_mcp/upstream_pins.json'))['repositories']
        need(set(pins) == REPOS,'snapshot set')
        for repo, pin in pins.items():
            url = 'https://github.com/kapanet-dev/'+repo; rev = pin['commit']
            need(pin['url'] == url and re.fullmatch('[0-9a-f]{40}',rev),'invalid pin')
            target = work/repo
            run('git','init','-q',target)
            run('git','-c','credential.helper=','fetch','--no-tags',str(mirrors/repo) if mirrors else url,rev,cwd=target)
            run('git','update-ref','refs/heads/snapshot',rev,cwd=target)
            run('git','bundle','create',assets/(repo+'.bundle'),'refs/heads/snapshot',cwd=target)
        skills = pins['kapa_skills']['commit']; knowledge = pins['kapa_knowledge']['commit']
        lock = json.loads(run('git','show',knowledge+':deps.lock',cwd=work/'kapa_knowledge'))['kapa_skills']
        need(lock['commit'] == lock['vendor']['commit'] == skills,'knowledge skills pin')
        if slot == 'B':
            for path, h in lock['vendor']['files'].items():
                for repo, spec in [('kapa_skills',skills+':'+path),('kapa_knowledge',knowledge+':vendor/kapa_skills/'+path)]:
                    need(hashlib.sha256(run('git','cat-file','blob',spec,cwd=work/repo)).hexdigest()==h,'vendor bytes')
        files = {p.name:{'size':p.stat().st_size,'sha256':digest(p),'url':f'https://github.com/kapanet-dev/kapa_mcp/releases/download/{tag}/{slot}-{p.name}'} for p in assets.iterdir()}
        locks[slot] = {'files':files,'pins':{r:v['commit'] for r,v in pins.items()},'wheel':wheel.name}
    write(out/'closures.json',locks)


def dry_run(staged, sandbox):
    """No stable pointer, indexes, or updater. Exercise both real installed distributions over stdio."""
    closures = json.loads((staged/'closures.json').read_bytes()); sandbox.mkdir()
    jobs = sandbox/'jobs'; jobs.mkdir()
    for slot in ('A','B','A'):
        root = sandbox/slot; closure = closures[slot]
        venv = root/'venv'; python = venv/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        if not root.exists():
            root.mkdir(); assets = root/'verified'; export_exact(staged/slot,assets,closure['files'])
            run(sys.executable,'-I','-m','venv',venv)
            run(python,'-I','-m','pip','--isolated','install','--no-index','--only-binary=:all:','--find-links',assets,assets/closure['wheel'])
            for repo,rev in closure['pins'].items():
                run('git','-c','core.longpaths=true','clone','-qb','snapshot',assets/(repo+'.bundle'),root/repo)
                need(run('git','rev-parse','HEAD',cwd=root/repo).decode().strip()==rev,'installed revision')
        run(python,'-I','-B',ROOT/'tools/stage_probe.py',root,jobs,slot)


if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('stage',type=Path); p.add_argument('dist',type=Path); p.add_argument('tag'); p.add_argument('--mirrors',type=Path); a=p.parse_args()
    stage(a.stage.resolve(),a.dist.resolve(),a.tag,a.mirrors); dry_run(a.stage.resolve(),a.stage.resolve().with_name(a.stage.name+'-trial'))
