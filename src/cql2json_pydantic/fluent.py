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

"""Compose CQL2 JSON expressions and build the corresponding Pydantic models."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeAlias, TypeVar

from pydantic import BaseModel

from cql2json_pydantic import models

_Model = TypeVar("_Model", bound=BaseModel, covariant=True)

__all__ = ["Expression", "Filter", "Operand", "function", "interval", "prop"]


@dataclass(frozen=True)
class Expression(Generic[_Model]):
    """Wrap a validated CQL2 model for fluent composition."""

    _model: _Model

    def build(self) -> dict[str, object]:
        """Return the CQL2 JSON object with optional null fields omitted.

        Raises:
            TypeError: If the expression serializes to a non-object value, such as
                a standalone array literal.
        """
        payload = self._model.model_dump(mode="json", exclude_none=True, warnings="error")
        if not isinstance(payload, dict):
            raise TypeError("build() requires an expression that serializes to a CQL2 JSON object.")
        return payload


_ScalarModel = (
    models.PropertyRef
    | models.FunctionRef
    | models.ArithmeticExpression
    | models.Casei
    | models.Accenti
    | models.DateInstant
    | models.TimestampInstant
)
_Scalar = _ScalarModel | Expression[_ScalarModel] | str | float | bool
_NumberModel = models.PropertyRef | models.FunctionRef | models.ArithmeticExpression
_Number = _NumberModel | Expression[_NumberModel] | float
_TextModel = models.PropertyRef | models.FunctionRef | models.Casei | models.Accenti
_Pattern = models.PatternExpression1 | models.PatternExpression2 | str
_SpatialModel = (
    models.PropertyRef
    | models.FunctionRef
    | models.BboxLiteral
    | models.Point
    | models.Linestring
    | models.Polygon
    | models.Multipoint
    | models.Multilinestring
    | models.Multipolygon
    | models.Geometrycollection
)
_Spatial = _SpatialModel | Expression[_SpatialModel]
_TemporalModel = (
    models.PropertyRef
    | models.FunctionRef
    | models.IntervalInstance
    | models.DateInstant
    | models.TimestampInstant
)
_Temporal = _TemporalModel | Expression[_TemporalModel]
_IntervalBoundModel = (
    models.PropertyRef | models.FunctionRef | models.DateString | models.TimestampString
)
_ArrayModel = models.PropertyRef | models.FunctionRef | models.Array
_Value: TypeAlias = Expression[BaseModel] | BaseModel | str | float | bool | Sequence["_Value"]
_BooleanModel = (
    models.AndOrExpression
    | models.NotExpression
    | models.BinaryComparisonPredicate
    | models.IsLikePredicate
    | models.IsBetweenPredicate
    | models.IsInListPredicate
    | models.IsNullPredicate
    | models.SpatialPredicate
    | models.TemporalPredicate
    | models.ArrayPredicate
    | models.FunctionRef
)
_Boolean = TypeVar("_Boolean", bound=_BooleanModel, covariant=True)
_BooleanInput = _BooleanModel | Expression[_BooleanModel] | bool


def _unwrap(value: _Model | Expression[_Model]) -> _Model:
    if isinstance(value, Expression):
        return value._model
    return value


def _argument(value: _Value) -> object:
    """Replace fluent expressions and array wrappers with their model inputs."""
    if isinstance(value, Expression):
        value = value._model
    if isinstance(value, models.Array):
        return value.root
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_argument(item) for item in value]
    return value


class Filter(Expression[_Boolean]):
    """Compose a Boolean expression with other filters or Boolean models."""

    def and_(self, other: _BooleanInput, *others: _BooleanInput) -> Filter[models.AndOrExpression]:
        """Combine at least two expressions with AND."""
        return self._combine(models.AndOrExpressionOp.AND, (other, *others))

    def or_(self, other: _BooleanInput, *others: _BooleanInput) -> Filter[models.AndOrExpression]:
        """Combine at least two expressions with OR."""
        return self._combine(models.AndOrExpressionOp.OR, (other, *others))

    def _combine(
        self, op: models.AndOrExpressionOp, others: Sequence[_BooleanInput]
    ) -> Filter[models.AndOrExpression]:
        args = [other._model if isinstance(other, Expression) else other for other in others]
        return Filter(models.AndOrExpression(op=op, args=[self._model, *args]))

    def not_(self) -> Filter[models.NotExpression]:
        """Negate this expression."""
        return Filter(models.NotExpression(args=[self._model]))


class Operand(Expression[_Model]):
    """Use a property, literal model, or function as the left operand."""

    def compare(
        self: Operand[_ScalarModel], op: models.BinaryComparisonPredicateOp, other: _Scalar
    ) -> Filter[models.BinaryComparisonPredicate]:
        """Compare this operand with a scalar or another expression."""
        return Filter(
            models.BinaryComparisonPredicate.model_validate(
                {"op": op, "args": [self._model, _argument(other)]}
            )
        )

    def eq(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether two operands are equal."""
        return self.compare(models.BinaryComparisonPredicateOp.EQUAL, other)

    def ne(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether two operands differ."""
        return self.compare(models.BinaryComparisonPredicateOp.NOT_EQUAL, other)

    def lt(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether this operand is less than the other."""
        return self.compare(models.BinaryComparisonPredicateOp.LESS_THAN, other)

    def le(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether this operand is less than or equal to the other."""
        return self.compare(models.BinaryComparisonPredicateOp.LESS_THAN_OR_EQUAL, other)

    def gt(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether this operand is greater than the other."""
        return self.compare(models.BinaryComparisonPredicateOp.GREATER_THAN, other)

    def ge(self: Operand[_ScalarModel], other: _Scalar) -> Filter[models.BinaryComparisonPredicate]:
        """Test whether this operand is greater than or equal to the other."""
        return self.compare(models.BinaryComparisonPredicateOp.GREATER_THAN_OR_EQUAL, other)

    def between(
        self: Operand[_NumberModel], lower: _Number, upper: _Number
    ) -> Filter[models.IsBetweenPredicate]:
        """Test whether this operand is within the inclusive bounds."""
        return Filter(
            models.IsBetweenPredicate.model_validate(
                {"args": [self._model, _argument(lower), _argument(upper)]}
            )
        )

    def in_(
        self: Operand[_ScalarModel], values: Sequence[_Scalar]
    ) -> Filter[models.IsInListPredicate]:
        """Test whether this operand is in a list of scalar values."""
        return Filter(
            models.IsInListPredicate.model_validate({"args": [self._model, _argument(values)]})
        )

    def like(self: Operand[_TextModel], pattern: _Pattern) -> Filter[models.IsLikePredicate]:
        """Match a CQL2 LIKE pattern."""
        return Filter(models.IsLikePredicate(args=(self._model, pattern)))

    def is_null(self) -> Filter[models.IsNullPredicate]:
        """Test whether this operand is null."""
        return Filter(models.IsNullPredicate.model_validate({"args": [self._model]}))

    def casei(self: Operand[_TextModel]) -> Operand[models.Casei]:
        """Wrap this operand for case-insensitive comparison."""
        return Operand(models.Casei(args=[self._model]))

    def accenti(self: Operand[_TextModel]) -> Operand[models.Accenti]:
        """Wrap this operand for accent-insensitive comparison."""
        return Operand(models.Accenti(args=[self._model]))

    def arithmetic(
        self: Operand[_NumberModel], op: models.ArithmeticExpressionOp, other: _Number
    ) -> Operand[models.ArithmeticExpression]:
        """Apply a binary arithmetic operator and return a chainable operand."""
        return Operand(
            models.ArithmeticExpression.model_validate(
                {"op": op, "args": [self._model, _argument(other)]}
            )
        )

    def spatial(
        self: Operand[_SpatialModel], op: models.SpatialPredicateOp, other: _Spatial
    ) -> Filter[models.SpatialPredicate]:
        """Apply a spatial predicate to two operands."""
        return Filter(models.SpatialPredicate(op=op, args=[self._model, _unwrap(other)]))

    def s_intersects(
        self: Operand[_SpatialModel], other: _Spatial
    ) -> Filter[models.SpatialPredicate]:
        """Test whether two geometries intersect."""
        return self.spatial(models.SpatialPredicateOp.S_INTERSECTS, other)

    def temporal(
        self: Operand[_TemporalModel], op: models.TemporalPredicateOp, other: _Temporal
    ) -> Filter[models.TemporalPredicate]:
        """Apply a temporal predicate to two operands."""
        return Filter(models.TemporalPredicate(op=op, args=[self._model, _unwrap(other)]))

    def t_intersects(
        self: Operand[_TemporalModel], other: _Temporal
    ) -> Filter[models.TemporalPredicate]:
        """Test whether two temporal values intersect."""
        return self.temporal(models.TemporalPredicateOp.T_INTERSECTS, other)

    def array(
        self: Operand[_ArrayModel],
        op: models.ArrayPredicateOp,
        other: _ArrayModel | Expression[_ArrayModel] | Sequence[_Value],
    ) -> Filter[models.ArrayPredicate]:
        """Apply an array predicate to properties, functions, or array literals."""
        return Filter(
            models.ArrayPredicate.model_validate(
                {"op": op, "args": [_argument(self), _argument(other)]}
            )
        )


def prop(name: str) -> Operand[models.PropertyRef]:
    """Reference a queryable by its exact property name."""
    return Operand(models.PropertyRef(property=name))


def function(name: str, *args: _Value) -> Operand[models.FunctionRef]:
    """Call a CQL2 function with positional arguments."""
    return Operand(
        models.FunctionRef.model_validate({"op": name, "args": [_argument(arg) for arg in args]})
    )


def interval(
    start: str | _IntervalBoundModel | Expression[_IntervalBoundModel],
    end: str | _IntervalBoundModel | Expression[_IntervalBoundModel],
) -> models.IntervalInstance:
    """Build an interval from date or UTC timestamp strings, using ``..`` for open bounds."""
    return models.IntervalInstance.model_validate({"interval": [_argument(start), _argument(end)]})
