# SPDX-License-Identifier: AGPL-3.0-only
"""Offline marketplace v2. Receipts and expected digests come from independent protected inputs."""
import hashlib
import json
import re

REPOS = {'kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge'}
CHECKS = {'install','update','verify','rollback','interrupted_recovery','contained_bootstrap'}


def gate(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        gate(len(result) == len(pairs), 'duplicate key')
        return result
    return json.loads(raw, object_pairs_hook=unique)


def hexid(value, n=64):
    return isinstance(value,str) and re.fullmatch(f'[0-9a-f]{{{n}}}', value) is not None


def validate(raw):
    p = decode(raw)
    gate(set(p)=={'schema','release','pins','vendor','knowledge_skills','wheel','files','rows','baseline_sha256'} and type(p['schema']) is int and p['schema']==2,'marketplace schema')
    r=p['release']; pins=p['pins']; files=p['files']; rows=p['rows']
    gate(set(r)=={'repo','tag','commit'} and r['repo']=='kapanet-dev/kapa_mcp' and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',r['tag']) and hexid(r['commit'],40),'release identity')
    gate(set(pins)==REPOS and all(hexid(v,40) for v in pins.values()) and pins['kapa_skills']==p['knowledge_skills']==p['vendor'] and hexid(p['baseline_sha256']),'source pins')
    gate(p['wheel']==f"kapa_mcp-{r['tag'][1:]}-py3-none-any.whl",'app wheel')
    for n,f in files.items():
        gate(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*',n) and set(f)=={'size','sha256','url'} and type(f['size']) is int and f['size']>0 and hexid(f['sha256']) and f['url']==f"https://github.com/{r['repo']}/releases/download/{r['tag']}/B-{n}",'asset metadata')
    used=set(); common={p['wheel'],*(n+'.bundle' for n in REPOS)}
    gate(type(rows) is dict and rows,'empty rows')
    for row, entry in rows.items():
        host=entry['host']; names=entry['files']
        gate(re.fullmatch(r'[a-z0-9.-]+',row) and set(entry)=={'host','files'} and set(host)=={'os','arch','client','client_version','python'} and all(type(x) is str and x.strip() for x in host.values()) and host['client']=='claude-code','unsupported host')
        gate(type(names) is list and names==sorted(set(names)) and common < set(names) <= set(files) and all(n.endswith('.whl') for n in set(names)-common),'row closure')
        used.update(names)
    gate(used==set(files),'orphan file')
    return p


def binding(payload, candidate, package_sha256):
    p=validate(payload)
    gate(all(p['release'][k]==candidate[k] for k in p['release']) and hexid(candidate['artifact_sha256']) and type(candidate['artifact_id']) is int and candidate['artifact_id']>0 and hexid(package_sha256),'candidate identity')
    return dict(candidate=candidate,payload_sha256=sha(payload),package_sha256=package_sha256,
                rows={k:sha(encode(v)) for k,v in p['rows'].items()})


def authorize_trial(raw, protected_digest, bound, run, attempt, now):
    a=decode(raw)
    gate(sha(raw)==protected_digest,'staging authorization digest')
    gate(a['audience']=='kapa-u4' and a['schema']==2 and a['binding']==bound,'staging scope')
    gate((a['run'],a['attempt'])==(run,attempt) and type(a['expires']) is int and now<a['expires'],'expired or wrong rehearsal')


def verify_reports(payload, bound, reports, expected):
    p=validate(payload)
    gate(bound['payload_sha256']==sha(payload) and set(reports)==set(expected)==set(p['rows']),'required reports')
    for row,raw in reports.items():
        e=decode(raw); spec=p['rows'][row]
        gate(sha(raw)==expected[row] and e['binding']==bound and e['row']==row and e['host']==spec['host'],'report provenance')
        gate(e['installed']==p['pins'] and e['assets']=={n:p['files'][n]['sha256'] for n in spec['files']} and e['baseline_sha256']==p['baseline_sha256'],'observed closure')
        gate(set(e['checks'])==CHECKS and all(v is True for v in e['checks'].values()) and 'kapa_read_question' in e['capabilities'] and 'kapa_get_comparisons' in e['capabilities'],'host evidence')
    return dict(schema=2,audience='kapa-production',binding=bound,reports=expected)


def publication(result, sequence, withdrawn):
    gate(type(sequence) is int and sequence > 0 and type(withdrawn) is list and
         all(type(i) is int and 0 < i < sequence for i in withdrawn) and withdrawn==sorted(set(withdrawn)), 'promotion sequence')
    return dict(result, sequence=sequence, withdrawn_sequences=withdrawn,
                notes_url=f'https://kapanet-dev.github.io/updates/sets/{sequence}/')


def serve(record, stable_digest, bound, row):
    """Production launch predicate. No staging token, environment override or fallback slot."""
    p=decode(record)
    gate(stable_digest==sha(record) and p.get('audience')=='kapa-production' and p.get('schema')==2 and type(p.get('sequence')) is int and p['sequence']>0 and p.get('binding')==bound and row in bound['rows'] and set(p['reports'])==set(bound['rows']),'setup_required')
