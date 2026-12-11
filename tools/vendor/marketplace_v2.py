# SPDX-License-Identifier: AGPL-3.0-only
"""Offline update-sync contract v2 (3-pin kapa_exam layout only). Canonical verifier.

Receipts, expected digests and the single-use ledger come from independent protected
inputs, never from the candidate. Policy checks use gate() with a unique reason;
syntax errors in wheel/marker/version text use bad() and always fail closed.
kapa_mcp vendors this file byte-for-byte; see README.md in this directory.
"""
import hashlib
import json
import ntpath
import os
import posixpath
import re
import zipfile
from email.parser import HeaderParser
from pathlib import Path

SCHEMA = 2
LAYOUT = 'kapa_exam-first-second-shared'
REPOS = ('kapa_exam', 'kapa_knowledge', 'kapa_skills')
APP = 'kapa-mcp'
PYTHON = '3.12'
CLIENT = 'claude-code'
SERVER_ID = 'plugin:kapa:kapa'
ROOT_TOKEN = '${CLAUDE_PLUGIN_ROOT}'
ENTRY = ROOT_TOKEN + '/entry.py'
CAPABILITIES = ('kapa_get_comparisons', 'kapa_read_question')
BASE_CHECKS = ('install', 'interrupted_recovery', 'update', 'verify')
LINUX_GLIBC = (2, 28)  # a linux row means a glibc 2.28 host
LEGACY_MANYLINUX = {(2, 17): 'manylinux2014', (2, 12): 'manylinux2010', (2, 5): 'manylinux1'}
MACOS = (14, 0)       # a macos row means a macOS 14.0 host: wheels must install there
# (os, arch) -> marker environment. Anything else is an unsupported platform.
HOSTS = {
    ('windows', 'x86_64'): dict(os_name='nt', sys_platform='win32', platform_system='Windows', platform_machine='AMD64'),
    ('linux', 'x86_64'): dict(os_name='posix', sys_platform='linux', platform_system='Linux', platform_machine='x86_64'),
    ('linux', 'aarch64'): dict(os_name='posix', sys_platform='linux', platform_system='Linux', platform_machine='aarch64'),
    ('macos', 'arm64'): dict(os_name='posix', sys_platform='darwin', platform_system='Darwin', platform_machine='arm64'),
}
PAYLOAD_FIELDS = {'schema', 'layout', 'release', 'pins', 'vendor', 'knowledge_skills', 'wheel', 'files', 'rows', 'baseline_sha256'}
REPORT_FIELDS = {'binding', 'row', 'host', 'installed', 'assets', 'baseline_sha256', 'checks', 'capabilities', 'launch'}
LAUNCH_FIELDS = {'server_id', 'declared_args', 'observed_argv', 'python', 'plugin_root', 'entry_realpath',
                 'entry_sha256', 'cwd', 'project_cwd', 'env_keys'}
PROMOTION_FIELDS = {'schema', 'audience', 'binding', 'reports', 'baseline_sha256', 'sequence', 'withdrawn_sequences', 'notes_url'}
FORBIDDEN_ENV = re.compile(r'PYTHONPATH|PYTHONHOME|PYTHONUSERBASE|PYTHONSTARTUP|VIRTUAL_ENV|CONDA_PREFIX|(UV|PIP)_.*')
META_LIMIT = 1 << 20


def gate(ok, reason):
    if not ok:
        raise ValueError(reason)


def bad(reason):
    raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            bad('duplicate key')
        return result
    return json.loads(raw, object_pairs_hook=unique)


def hexid(value, n=64):
    return type(value) is str and re.fullmatch(f'[0-9a-f]{{{n}}}', value) is not None


def canon(name):
    return re.sub(r'[-_.]+', '-', name).lower()


