# SPDX-License-Identifier: AGPL-3.0-only
"""Regression coverage for synthetic repository cleanup."""

from pathlib import Path
import stat
from unittest import mock

import pytest

from git_tempdir import GitTemporaryDirectory


def test_cleanup_removes_readonly_object():
    temp = GitTemporaryDirectory()
    root = Path(temp.name)
    obj = root / ".git" / "objects" / "ab" / "object"
    obj.parent.mkdir(parents=True)
    obj.write_bytes(b"object")
    obj.chmod(stat.S_IREAD)
    temp.cleanup()
    assert not root.exists()


def test_cleanup_retries_transient_windows_sharing_violation():
    temp = GitTemporaryDirectory()
    root = Path(temp.name)
    import git_tempdir

    real_rmtree = git_tempdir.shutil.rmtree
    error = PermissionError("sharing violation")
    error.winerror = 32
    with mock.patch.object(
        git_tempdir.shutil, "rmtree", side_effect=[error, None]
    ) as remove:
        with mock.patch.object(git_tempdir.time, "sleep"):
            temp.cleanup()
    assert remove.call_count == 2
    real_rmtree(root)


def test_cleanup_does_not_hide_unrelated_errors():
    temp = GitTemporaryDirectory()
    root = Path(temp.name)
    with mock.patch("git_tempdir.shutil.rmtree", side_effect=OSError("unexpected")):
        with pytest.raises(OSError, match="unexpected"):
            temp.cleanup()
    import shutil

    shutil.rmtree(root)
