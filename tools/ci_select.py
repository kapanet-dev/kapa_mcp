# SPDX-License-Identifier: AGPL-3.0-only
"""Select PR CI work; unresolved or unrecognized inputs run the full job."""

import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def pr_diff(env, root):
    """Return raw diff records for the exact tested PR merge, or None if uncertain."""
    if env.get("CI_EVENT") != "pull_request":
        return None
    base, head = (env.get(key, "") for key in ("CI_BASE", "CI_PR_HEAD"))
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, head)):
        return None

    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root)

    try:
        parents = (
            git("rev-list", "--parents", "-n", "1", "HEAD").decode("ascii").split()
        )
        if parents[1:] != [base, head]:
            return None
        raw = git(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--raw",
            "-z",
            base,
            "HEAD",
            "--",
        ).decode("utf-8")
        if not raw:
            return []
        if not raw.endswith("\0"):
            return None
        fields = raw[:-1].split("\0")
        return list(zip(fields[::2], fields[1::2], strict=True))
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError):
        return None


def docs_build(entries):
    # MkDocs has no repo hooks or source-code inputs. Keep unknown paths,
    # build configuration, requirements, docs and assets on the full path.
    if entries is not None and all(
        path.startswith(("src/", "tests/")) or re.fullmatch(r"changes/[^/]+\.md", path)
        for _, path in entries
    ):
        return "skip"
    return "full"


def pr_impact():
    entries = pr_diff(os.environ, ROOT)
    value = docs_build(entries)
    print(f"PR impact: docs_build={value}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"docs_build={value}", file=output)


if __name__ == "__main__":
    pr_impact()