# ---- Strict grammar subset (fail closed) ----
# Accepted forms cover the real kapa-mcp dependency sets; anything else is rejected, never guessed.
#   version     N(.N)*[(a|b|rc)N][.postN][.devN]   -- no epoch '!', no local '+', lower case only
#   specifier   OP VERSION | (==|!=) N(.N)*.*      -- OP in == != < <= > >=; no ~= or ===
#   Requires-Python  same, but versions are N.N or N.N.N only
#   Requires-Dist    NAME [ '[' NAME, ... ']' ] [ SPECS | '(' SPECS ')' ] [ ';' MARKER ]  -- no URLs
#   marker      atom (and|or atom)* with parentheses; atom = VARIABLE OP 'literal' (variable on the left)
#               python_version (N.N) / python_full_version (N.N or N.N.N, no leading zeros): == != < <= > >=
#               sys_platform, platform_system, platform_python_implementation, implementation_name: == !=
#               extra: == only; no 'in', 'not in', '~=', '===', other variables or unquoted values
VERSION = re.compile(r'(\d+(?:\.\d+)*)(?:(a|b|rc)(\d+))?(?:\.post(\d+))?(?:\.dev(\d+))?', re.ASCII)
PY_LITERAL = re.compile(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*))?', re.ASCII)   # no leading zeros
NAME = r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?'
OPS = ('==', '!=', '<=', '>=', '<', '>')
MARKER_VARS = {'python_version': 'version', 'python_full_version': 'version', 'sys_platform': 'string',
               'platform_system': 'string', 'platform_python_implementation': 'string',
               'implementation_name': 'string', 'extra': 'extra'}
INF = float('inf')
MAX_TEXT = 1000


def plain(text, reason):
    """Grammar input: printable ASCII plus space/tab only (no folded lines, \\r, \\x0b, \\x0c or unicode spaces)."""
    if type(text) is not str or len(text) > MAX_TEXT or re.search(r'[^\t\x20-\x7e]', text):
        bad(reason)
    return text


def version(text):
    m = VERSION.fullmatch(text) if type(text) is str else None
    if m is None:
        bad('unsupported version')
    rel = [int(x) for x in m[1].split('.')]
    while len(rel) > 1 and rel[-1] == 0:
        rel.pop()
    pre = (('a', 'b', 'rc').index(m[2]), int(m[3])) if m[2] else None
    post, dev = m[4], m[5]
    prekey = pre or ((-INF,) if dev is not None and post is None else (INF,))
    return (tuple(rel), prekey, (-INF,) if post is None else (int(post),), (INF,) if dev is None else (int(dev),))


def release(text):
    return [int(x) for x in VERSION.fullmatch(text)[1].split('.')]


def specifiers(text, python=False):
    """Parse a specifier set into ((op, target, wildcard), ...); reject anything outside the subset."""
    plain(text, 'unsupported specifier')
    if not text.strip(' \t'):
        return ()
    out = []
    for clause in text.split(','):
        m = re.fullmatch(r'[ \t]*(==|!=|<=|>=|<|>)[ \t]*([0-9][0-9a-z.]*?)(\.\*)?[ \t]*', clause, re.ASCII)
        if m is None or (m[3] and m[1] not in ('==', '!=')):
            bad('unsupported specifier')
        literal = PY_LITERAL if python else (re.compile(r'\d+(?:\.\d+)*') if m[3] else VERSION)
        if literal.fullmatch(m[2]) is None:
            bad('unsupported specifier')
        out.append((m[1], m[2], bool(m[3])))
    return tuple(out)


def satisfies(candidate, spec):
    """True if version text satisfies a specifier set (text or parsed clauses; '' = any)."""
    v = version(candidate)
    for op, target, wildcard in (specifiers(spec) if type(spec) is str else spec):
        if wildcard:
            prefix = release(target)
            ok = (release(candidate) + [0] * len(prefix))[:len(prefix)] == prefix
            ok = ok if op == '==' else not ok
        else:
            t = version(target)
            ok = {'==': v == t, '!=': v != t, '<=': v <= t, '>=': v >= t, '<': v < t, '>': v > t}[op]
            # Exclusive ordering. packaging 26 excludes, for <V (V final), pre-releases at or above V.dev0
            # and, for >V (V not a post-release), post-releases whose base is V; packaging <=25 compares
            # base versions instead. Where the two rules differ the result depends on pip's version: reject.
            if ok and op == '<' and (t[1], t[3]) == ((INF,), (INF,)) and (v[1], v[3]) != ((INF,), (INF,)):
                new, old = v >= version(target + '.dev0'), v[0] == t[0]
                if new != old:
                    bad('unsupported specifier')
                ok = not new
            if ok and op == '>' and t[2] == (-INF,) and v[2] != (-INF,):
                new, old = (v[0], v[1], (-INF,), (INF,)) == t, v[0] == t[0]
                if new != old:
                    bad('unsupported specifier')
                ok = not new
        if not ok:
            return False
    return True


