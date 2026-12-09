# SPDX-License-Identifier: AGPL-3.0-only
"""U4 harness only, never imported by the production serve predicate. No stable.lock."""
import json
import time
from zipfile import ZipFile
from promote_candidate import artifact, candidate_identity
from marketplace_stage import v2
from stage_candidate import WF, check_identity, need


def rehearse(api, protected, run, attempt, directory, package, trial, now=None):
    """Protected environment supplies receipts/digest. Callback uses an isolated trial slot."""
    c=protected['candidate']; archive,r=artifact(api,c,WF,'candidate',directory)
    check_identity(c,candidate_identity(c,r),archive)
    auth,_=artifact(api,protected['issuer'],'.github/workflows/authorize-u4.yml','authorization',directory)
    with ZipFile(auth) as z:
        need(z.namelist()==['authorization.json'],'authorization artifact contents')
        grant=z.read('authorization.json')
    with ZipFile(archive) as z: payload=z.read('payload.v2.json')
    bound=v2.binding(payload,c,v2.sha(package))
    v2.authorize_trial(grant,protected['authorization_sha256'],bound,run,attempt,int(time.time()) if now is None else now)
    return {row:trial(row,archive,package,bound) for row in sorted(bound['rows'])}
