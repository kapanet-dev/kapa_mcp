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
# Slot A is the rollback baseline: a previously published release built on the
# current layout, e.g. {'version': '0.3.0', 'commit': <40-hex tag commit>,
# 'wheel': <PyPI wheel URL>, 'sha256': <64-hex wheel digest>}. None until such a
# release exists; staging and rehearsal then cover the candidate (slot B) only.
BASELINE = None
LAYOUT = 'kapa_exam-first-second-shared'
LAYOUT_REPOSITORIES = {'kapa_exam', 'kapa_skills', 'kapa_knowledge'}
WF = '.github/workflows/candidate-stage.yml'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def slots():
    return ('A', 'B') if BASELINE else ('B',)


def rehearsal_order():
    """With a baseline: install A, upgrade to B, roll back to A. Otherwise B only."""
    return ('A', 'B', 'A') if BASELINE else ('B',)


def check_baseline(actual):
    need(actual == BASELINE['sha256'], 'baseline wheel digest')


def check_head(actual, expected):
    need(actual == expected, 'installed revision')


def check_snapshot(layout, pins):
    need(layout == LAYOUT and set(pins) == LAYOUT_REPOSITORIES, 'snapshot set')


def check_lock(lock, skills):
    need(lock['commit'] == lock['vendor']['commit'] == skills, 'knowledge skills pin')


def check_vendor(blob, approved):
    need(hashlib.sha256(blob).hexdigest() == approved, 'vendor bytes')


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
    for slot in slots():
        assets = out/slot; assets.mkdir()
        work = scratch/slot; work.mkdir()
        if slot == 'A':
            wheel = assets/BASELINE['wheel'].rsplit('/',1)[1]
            with urllib.request.urlopen(BASELINE['wheel'], timeout=90) as r, wheel.open('xb') as f:
                shutil.copyfileobj(r,f)
            check_baseline(digest(wheel))
            for name in ('uv.lock','pyproject.toml'):
                (work/name).write_bytes(run('git','show',f"{BASELINE['commit']}:{name}",cwd=ROOT))
        else:
            wheel, = dist.glob('*.whl'); shutil.copyfile(wheel, assets/wheel.name); wheel = assets/wheel.name
            for name in ('uv.lock','pyproject.toml'): shutil.copyfile(ROOT/name,work/name)
        req = work/'requirements.txt'
        run('uv','export','--frozen','--no-dev','--no-emit-project','--format','requirements-txt','--output-file',req,cwd=work)
        run(sys.executable,'-I','-m','pip','--isolated','download','--only-binary=:all:','--require-hashes','--index-url','https://pypi.org/simple','--dest',assets,'-r',req,cwd=work)
        with ZipFile(wheel) as z:
            manifest = json.loads(z.read('kapa_mcp/upstream_pins.json'))
        pins = manifest['repositories']
        check_snapshot(manifest.get('layout'), pins)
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
        check_lock(lock,skills)
        if slot == 'B':
            run('git','-c','core.longpaths=true','checkout','--detach',skills,cwd=work/'kapa_skills')
            run(sys.executable,'-I','-B',work/'kapa_skills/tools/comparisons.py','--check',cwd=work/'kapa_skills')
            for path, h in lock['vendor']['files'].items():
                for repo, spec in [('kapa_skills',skills+':'+path),('kapa_knowledge',knowledge+':vendor/kapa_skills/'+path)]:
                    check_vendor(run('git','cat-file','blob',spec,cwd=work/repo),h)
        files = {p.name:{'size':p.stat().st_size,'sha256':digest(p),'url':f'https://github.com/kapanet-dev/kapa_mcp/releases/download/{tag}/{slot}-{p.name}'} for p in assets.iterdir()}
        locks[slot] = {'files':files,'pins':{r:v['commit'] for r,v in pins.items()},'wheel':wheel.name}
    write(out/'closures.json',locks)


def dry_run(staged, sandbox):
    """No stable pointer, indexes, or updater. Exercise the real installed distributions over stdio."""
    closures = json.loads((staged/'closures.json').read_bytes()); sandbox.mkdir()
    jobs = sandbox/'jobs'; jobs.mkdir()
    for slot in rehearsal_order():
        root = sandbox/slot; closure = closures[slot]
        venv = root/'venv'; python = venv/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        if not root.exists():
            root.mkdir(); assets = root/'verified'; export_exact(staged/slot,assets,closure['files'])
            run(sys.executable,'-I','-m','venv',venv)
            run(python,'-I','-m','pip','--isolated','install','--no-index','--only-binary=:all:','--find-links',assets,assets/closure['wheel'])
            for repo,rev in closure['pins'].items():
                run('git','-c','core.longpaths=true','clone','-qb','snapshot',assets/(repo+'.bundle'),root/repo)
                check_head(run('git','rev-parse','HEAD',cwd=root/repo).decode().strip(),rev)
        extra = (BASELINE['version'],) if slot == 'A' else ()
        run(python,'-I','-B',ROOT/'tools/stage_probe.py',root,jobs,slot,*extra)


def network_namespace_id():
    stat = Path('/proc/self/ns/net').stat()
    return f'{stat.st_dev}:{stat.st_ino}'


def check_network_isolation(parent):
    need(sys.platform == 'linux' and re.fullmatch(r'[0-9]+:[0-9]+', parent), 'invalid parent network namespace')
    need(network_namespace_id() != parent, 'unchanged network namespace')
    interfaces = {line.split(':', 1)[0].strip() for line in Path('/proc/net/dev').read_text().splitlines()[2:]}
    need(interfaces == {'lo'}, 'loopback-only namespace required')


if __name__ == '__main__':
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='operation',required=True)
    make=sub.add_parser('prepare'); make.add_argument('stage',type=Path); make.add_argument('dist',type=Path); make.add_argument('tag'); make.add_argument('--mirrors',type=Path)
    sub.add_parser('namespace-id')
    trial=sub.add_parser('rehearse'); trial.add_argument('--parent-netns',required=True); trial.add_argument('stage',type=Path); trial.add_argument('sandbox',type=Path)
    a=p.parse_args()
    if a.operation=='prepare': stage(a.stage.resolve(),a.dist.resolve(),a.tag,a.mirrors)
    elif a.operation=='namespace-id': print(network_namespace_id())
    else:
        check_network_isolation(a.parent_netns)
        dry_run(a.stage.resolve(),a.sandbox.resolve())
