from __future__ import annotations

from typing import Any

from collections import OrderedDict, deque
from dataclasses import dataclass

import optree
from attrs import frozen, validators

import xattrs
from xattrs import asdict
from xattrs.constants import NAMESPACE_STRUCT_DICT

import pytest
from hypothesis import given
from hypothesis import strategies as st

MAPPING_TYPES = (dict, OrderedDict)
SEQUENCE_TYPES = (list, tuple)


@pytest.fixture(scope="class")
def A():
    """
    Return a attrs class
    """

    @frozen
    class A:
        x: Any
        y: Any

    return A


@pytest.fixture(scope="class")
def D():
    """
    Return a dataclass class
    """

    @dataclass
    class D:
        x: Any
        y: Any

    return D


class TestAsDict:
    """
    Tests for `asdict`.
    """

    @given(dict_factory=st.sampled_from(MAPPING_TYPES))
    def test_attrs(self, A, dict_factory):
        acutal = asdict(A(A(1, 2), A(3, 4)), dict_factory=dict_factory)
        expected = {"x": {"x": 1, "y": 2}, "y": {"x": 3, "y": 4}}
        assert acutal == expected

    @given(dict_factory=st.sampled_from(MAPPING_TYPES))
    def test_dataclass(self, D, dict_factory):
        actual = {"x": {"x": "1", "y": "2"}, "y": {"x": 3, "y": 4}}
        expected = asdict(D(D("1", "2"), D(3, 4)), dict_factory=dict_factory)
        assert actual == expected

    @given(dict_factory=st.sampled_from(MAPPING_TYPES))
    def test_mixed_attrs_dataclass(self, A, D, dict_factory):
        actual = {"x": {"x": "1", "y": "2"}, "y": {"x": 3, "y": 4}}
        expected = asdict(A(A("1", "2"), D(3, 4)), dict_factory=dict_factory)
        assert actual == expected

        actual = {"x": {"x": "1", "y": "2"}, "y": {"x": 3, "y": 4}}
        expected = asdict(D(A("1", "2"), D(3, 4)), dict_factory=dict_factory)
        assert actual == expected

    @given(seq=st.sampled_from(SEQUENCE_TYPES))
    def test_lists_tuples(self, A, D, seq):
        """
        list / tuple.
        """
        actual = asdict(D(1, seq([A(2, 3), D(4, 5), "a"])))
        expected = {
            "x": 1,
            "y": seq(({"x": 2, "y": 3}, {"x": 4, "y": 5}, "a")),
        }
        assert actual == expected

        actual = asdict(A(1, seq((A(2, 3), D(4, 5), D("6", "7")))))
        expected = {
            "x": 1,
            "y": seq([{"x": 2, "y": 3}, {"x": 4, "y": 5}, {"x": "6", "y": "7"}]),
        }


def test_rename_declared_fields_only():
    @dataclass
    class Label:
        build_no: int

    @xattrs.define
    class Job:
        job_id: int = xattrs.field(alias="identifier", rename="camelCase")
        user_labels: dict = xattrs.field(rename=lambda name: name.replace("_", "-"))
        empty_tags: tuple = xattrs.field(rename="snake_case")

    job = Job(identifier=7, user_labels={"build_id": deque([Label(9)])}, empty_tags=())
    result = asdict(
        {"first_job": job}, key_serializer=str.upper, dict_factory=OrderedDict
    )
    record = result["first_job"]
    assert isinstance(record, OrderedDict)
    assert list(record.items()) == [
        ("jobId", 7),
        ("user-labels", {"build_id": deque([{"BUILD_NO": 9}])}),
        ("empty_tags", ()),
    ]


def test_rename_collision_after_filtering():
    @xattrs.define
    class Pair:
        primary: int = xattrs.field(rename=lambda _: "backup")
        backup: int

    @xattrs.define
    class Batch:
        pair: Pair = xattrs.field(metadata={"exclude": True})

    pair = Pair(3, 8)
    with pytest.raises(ValueError, match=r"primary.*backup"):
        asdict(pair)
    assert asdict(pair, filter=lambda f, v: v != 8) == {"backup": 3}
    assert asdict(Batch(pair)) == {}


@pytest.mark.parametrize("decorate", [xattrs.define, xattrs.frozen])
def test_pytree_paths_and_constructor_alias(decorate):
    @decorate
    class Job:
        job_id: int = xattrs.field(alias="identifier", rename="camelCase")
        labels: dict
        count: int = xattrs.field(init=False, default=1, validator=validators.gt(0))

    job = Job(identifier=7, labels={"build_id": 9})
    assert optree.tree_is_leaf(job)
    paths, leaves, spec = optree.tree_flatten_with_path(
        job, namespace=NAMESPACE_STRUCT_DICT
    )
    assert paths == [("job_id",), ("labels", "build_id"), ("count",)]
    assert [access(job) for access in spec.accessors()] == leaves == [7, 9, 1]
    rebuilt = spec.unflatten([11, 13, 17])
    assert isinstance(rebuilt, Job)
    assert asdict(rebuilt) == {"jobId": 11, "labels": {"build_id": 13}, "count": 17}
    with pytest.raises(ValueError, match="count"):
        spec.unflatten([11, 13, -1])


def test_pytree_reads_literal_field_names():
    @xattrs.frozen(
        slots=False,
        these={"job.id": xattrs.field(alias="identifier"), "count": xattrs.field()},
    )
    class Record:
        pass

    paths, leaves, _ = optree.tree_flatten_with_path(
        Record(identifier=7, count=11), namespace=NAMESPACE_STRUCT_DICT
    )
    assert paths == [("job.id",), ("count",)]
    assert leaves == [7, 11]


def test_redecorated_class_uses_its_new_fields():
    @xattrs.define(slots=False)
    class Record:
        first: int

    xattrs.define(
        Record, slots=False, init=True, these={"second": xattrs.field(alias="value")}
    )
    leaves, spec = optree.tree_flatten(Record(value=7), namespace=NAMESPACE_STRUCT_DICT)
    assert leaves == [7]
    assert spec.unflatten([11]).second == 11


def test_unhashable_class_still_supports_attrs():
    class Meta(type):
        __hash__ = None

    @xattrs.define
    class Record(metaclass=Meta):
        value: int

    inst = Record(3)
    assert xattrs.attrs.asdict(inst) == {"value": 3}
    assert optree.tree_is_leaf(inst, namespace=NAMESPACE_STRUCT_DICT)
