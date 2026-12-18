# SPDX-License-Identifier: AGPL-3.0-only
"""Cleanup for synthetic Git repositories on Windows."""

import os
import shutil
import stat
import tempfile
import time


class GitTemporaryDirectory(tempfile.TemporaryDirectory):
    @classmethod
    def _rmtree(cls, name, ignore_errors=False, **kwargs):
        def remove_readonly(func, path, exc_info):
            error = exc_info[1]
            if not isinstance(error, PermissionError):
                raise error
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            func(path)

        for attempt in range(6):
            try:
                shutil.rmtree(name, onerror=remove_readonly)
                return
            except FileNotFoundError:
                if not os.path.exists(name):
                    return
                raise
            except OSError as error:
                if attempt == 5 or getattr(error, "winerror", None) not in (5, 32):
                    if not ignore_errors:
                        raise
                    return
                time.sleep(0.1 * (attempt + 1))
