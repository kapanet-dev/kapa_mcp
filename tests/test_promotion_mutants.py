# SPDX-License-Identifier: AGPL-3.0-only
"""Run malformed release transactions against both real code and single-gate mutants."""

import ast
import inspect
from pathlib import Path

import pytest

from test_promotion import candidate as _candidate, invoke, pc  # noqa: F401 - register candidate fixture


# Each named gate must independently stop this transaction. Mutations are compiled
# only in memory and are never configurable in the production implementation.
CASES = {
    "unsuccessful or unexpected attempt": lambda api, a: api.responses[
        "actions/runs/11/attempts/1"
    ].update(conclusion="cancelled"),
    "unowned artifact": lambda api, a: api.responses["actions/artifacts/5"][
        "workflow_run"
    ].update(id=11),
    "tag target": lambda api, a: api.responses["commits/v0.3.0"].update(sha="c" * 40),
    "U4 evidence digest": lambda api, a: a.update(evidence_sha256="0" * 64),
    "unverified U4 closure": lambda api, a: a.update(required_rows={"other": "0" * 64}),
    "release identity": lambda api, a: api.release.update(tag_name="v0.3.1"),
    "immutable release required": lambda api, a: api.release.update(immutable=False),
    "release asset digest": lambda api, a: api.release["assets"][0].update(
        digest="sha256:" + "0" * 64
    ),
}


def compile_mutant(label):
    tree = ast.parse(inspect.getsource(pc))
    replaced = []

    class Remove(ast.NodeTransformer):
        def visit_Call(self, n):
            if (
                (
                    (isinstance(n.func, ast.Name) and n.func.id == "need")
                    or (isinstance(n.func, ast.Attribute) and n.func.attr == "gate")
                )
                and isinstance(n.args[1], ast.Constant)
                and n.args[1].value == label
            ):
                replaced.append(n.lineno)
                return ast.copy_location(ast.Constant(None), n)
            return self.generic_visit(n)

    Remove().visit(tree)
    assert len(replaced) == 1
    ns = {"__name__": "_mutant", "__file__": str(Path(pc.__file__).resolve())}
    exec(compile(tree, "<release-gate-mutant>", "exec"), ns)
    assert ns["V2_PUBLICATION"] is True  # the switch as committed, not an override
    return ns["promote"]


@pytest.mark.parametrize("label", CASES)
def test_no_publication_gate_survivors(candidate, label):
    api, a = candidate
    invoke(api, a, "attach")
    api.release.update(draft=False, immutable=True)
    CASES[label](api, a)
    with pytest.raises(ValueError, match=label):
        invoke(api, a, "publish")
    assert not api.pypi
    mutant = compile_mutant(label)
    dest = api.tmp / "mutant"
    dest.mkdir()
    mutant(api, api, a, dest, "v0.3.0", "publish")
    assert len(api.pypi) == 1, f"mutation survived: {label}"
