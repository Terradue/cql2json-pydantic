# Copyright 2026 Terradue
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

import cql2json_pydantic as cql
from cql2json_pydantic.fluent import Operand


def test_chain_builds_a_dict_and_composes_with_existing_models() -> None:
    collection = cql.prop("collection").eq("sentinel-2-l2a")
    cloud_cover = cql.BinaryComparisonPredicate(
        op=cql.BinaryComparisonPredicateOp.LESS_THAN,
        args=[cql.PropertyRef(property="eo:cloud_cover"), 20],
    )
    query = collection.and_(
        cloud_cover,
        cql.prop("geometry").is_null().not_(),
    ).or_(False)

    assert query.build() == {
        "op": "or",
        "args": [
            {
                "op": "and",
                "args": [
                    {"op": "=", "args": [{"property": "collection"}, "sentinel-2-l2a"]},
                    {"op": "<", "args": [{"property": "eo:cloud_cover"}, 20.0]},
                    {"op": "not", "args": [{"op": "isNull", "args": [{"property": "geometry"}]}]},
                ],
            },
            False,
        ],
    }
    assert collection.build() == {"op": "=", "args": [{"property": "collection"}, "sentinel-2-l2a"]}


def test_property_references_and_text_modifiers_serialize_as_objects() -> None:
    query = cql.prop("city").accenti().casei().eq(cql.prop("alternate_city").casei()).build()

    assert query == {
        "op": "=",
        "args": [
            {"op": "casei", "args": [{"op": "accenti", "args": [{"property": "city"}]}]},
            {"op": "casei", "args": [{"property": "alternate_city"}]},
        ],
    }


def test_spatial_and_temporal_arguments_serialize_without_wrapper_fields() -> None:
    point = cql.Point((4.9, 52.4))
    period = cql.interval(cql.prop("start_datetime"), "2026-12-01T00:00:00Z")
    query = (
        cql.prop("geometry")
        .s_intersects(point)
        .and_(cql.prop("datetime").t_intersects(period))
        .build()
    )

    assert query == {
        "op": "and",
        "args": [
            {
                "op": "s_intersects",
                "args": [{"property": "geometry"}, {"type": "Point", "coordinates": [4.9, 52.4]}],
            },
            {
                "op": "t_intersects",
                "args": [
                    {"property": "datetime"},
                    {"interval": [{"property": "start_datetime"}, "2026-12-01T00:00:00Z"]},
                ],
            },
        ],
    }


def test_function_chains_into_arithmetic_and_between() -> None:
    query = (
        cql.function("abs", cql.prop("value"))
        .arithmetic(cql.ArithmeticExpressionOp.MULTIPLY, 2)
        .between(0, cql.prop("limit"))
        .build()
    )

    assert query == {
        "op": "between",
        "args": [
            {"op": "*", "args": [{"op": "abs", "args": [{"property": "value"}]}, 2.0]},
            0.0,
            {"property": "limit"},
        ],
    }


def test_array_predicate_accepts_existing_arrays_and_nested_fluent_operands() -> None:
    values = cql.Array(root=["HH", cql.Array(root=["HV"])])
    query = (
        Operand(values)
        .array(
            cql.ArrayPredicateOp.A_CONTAINS,
            [[cql.prop("polarization"), False]],
        )
        .build()
    )

    assert query == {
        "op": "a_contains",
        "args": [["HH", ["HV"]], [[{"property": "polarization"}, False]]],
    }


def test_in_list_keeps_elements_in_the_second_argument() -> None:
    query = cql.prop("platform").in_(("sentinel-2a", cql.prop("secondary_platform"))).build()

    assert query == {
        "op": "in",
        "args": [{"property": "platform"}, ["sentinel-2a", {"property": "secondary_platform"}]],
    }


def test_build_returns_a_json_ready_dict_on_each_call() -> None:
    expression = cql.prop("name").like("London%")
    payload = expression.build()

    assert json.loads(json.dumps(payload)) == payload
    payload["op"] = "changed"
    assert expression.build() == {"op": "like", "args": [{"property": "name"}, "London%"]}


def test_build_requires_an_object_at_the_root() -> None:
    with pytest.raises(TypeError, match="CQL2 JSON object"):
        Operand(cql.Array(root=["HH"])).build()


def test_invalid_interval_is_rejected_by_pydantic() -> None:
    with pytest.raises(ValidationError):
        cql.interval("yesterday", "..")
