# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from test_promotion import candidate, invoke, pc
from marketplace_stage import v2
from u4_trial import rehearse


def objects(api,a):
    with ZipFile(io.BytesIO(api.archives[5])) as z:payload=z.read('payload.v2.json')
    with ZipFile(io.BytesIO(api.archives[6])) as z:reports=v2.decode(z.read('evidence.json'))['reports']
    return payload,reports


def test_separate_u4_authority_and_stableless_trial(candidate):
    api,a=candidate;payload,reports=objects(api,a);package=b'package';bound=v2.binding(payload,a['candidate'],v2.sha(package))
    grant=v2.encode(dict(schema=2,audience='kapa-u4',binding=bound,run=20,attempt=1,expires=100))
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:z.writestr('authorization.json',grant)
    issuer=api.artifact(7,12,'.github/workflows/authorize-u4.yml','authorization',buf.getvalue())
    auth=dict(candidate=a['candidate'],issuer=issuer,authorization_sha256=v2.sha(grant))
    def trial(row,archive,installed,b):
        assert installed==package and b==bound and archive.is_file();return reports[row]
    d=api.tmp/'trial';d.mkdir(); assert rehearse(api,auth,20,1,d,package,trial,now=90)==reports
    assert not (d/'stable.lock').exists()
    with pytest.raises(ValueError,match='setup_required'):v2.serve(grant,v2.sha(grant),bound,'linux')
    d=api.tmp/'retry';d.mkdir()
    with pytest.raises(ValueError,match='staging scope'):rehearse(api,auth,20,1,d,b'substituted',trial,now=90)


@pytest.mark.parametrize('bad',['missing','row','candidate','assets','mixed-schema'])
def test_no_publication_after_substitution(candidate,bad):
    api,a=candidate;p,reports=objects(api,a)
    if bad=='missing':reports.pop('windows')
    if bad=='row':reports['windows']=reports['linux']
    if bad=='candidate':reports['linux']['binding']['candidate']['artifact_id']=777
    if bad=='assets':reports['linux']['assets']=reports['windows']['assets']
    if bad=='mixed-schema':a['payload_sha256']=v2.sha(v2.encode(dict(schema=1)))
    buf=io.BytesIO();raw=v2.encode(dict(reports=reports))
    with ZipFile(buf,'w') as z:z.writestr('evidence.json',raw)
    a['u4']=api.artifact(6,11,'.github/workflows/update-u4.yml','u4',buf.getvalue());a['evidence_sha256']=v2.sha(raw)
    a['report_digests']={k:v2.sha(v2.encode(v)) for k,v in reports.items()}
    with pytest.raises(ValueError):invoke(api,a,'attach')
    assert not api.assets and not api.pypi


def test_vendored_hub_source_pin():
    # Exact bytes of the source-tested hub PR, not a reimplementation in this repo.
    assert v2.sha(Path(v2.__file__).read_bytes())=='7804b21a0ee8f118944b396393cf5765d73637a8cece733f85f0290d073e8a46'


def test_promotion_and_production_serve(candidate):
    api,a=candidate;invoke(api,a,'attach');raw=api.assets['promotion.v2.json'];p,_=objects(api,a)
    bound=v2.binding(p,a['candidate'],a['package_sha256'])
    v2.serve(raw,v2.sha(raw),bound,'linux')
    with pytest.raises(ValueError,match='setup_required'):v2.serve(raw,'0'*64,bound,'linux')