def parse_marker(text):
    """Marker text -> AST ('or'|'and', [nodes]) or ('cmp', variable, op, literal). Syntax only."""
    plain(text, 'unsupported marker')
    tokens = re.findall(r"""[ \t]*(\(|\)|==|!=|<=|>=|<|>|'[^'"]*'|"[^'"]*"|[A-Za-z_][A-Za-z0-9_]*|[^ \t])""", text)
    if re.sub(r'[ \t]+', '', ''.join(tokens)) != re.sub(r'[ \t]+', '', text) or not tokens:
        bad('unsupported marker')
    tokens.append(None)
    at = [0]

    def take():
        if at[0] >= len(tokens) - 1:
            bad('unsupported marker')
        at[0] += 1
        return tokens[at[0] - 1]

    def atom(depth):
        if tokens[at[0]] == '(':
            take()
            node = expr(depth + 1)
            if take() != ')':
                bad('unsupported marker')
            return node
        var, op, lit = take(), take(), take()
        kind = MARKER_VARS.get(var)
        if kind is None or op not in OPS or not lit or lit[0] not in '\'"':
            bad('unsupported marker')
        lit = lit[1:-1]
        ok = {'version': PY_LITERAL.fullmatch(lit) and (var == 'python_full_version' or lit.count('.') == 1),
              'string': op in ('==', '!=') and re.fullmatch(r'[A-Za-z0-9_.-]+', lit),
              'extra': op == '==' and re.fullmatch(NAME, lit)}[kind]
        if not ok:
            bad('unsupported marker')
        return ('cmp', var, op, lit)

    def chain(word, sub, depth):
        nodes = [sub(depth)]
        while tokens[at[0]] == word:
            take()
            nodes.append(sub(depth))
        return nodes[0] if len(nodes) == 1 else (word, nodes)

    def expr(depth):
        if depth > 8:
            bad('unsupported marker')
        return chain('or', lambda d: chain('and', atom, d), depth)

    node = expr(0)
    if tokens[at[0]] is not None:
        bad('unsupported marker')
    return node


def evaluate(node, env):
    if node[0] == 'or':
        return any(evaluate(n, env) for n in node[1])
    if node[0] == 'and':
        return all(evaluate(n, env) for n in node[1])
    _, var, op, lit = node
    if MARKER_VARS[var] == 'version':
        return satisfies(env[var], ((op, lit, False),))
    if var == 'extra':
        return canon(env[var]) == canon(lit)
    return (env[var] == lit) == (op == '==')


def requirement(text):
    """Requires-Dist line -> (name, extras, specifier clauses, marker AST or None). Strict syntax only."""
    plain(text, 'unsupported requirement')
    w = r'[ \t]*'
    m = re.fullmatch(rf'{w}({NAME}){w}(?:\[{w}((?:{NAME})(?:{w},{w}{NAME})*)?{w}\])?{w}(\([^()]*\)|[^;()\[\]]*?){w}(?:;(.*))?',
                     text, re.ASCII)
    if m is None or (m[4] is not None and not m[4].strip(' \t')):
        bad('unsupported requirement')
    spec = m[3][1:-1] if m[3].startswith('(') else m[3]
    extras = frozenset(canon(e.strip(' \t')) for e in (m[2] or '').split(',') if e.strip(' \t'))
    return canon(m[1]), extras, specifiers(spec), (parse_marker(m[4]) if m[4] is not None else None)


