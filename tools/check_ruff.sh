#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
# The hub verifier is a byte-pinned copy (docs/RELEASING.md).
tracked() {
    git ls-files -z -- '*.py' '*.pyi' ':!tools/vendor/marketplace_v2.py'
}
for mode in check 'format --check'; do
    tracked | xargs -0 -r uvx ruff@0.14.10 $mode --isolated --target-version py312 --no-force-exclude --
done
