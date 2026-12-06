# SPDX-License-Identifier: AGPL-3.0-only
"""MCPB entry point: always use local stdio, even with an inherited HTTP setting."""

import os

from kapa_mcp.__main__ import main

if __name__ == "__main__":
    os.environ["KAPA_TRANSPORT"] = "stdio"
    raise SystemExit(main())