def patch_levels(literals, host):
    """Integer patch levels deciding every comparison against the given python literals for X.Y.p hosts.

    A comparison against X.Y.k can only change value at k, so 0, k-1, k, k+1 for every such k
    and max(k)+1 cover all regions (literals are N.N or N.N.N by grammar).
    """
    minor = tuple(int(x) for x in host['python'].split('.'))
    levels = {0}
    for literal in literals:
        parts = tuple(int(x) for x in literal.split('.'))
        if parts[:2] == minor and len(parts) > 2:
            levels |= {max(parts[2] - 1, 0), parts[2], parts[2] + 1}
    return sorted(levels | {max(levels) + 1})


def marker_literals(node):
    if node[0] in ('or', 'and'):
        return [x for n in node[1] for x in marker_literals(n)]
    return [node[3]] if node[1] == 'python_full_version' else []


def environments(host, extra='', levels=(0,)):
    """Marker environments for each sampled patch level; decisions must agree."""
    plat = HOSTS[(host['os'], host['arch'])]
    base = dict(sys_platform=plat['sys_platform'], platform_system=plat['platform_system'], python_version=host['python'],
                extra=extra, implementation_name='cpython', platform_python_implementation='CPython')
    return [dict(base, python_full_version=f"{host['python']}.{p}") for p in levels]


def applies(node, host, extras):
    if node is None:
        return True
    result = False
    levels = patch_levels(marker_literals(node), host)
    for extra in sorted(set(extras) | {''}):   # each requested extra is decided separately
        decisions = {evaluate(node, env) for env in environments(host, extra, levels)}
        if len(decisions) != 1:
            bad('undecidable marker')   # differs within the supported patch range
        result = result or True in decisions
    return result


def python_ok(spec, host):
    """Requires-Python holds for every X.Y.p host (decided at the boundary patch levels)."""
    clauses = specifiers(spec, python=True)
    return all(satisfies(f"{host['python']}.{p}", clauses) for p in patch_levels([t for _, t, _ in clauses], host))


# ---- wheel tags ----
def wheel_name(name):
    m = re.fullmatch(r'([A-Za-z0-9](?:[A-Za-z0-9._]*[A-Za-z0-9])?)-([^-]+)(?:-\d[^-]*)?-([^-]+)-([^-]+)-([^-]+)\.whl', name)
    if m is None:
        bad('unsupported wheel name')
    version(m[2])
    tags = {(i, a, p) for i in m[3].split('.') for a in m[4].split('.') for p in m[5].split('.')}
    return canon(m[1]), m[2], tags


def platforms(host):
    """Platform tags in packaging.tags order for the row host (pip's own tag source).

    windows/x86_64: _generic_platforms. linux: _manylinux.platform_tags for a glibc
    LINUX_GLIBC host down to the per-arch floor (2.5 on x86_64, 2.17 elsewhere) with the
    legacy aliases packaging emits at those versions, then linux_<arch> (no musl).
    macos/arm64: mac_platforms(MACOS, 'arm64').
    """
    arch = host['arch']
    if host['os'] == 'windows':
        return ['win_amd64']
    if host['os'] == 'linux':
        floor = 5 if arch == 'x86_64' else 17
        out = []
        for minor in range(LINUX_GLIBC[1], floor - 1, -1):
            out.append(f'manylinux_{LINUX_GLIBC[0]}_{minor}_{arch}')
            if (LINUX_GLIBC[0], minor) in LEGACY_MANYLINUX:
                out.append(f'{LEGACY_MANYLINUX[(LINUX_GLIBC[0], minor)]}_{arch}')
        return out + [f'linux_{arch}']
    return macos_tags(MACOS)


def macos_tags(version):
    """arm64 tags of packaging.tags.mac_platforms for a macOS >= 11 host.

    From 11 on only X_0 deployment targets exist per major release (down to 11_0) in native
    arm64 or universal2; targets 10_16..10_4 exist only as universal2 (their x86_64 half).
    """
    tags = [f'macosx_{major}_0_{fmt}' for major in range(version[0], 10, -1) for fmt in ('arm64', 'universal2')]
    return tags + [f'macosx_10_{minor}_universal2' for minor in range(16, 3, -1)]


