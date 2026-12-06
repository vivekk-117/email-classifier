from __future__ import annotations

import os
import sys
import types
import unittest
from unittest.mock import patch

import _test_helpers  # noqa: F401


def _ensure_dashboard_stubs() -> None:
    if "streamlit" not in sys.modules:
        st_mod = types.ModuleType("streamlit")
        st_mod.cache_data = lambda ttl=None: (lambda fn: fn)
        st_mod.secrets = {}
        sys.modules["streamlit"] = st_mod
    if "pandas" not in sys.modules:
        pd_mod = types.ModuleType("pandas")
        pd_mod.DataFrame = object
        pd_mod.read_sql_query = lambda *args, **kwargs: None
        sys.modules["pandas"] = pd_mod


_ensure_dashboard_stubs()
import queries  # noqa: E402


class TestDashboardQueries(unittest.TestCase):
    def test_dsn_reads_database_url_env(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@db:5432/app"}, clear=True):
            self.assertEqual(queries._dsn(), "postgresql://u:p@db:5432/app")

    def test_dsn_falls_back_to_streamlit_secrets(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(queries.st, "secrets", {"DATABASE_URL": "postgresql://sec@host/db"}),
        ):
            self.assertEqual(queries._dsn(), "postgresql://sec@host/db")

    def test_dsn_raises_when_missing(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(queries.st, "secrets", {}),
        ):
            with self.assertRaises(RuntimeError):
                queries._dsn()


if __name__ == "__main__":
    unittest.main()
