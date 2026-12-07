# SPDX-License-Identifier: AGPL-3.0-only
"""MCPB entry point: always use local stdio, even with an inherited HTTP setting."""

import os
from pathlib import Path
import sys

if __name__ == "__main__":
    # Isolated Python ignores PYTHONPATH; load only the bundle's reviewed source.
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from kapa_mcp.__main__ import main

    os.environ["KAPA_TRANSPORT"] = "stdio"
    raise SystemExit(main())