def accepted_tags(host):
    """Exact set of packaging.tags.cpython_tags + compatible_tags for CPython X.Y on the row host."""
    minor = int(host['python'].split('.')[1])
    cp, plats = f'cp3{minor}', platforms(host)
    tags = {(cp, abi, p) for abi in (cp, 'abi3', 'none') for p in plats}
    tags |= {(f'cp3{m}', 'abi3', p) for m in range(minor - 1, 1, -1) for p in plats}
    pys = [f'py3{minor}', 'py3'] + [f'py3{m}' for m in range(minor - 1, -1, -1)]
    tags |= {(py, 'none', p) for py in pys for p in plats + ['any']}
    return frozenset(tags | {(cp, 'none', 'any')})


# ---- payload ----
def validate(raw):
    p = decode(raw)
    gate(type(p) is dict and type(p.get('schema')) is int and p['schema'] == SCHEMA, 'unsupported schema')
    gate(set(p) == PAYLOAD_FIELDS, 'payload fields')
    r, pins, files, rows = p['release'], p['pins'], p['files'], p['rows']
    gate(p['layout'] == LAYOUT and type(pins) is dict and sorted(pins) == list(REPOS), 'source layout')
    gate(type(r) is dict and set(r) == {'repo', 'tag', 'commit'} and r['repo'] == 'kapanet-dev/kapa_mcp' and
         re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', r['tag']) is not None and hexid(r['commit'], 40), 'release identity')
    gate(all(hexid(v, 40) for v in pins.values()) and pins['kapa_skills'] == p['knowledge_skills'] == p['vendor'], 'source pins')
    gate(p['baseline_sha256'] is None or hexid(p['baseline_sha256']), 'baseline')
    gate(p['wheel'] == f"kapa_mcp-{r['tag'][1:]}-py3-none-any.whl", 'app wheel')
    gate(type(files) is dict and all(
        re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*', n) and type(f) is dict and set(f) == {'size', 'sha256', 'url'} and
        type(f['size']) is int and f['size'] > 0 and hexid(f['sha256']) and
        f['url'] == f"https://github.com/{r['repo']}/releases/download/{r['tag']}/B-{n}" for n, f in files.items()), 'asset metadata')
    gate(type(rows) is dict and rows, 'empty rows')
    used = set()
    common = {p['wheel'], *(n + '.bundle' for n in REPOS)}
    for row, entry in sorted(rows.items()):
        host = entry.get('host') if type(entry) is dict else None
        gate(re.fullmatch(r'[a-z0-9.-]+', row) is not None and type(entry) is dict and set(entry) == {'host', 'files'} and type(host) is dict and
             set(host) == {'os', 'arch', 'client', 'client_version', 'python'} and
             all(type(x) is str and x.strip() for x in host.values()), 'row fields')
        gate((host['os'], host['arch']) in HOSTS and host['python'] == PYTHON and host['client'] == CLIENT, 'unsupported host')
        names = entry['files']
        gate(type(names) is list and names == sorted(set(names)) and common <= set(names) <= set(files) and
             all(n.endswith('.whl') for n in set(names) - common), 'row closure')
        parsed = [wheel_name(n) for n in names if n.endswith('.whl')]
        gate(len({d for d, _, _ in parsed}) == len(parsed), 'duplicate distribution')
        gate(all(tags & accepted_tags(host) for _, _, tags in parsed), 'wheel platform')   # pip: any expanded tag
        used.update(names)
    gate(used == set(files), 'orphan file')
    return p


def file_digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def wheel_metadata(path):
    with zipfile.ZipFile(path) as z:
        roots = {i.filename.split('/', 1)[0] for i in z.infolist()}
        info = [d for d in roots if d.endswith('.dist-info')]
        if len(info) != 1:
            bad('unsupported wheel layout')
        out = [info[0][:-len('.dist-info')]]
        for member in ('METADATA', 'WHEEL'):
            entry = z.getinfo(f'{info[0]}/{member}')
            if entry.file_size > META_LIMIT:
                bad('unsupported wheel layout')
            out.append(HeaderParser().parsestr(z.read(entry).decode('utf-8')))  # str values only
    return out


def bundle_head(path):
    with path.open('rb') as stream:
        head = stream.read(1 << 16)
    lines = head.split(b'\n')
    if lines[0] not in (b'# v2 git bundle', b'# v3 git bundle') or b'' not in lines[1:]:
        bad('unsupported bundle')
    body = [x.decode('ascii', 'replace') for x in lines[1:lines.index(b'', 1)]]
    caps = [x for x in body if x.startswith('@')]
    return caps, [x for x in body if not x.startswith('@')]


def verify_assets(raw, assets):
    """Bytes, bundle heads and per-row transitive wheel closure from real files (not producer claims)."""
    p = validate(raw)
    root = Path(assets)
    for name, info in sorted(p['files'].items()):
        path = root / name
        gate(not path.is_symlink() and path.is_file() and path.stat().st_size == info['size'] and
             file_digest(path) == info['sha256'], 'asset bytes')
    for repo in REPOS:
        caps, refs = bundle_head(root / (repo + '.bundle'))
        gate(caps in ([], ['@object-format=sha1']) and refs == [f"{p['pins'][repo]} refs/heads/snapshot"], 'bundle head')
    for row, entry in sorted(p['rows'].items()):
        host = entry['host']
        dists = {}
        for name in (n for n in entry['files'] if n.endswith('.whl')):
            dist, ver, tags = wheel_name(name)
            info, meta, wheel = wheel_metadata(root / name)
            info_name, _, info_ver = info.rpartition('-')
            gate(canon(info_name) == dist and VERSION.fullmatch(info_ver) is not None and version(info_ver) == version(ver) and
                 canon(meta.get('Name', '')) == dist and meta.get('Version') == ver and
                 {tuple(t.split('-')) for t in wheel.get_all('Tag') or []} == tags and
                 len(wheel.get_all('Wheel-Version') or []) == 1 and
                 re.fullmatch(r'1\.[0-9]+', wheel['Wheel-Version'].strip(), re.ASCII) is not None, 'wheel metadata')
            needs = meta.get_all('Requires-Python') or ['']
            if len(needs) != 1:
                bad('unsupported specifier')
            gate(python_ok(needs[0], host), 'requires python')
            # Every Requires-Dist line is parsed strictly before any marker is evaluated.
            dists[dist] = (ver, [requirement(line) for line in meta.get_all('Requires-Dist') or []])
        reached, todo = {}, [(APP, frozenset())]
        while todo:
            dist, extras = todo.pop()
            if extras <= reached.get(dist, frozenset()) and dist in reached:
                continue
            reached[dist] = reached.get(dist, frozenset()) | extras
            for name, want, spec, mark in dists[dist][1]:
                if applies(mark, host, set(reached[dist])):
                    gate(name in dists and satisfies(dists[name][0], spec), 'missing dependency')
                    todo.append((name, frozenset(want)))
        gate(set(reached) == set(dists), 'unrequired wheel')
    return p


def binding(payload, candidate, package_sha256, assets):
    p = verify_assets(payload, assets)
    gate(type(candidate) is dict and all(candidate.get(k) == p['release'][k] for k in p['release']) and
         hexid(candidate.get('artifact_sha256')) and type(candidate.get('artifact_id')) is int and
         candidate['artifact_id'] > 0 and hexid(package_sha256), 'candidate identity')
    return dict(candidate=candidate, payload_sha256=sha(payload), package_sha256=package_sha256,
                rows={k: sha(encode(v)) for k, v in sorted(p['rows'].items())})


# ---- U4 approval: single use ----
class DirectoryLedger:
    """Durable claim store. Must live outside every trial/candidate directory and outlive the attempt."""

    def __init__(self, root):
        self.root = Path(root)
        if self.root.is_symlink() or not self.root.is_dir():
            bad('ledger unavailable')

    def claim(self, key, record):
        path = self.root / key
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
        except FileExistsError:
            return False
        try:
            os.write(fd, record)
            os.fsync(fd)
        finally:
            os.close(fd)
        if hasattr(os, 'O_DIRECTORY'):
            d = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        return True


def consume_trial(raw, protected_digest, bound, run, attempt, now, ledger):
    """Authorize one U4 rehearsal. The claim is recorded before any trial runs and is never released."""
    a = decode(raw)
    gate(sha(raw) == protected_digest, 'staging authorization digest')
    gate(type(a) is dict and set(a) == {'schema', 'audience', 'binding', 'run', 'attempt', 'expires'} and
         a['audience'] == 'kapa-u4' and a['schema'] == SCHEMA and a['binding'] == bound, 'staging scope')
    gate(type(run) is int and type(attempt) is int and run > 0 and attempt > 0 and
         (a['run'], a['attempt']) == (run, attempt) and type(a['expires']) is int and type(now) is int and
         now < a['expires'], 'expired or wrong rehearsal')
    gate(ledger.claim(f'u4-{run}-{attempt}', encode(dict(approval_sha256=sha(raw), run=run, attempt=attempt, at=now))) is True,
         'approval already used')


# ---- reports, promotion, production ----
def contained(path, root, windows):
    mod = ntpath if windows else posixpath
    path, root = (mod.normcase(mod.normpath(x)) for x in (path, root))
    return path != root and path.startswith(root.rstrip(mod.sep) + mod.sep)


def check_launch(launch, host):
    win = host['os'] == 'windows'
    mod = ntpath if win else posixpath
    gate(type(launch) is dict and set(launch) == LAUNCH_FIELDS and launch['server_id'] == SERVER_ID and
         all(type(launch[k]) is str and mod.isabs(launch[k]) for k in ('python', 'plugin_root', 'entry_realpath', 'cwd', 'project_cwd')) and
         type(launch['declared_args']) is list and type(launch['observed_argv']) is list and hexid(launch['entry_sha256']) and
         type(launch['env_keys']) is list and all(type(x) is str for x in launch['declared_args'] + launch['observed_argv'] + launch['env_keys']),
         'launch fields')
    args = launch['declared_args']
    gate(args.count(ENTRY) == 1 and args[:args.index(ENTRY)] == ['-I', '-B'] and
         sum(ROOT_TOKEN in x for x in args) == 1, 'plugin root argv')
    root = launch['plugin_root']
    expected = [launch['python']] + [x.replace(ROOT_TOKEN, root) for x in args]
    observed = launch['observed_argv']
    # Only the interpreter and the entry script are paths; flags and other arguments compare exactly.
    gate(len(observed) == len(expected) and all('${' not in x for x in observed) and
         all(mod.normcase(mod.normpath(observed[i])) == mod.normcase(mod.normpath(expected[i])) for i in (0, 3)) and
         all(o == e for i, (o, e) in enumerate(zip(observed, expected)) if i not in (0, 3)),
         'host substitution')
    gate(contained(launch['entry_realpath'], root, win) and
         mod.normcase(mod.normpath(launch['entry_realpath'])) == mod.normcase(mod.normpath(expected[3])), 'contained bootstrap')
    gate(mod.normcase(mod.normpath(launch['cwd'])) != mod.normcase(mod.normpath(launch['project_cwd'])) and
         not contained(launch['cwd'], launch['project_cwd'], win) and
         not contained(launch['python'], launch['project_cwd'], win) and
         'KAPA_TRANSPORT' in launch['env_keys'] and not any(FORBIDDEN_ENV.fullmatch(k.upper()) for k in launch['env_keys']),
         'isolated launch')


def verify_reports(payload, bound, reports, expected, stable):
    """stable: protected digest of the current production record (stable.lock), or None only before the first set."""
    p = validate(payload)
    gate(bound['payload_sha256'] == sha(payload) and bound['rows'] == {k: sha(encode(v)) for k, v in p['rows'].items()} and
         set(reports) == set(expected) == set(p['rows']), 'required reports')
    # The candidate's baseline claim must equal protected state; a stable set makes rollback mandatory.
    gate(p['baseline_sha256'] == stable, 'protected baseline')
    checks = set(BASE_CHECKS) | ({'rollback'} if stable is not None else set())
    entries = set()
    for row, raw in sorted(reports.items()):
        e = decode(raw)
        spec = p['rows'][row]
        gate(sha(raw) == expected[row] and type(e) is dict and set(e) == REPORT_FIELDS and e['binding'] == bound and
             e['row'] == row and e['host'] == spec['host'], 'report provenance')
        gate(e['installed'] == p['pins'] and e['assets'] == {n: p['files'][n]['sha256'] for n in spec['files']} and
             e['baseline_sha256'] == p['baseline_sha256'], 'observed closure')
        gate(type(e['checks']) is dict and set(e['checks']) == checks and all(v is True for v in e['checks'].values()) and
             type(e['capabilities']) is list and set(CAPABILITIES) <= set(e['capabilities']), 'host evidence')
        check_launch(e['launch'], spec['host'])
        entries.add(e['launch']['entry_sha256'])
    gate(len(entries) == 1, 'package entry')
    return dict(schema=SCHEMA, audience='kapa-production', binding=bound, reports=expected, baseline_sha256=stable)


def release_order(record):
    return tuple(int(x) for x in record['binding']['candidate']['tag'][1:].split('.'))


def publication(result, sequence, withdrawn, stable_record):
    """stable_record: protected bytes of the current production record (the stable.lock target), or None only
    before the first set. Its SHA-256 is the digest given to verify_reports. The new set lies strictly above the
    record's sequence (high-water), keeps every earlier withdrawal, and a rollback to an earlier release
    withdraws the stable set it replaces."""
    gate(type(sequence) is int and sequence > 0 and type(withdrawn) is list and
         all(type(i) is int and 0 < i < sequence for i in withdrawn) and withdrawn == sorted(set(withdrawn)), 'promotion sequence')
    if stable_record is not None and type(stable_record) is not bytes:
        bad('promotion baseline')
    stable = None if stable_record is None else sha(stable_record)
    prev = None if stable_record is None else decode(stable_record)
    gate(result.get('baseline_sha256', 0) == stable and (stable is not None) == (sequence > 1) and
         (prev is None or (type(prev) is dict and set(prev) == PROMOTION_FIELDS and encode(prev) == stable_record and
                           prev['audience'] == 'kapa-production' and prev['schema'] == SCHEMA and
                           type(prev['sequence']) is int and prev['sequence'] > 0 and
                           type(prev['withdrawn_sequences']) is list and all(type(i) is int for i in prev['withdrawn_sequences']) and
                           type(prev['binding']) is dict and type(prev['binding'].get('candidate')) is dict and
                           type(prev['binding']['candidate'].get('tag')) is str and
                           re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', prev['binding']['candidate']['tag']) is not None)),
         'promotion baseline')
    gate(prev is None or sequence > prev['sequence'], 'sequence high-water')
    gate(prev is None or set(prev['withdrawn_sequences']) <= set(withdrawn), 'withdrawal monotone')
    gate(prev is None or release_order(result) >= release_order(prev) or prev['sequence'] in withdrawn, 'rollback withdrawal')
    return dict(result, sequence=sequence, withdrawn_sequences=withdrawn,
                notes_url=f'https://kapanet-dev.github.io/updates/sets/{sequence}/')


def serve(record, stable_digest, bound, row):
    """Production launch predicate. No U4 approval, environment override or fallback slot."""
    p = decode(record)
    gate(type(p) is dict and set(p) == PROMOTION_FIELDS and stable_digest == sha(record) and
         p['audience'] == 'kapa-production' and p['schema'] == SCHEMA and type(p['sequence']) is int and
         p['sequence'] > 0 and type(p['withdrawn_sequences']) is list and
         all(type(i) is int and 0 < i < p['sequence'] for i in p['withdrawn_sequences']) and
         p['binding'] == bound and row in bound['rows'] and set(p['reports']) == set(bound['rows']),
         'setup_required')


def verifier_sha256():
    return file_digest(Path(__file__))


if __name__ == '__main__':
    import argparse
    import sys
    ap = argparse.ArgumentParser(description='Verify an update-sync v2 payload against staged files (offline).')
    ap.add_argument('payload', type=Path)
    ap.add_argument('assets', type=Path)
    a = ap.parse_args()
    try:
        raw = a.payload.read_bytes()
        p = verify_assets(raw, a.assets)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        print(json.dumps({'ok': False, 'reason': str(error)}))
        sys.exit(1)
    print(json.dumps({'ok': True, 'payload_sha256': sha(raw), 'verifier_sha256': verifier_sha256(),
                      'rows': {k: sha(encode(v)) for k, v in sorted(p['rows'].items())}}, sort_keys=True))
