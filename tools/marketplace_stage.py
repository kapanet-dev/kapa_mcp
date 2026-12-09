# SPDX-License-Identifier: AGPL-3.0-only
"""Build the pre-test payload from stage outputs; never include package or report digests."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'))
import marketplace_v2 as v2


def produce(locks, release, rows, knowledge_lock):
    b=locks['B']; raw=v2.encode(dict(schema=2,release=release,pins=b['pins'],wheel=b['wheel'],files=b['files'],rows=rows,
        knowledge_skills=knowledge_lock['commit'],vendor=knowledge_lock['vendor']['commit'],baseline_sha256=v2.sha(v2.encode(locks['A']))))
    v2.validate(raw)
    return raw


if __name__=='__main__':
    import argparse
    import subprocess
    ap=argparse.ArgumentParser();ap.add_argument('stage',type=Path);ap.add_argument('tag');ap.add_argument('commit');ap.add_argument('client_version');a=ap.parse_args()
    if not a.client_version.strip(): ap.error('required Claude Code version')
    locks=json.loads((a.stage/'closures.json').read_bytes());b=locks['B']; repo=a.stage.with_name(a.stage.name+'-build')/'B/kapa_knowledge'
    lock=json.loads(subprocess.check_output(['git','cat-file','blob',b['pins']['kapa_knowledge']+':deps.lock'],cwd=repo))['kapa_skills']
    row={'host':dict(os='linux',arch='x86_64',python='3.12',client='claude-code',client_version=a.client_version),'files':sorted(b['files'])}
    (a.stage/'payload.v2.json').write_bytes(produce(locks,dict(repo='kapanet-dev/kapa_mcp',tag=a.tag,commit=a.commit),{'linux-x86-64-claude':row},lock))
