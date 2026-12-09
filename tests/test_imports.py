from __future__ import annotations

from importlib.util import find_spec

import attrs

import xattrs
from xattrs import attrs as modern


def test_imports():
    for name in (
        "asdict",
        "astree",
        "astuple",
        "define",
        "derive",
        "evolve",
        "field",
        "frozen",
        "serde",
    ):
        assert callable(getattr(xattrs, name))


def test_only_modern_attrs_api():
    public = {name for name in attrs.__all__ if not name.startswith("_")} - {"assoc"}
    assert {name for name in modern.__all__ if not name.startswith("_")} == public
    assert find_spec("xattrs.attr") is None
    assert not hasattr(xattrs, "dataclass")
    for classic in (
        "assoc",
        "s",
        "ib",
        "attrib",
        "get_run_validators",
        "set_run_validators",
    ):
        assert not hasattr(modern, classic)
