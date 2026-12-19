# SPDX-License-Identifier: AGPL-3.0-only
"""Probe the installed wheel through a real stdio client, not a source import."""

import asyncio
import json
import sys
from mcp import Client, StdioServerParameters


async def main():
    # Slot A also receives the configured baseline version.
    workspace, jobs, slot, *baseline = sys.argv[1:]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "kapa_mcp"],
        env={
            "KAPA_WORKSPACE": workspace,
            "KAPA_JOBS_DIR": jobs,
            "KAPA_TRANSPORT": "stdio",
        },
    )
    async with Client(params, mode="legacy", read_timeout_seconds=120) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        qid = "edu/1/civil_law/36/01"
        q = await client.call_tool("kapa_read_question", {"question_id": qid})
        if q.is_error or json.loads(q.content[0].text)["id"] != qid:
            raise ValueError("question probe failed")
        if slot == "A":
            if not names or [client.server_info.version] != baseline:
                raise ValueError("baseline identity")
        else:
            r = await client.call_tool("kapa_get_comparisons", {"task": "토지 보상"})
            d = json.loads(r.content[0].text)
            if (
                r.is_error
                or not d.get("comparisons")
                or not d.get("knowledge_join_allowed")
            ):
                raise ValueError("candidate approved bytes or pins do not agree")
        # The tool names the slot actually served (U4 host reports read this last line).
        print(json.dumps(sorted(names)))


if __name__ == "__main__":
    asyncio.run(main())
