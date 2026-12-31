"""Formulas and rollups. Their results are stored, so that rows can be filtered and sorted by
them, and computed again when something they depend on changes."""

import statistics
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from app.modules.databases.formula import (
    Compiled,
    FormulaError,
    FormulaType,
    Result,
    compile_formula,
    describe,
    parse,
    references,
)
from app.modules.databases.models import Option, Property, Value
from app.modules.databases.repository import DatabaseRepository
from app.modules.databases.schemas import FormulaConfig, RelationConfig, RollupConfig
from app.modules.databases.types import (
    EMPTY,
    FORMULA_TYPES,
    Cell,
    cell_to_result,
    config_of,
    formula_type_of,
    result_to_cell,
    result_type_of,
)


@dataclass
class Schema:
    database_id: uuid.UUID
    properties: list[Property]
    options: dict[uuid.UUID, list[Option]]

    @property
    def by_id(self) -> dict[uuid.UUID, Property]:
        return {item.id: item for item in self.properties}

    def option_names(self, property_id: uuid.UUID) -> dict[uuid.UUID, str]:
        return {option.id: option.name for option in self.options.get(property_id, [])}


@dataclass
class Analysis:
    """What the formulas and rollups of one database give."""

    result_types: dict[uuid.UUID, str] = field(default_factory=dict)
    problems: dict[uuid.UUID, str] = field(default_factory=dict)
    compiled: dict[uuid.UUID, Compiled] = field(default_factory=dict)
    # Rollups first, then formulas so that each comes after those it uses.
    order: list[Property] = field(default_factory=list)


def cell_of(value: Value | None) -> Cell:
    if value is None:
        return EMPTY
    return Cell(
        text=value.value_text,
        number=value.value_number,
        date=value.value_date,
        date_end=value.value_date_end,
        has_time=value.value_date_has_time,
        flag=value.value_bool,
        option_id=value.value_option_id,
    )


_NUMERIC = {
    "sum",
    "average",
    "median",
    "min",
    "max",
    "range",
}
_DATES = {"earliest_date", "latest_date", "date_range"}
_CHECKS = {"checked", "unchecked", "percent_checked", "percent_unchecked"}


def rollup_result_type(function: str, target: FormulaType) -> str:
    """Raises FormulaError when the function does not fit the target's values."""
    if function == "show_original":
        return "text"
    if function in _NUMERIC and target != FormulaType.NUMBER:
        raise FormulaError(f"{function.replace('_', ' ').capitalize()} needs a number property.")
    if function in _DATES and target != FormulaType.DATE:
        raise FormulaError("This calculation needs a date property.")
    if function in _CHECKS and target != FormulaType.BOOLEAN:
        raise FormulaError("This calculation needs a checkbox property.")
    if function in ("earliest_date", "latest_date"):
        return "date"
    return "number"


class Computer:
    def __init__(self, repository: DatabaseRepository) -> None:
        self._repository = repository
        self._schemas: dict[uuid.UUID, Schema] = {}
        self._analyses: dict[uuid.UUID, Analysis] = {}

    def forget(self, database_id: uuid.UUID) -> None:
        """After the properties of a database changed."""
        self._schemas.pop(database_id, None)
        self._analyses.clear()

    async def schema(self, database_id: uuid.UUID) -> Schema:
        if database_id not in self._schemas:
            properties = await self._repository.list_properties(database_id)
            options = await self._repository.list_options([item.id for item in properties])
            self._schemas[database_id] = Schema(database_id, properties, options)
        return self._schemas[database_id]

    # --- Types ---

    async def analyze(
        self, database_id: uuid.UUID, *, seen: frozenset[uuid.UUID] = frozenset()
    ) -> Analysis:
        if database_id in self._analyses:
            return self._analyses[database_id]
        schema = await self.schema(database_id)
        analysis = Analysis()
        types: dict[str, FormulaType] = {
            item.name: FORMULA_TYPES[item.type]
            for item in schema.properties
            if item.type in FORMULA_TYPES
        }
        rollups = [item for item in schema.properties if item.type == "rollup"]
        for rollup in rollups:
            try:
                target = await self._rollup_target(schema, rollup, seen | {database_id})
                config = config_of(RollupConfig, rollup.config)
                result_type = rollup_result_type(config.function, target)
            except FormulaError as exc:
                analysis.problems[rollup.id] = str(exc)
                continue
            analysis.result_types[rollup.id] = result_type
            types[rollup.name] = formula_type_of(result_type)
            analysis.order.append(rollup)
        formulas = {item.name: item for item in schema.properties if item.type == "formula"}
        for formula in _in_order(formulas, analysis):
            source = config_of(FormulaConfig, formula.config).expression
            try:
                compiled = compile_formula(source, types)
            except FormulaError as exc:
                analysis.problems[formula.id] = str(exc)
                continue
            analysis.compiled[formula.id] = compiled
            analysis.result_types[formula.id] = result_type_of(compiled.type)
            types[formula.name] = compiled.type
            analysis.order.append(formula)
        self._analyses[database_id] = analysis
        return analysis

    async def _rollup_target(
        self, schema: Schema, rollup: Property, seen: frozenset[uuid.UUID]
    ) -> FormulaType:
        config = config_of(RollupConfig, rollup.config)
        relation = schema.by_id.get(config.relation_property_id)
        if relation is None or relation.type != "relation":
            raise FormulaError("Choose a relation property to roll up.")
        target_schema = await self.schema(config_of(RelationConfig, relation.config).database_id)
        target = target_schema.by_id.get(config.target_property_id)
        if target is None:
            raise FormulaError("Choose a property of the related database.")
        if target.type in FORMULA_TYPES:
            return FORMULA_TYPES[target.type]
        if target_schema.database_id in seen:
            # A rollup of a rollup that leads back here. Only plain values can be shown.
            raise FormulaError("This rollup would depend on itself.")
        analysis = await self.analyze(target_schema.database_id, seen=seen)
        if target.id not in analysis.result_types:
            raise FormulaError(f'The property "{target.name}" has a problem.')
        return formula_type_of(analysis.result_types[target.id])

    # --- Values ---

    async def results(
        self,
        schema: Schema,
        row_ids: Collection[uuid.UUID],
        properties: Sequence[Property],
        analysis: Analysis | None = None,
    ) -> dict[uuid.UUID, dict[uuid.UUID, Result]]:
        """The values of these properties as formulas see them, by row."""
        out: dict[uuid.UUID, dict[uuid.UUID, Result]] = {row: {} for row in row_ids}
        if not row_ids or not properties:
            return out
        single = [
            item.id
            for item in properties
            if item.type not in ("title", "multi_select", "person", "relation")
        ]
        multi = [
            item.id for item in properties if item.type in ("multi_select", "person", "relation")
        ]
        cells = await self._repository.load_cells(row_ids, single)
        items = await self._repository.load_items(row_ids, multi)
        titles = (
            await self._repository.titles(row_ids)
            if any(item.type == "title" for item in properties)
            else {}
        )
        names: dict[uuid.UUID, str] = {}
        by_id = schema.by_id
        people = {
            item for (_, pid), ids in items.items() for item in ids if by_id[pid].type == "person"
        }
        names |= await self._repository.user_names(people)
        related = {
            item for (_, pid), ids in items.items() for item in ids if by_id[pid].type == "relation"
        }
        names |= await self._repository.titles(related)
        for item in properties:
            options = schema.option_names(item.id)
            result_type = analysis.result_types.get(item.id) if analysis else None
            for row in row_ids:
                match item.type:
                    case "title":
                        out[row][item.id] = titles.get(row, "")
                    case "multi_select":
                        out[row][item.id] = tuple(
                            options[o] for o in items.get((row, item.id), []) if o in options
                        )
                    case "person" | "relation":
                        out[row][item.id] = tuple(
                            names.get(o, "") for o in items.get((row, item.id), [])
                        )
                    case "select":
                        option = cell_of(cells.get((row, item.id))).option_id
                        out[row][item.id] = options.get(option) if option else None
                    case _:
                        out[row][item.id] = cell_to_result(
                            item.type, cell_of(cells.get((row, item.id))), result_type
                        )
        return out

    async def recompute(self, database_id: uuid.UUID, row_ids: Collection[uuid.UUID]) -> None:
        """Compute the formulas and rollups of these rows again and store what changed."""
        if not row_ids:
            return
        schema = await self.schema(database_id)
        analysis = await self.analyze(database_id)
        computed = [item for item in schema.properties if item.type in ("formula", "rollup")]
        if not computed:
            return
        stored = [item for item in schema.properties if item.type not in ("formula", "rollup")]
        values = await self.results(schema, row_ids, stored)
        new: dict[tuple[uuid.UUID, uuid.UUID], tuple[Cell, str | None]] = {}
        for item in computed:
            if item.id in analysis.problems:
                for row in row_ids:
                    new[row, item.id] = (EMPTY, None)
        for item in analysis.order:
            if item.type == "rollup":
                results = await self._rollup(schema, item, row_ids)
                for row in row_ids:
                    result, error = results[row]
                    values[row][item.id] = result
                    new[row, item.id] = (
                        result_to_cell(analysis.result_types[item.id], result),
                        error,
                    )
            else:
                compiled = analysis.compiled[item.id]
                by_name = {prop.name: prop.id for prop in schema.properties}
                for row in row_ids:
                    env = {name: values[row].get(pid) for name, pid in by_name.items()}
                    try:
                        result, error = compiled.evaluate(env), None
                    except FormulaError as exc:
                        result, error = None, str(exc)
                    values[row][item.id] = result
                    new[row, item.id] = (
                        result_to_cell(analysis.result_types[item.id], result),
                        error,
                    )
        current = await self._repository.load_cells(row_ids, [item.id for item in computed])
        for (row, pid), (cell, error) in new.items():
            existing = current.get((row, pid))
            if (
                existing is not None
                and cell_of(existing) == cell
                and existing.compute_error == error
            ):
                continue
            if existing is None and cell.is_empty and error is None:
                continue
            await self._repository.write_cell(
                row_id=row, property_id=pid, database_id=database_id, cell=cell, error=error
            )

    async def _rollup(
        self, schema: Schema, rollup: Property, row_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[Result, str | None]]:
        config = config_of(RollupConfig, rollup.config)
        relation = schema.by_id[config.relation_property_id]
        target_schema = await self.schema(config_of(RelationConfig, relation.config).database_id)
        target = target_schema.by_id[config.target_property_id]
        items = await self._repository.load_items(row_ids, [relation.id])
        related = {item for ids in items.values() for item in ids}
        # Rows in the trash do not count.
        existing = await self._repository.filter_rows(target_schema.database_id, related)
        target_analysis = await self.analyze(target_schema.database_id)
        target_values = await self.results(target_schema, existing, [target], target_analysis)
        out: dict[uuid.UUID, tuple[Result, str | None]] = {}
        for row in row_ids:
            values = [
                target_values[item][target.id]
                for item in items.get((row, relation.id), [])
                if item in existing
            ]
            try:
                out[row] = (aggregate(config.function, values), None)
            except FormulaError as exc:
                out[row] = (None, str(exc))
        return out

    async def dependents(
        self, database_id: uuid.UUID, row_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """Rows elsewhere whose rollups show values of these rows."""
        relations = await self._repository.relations_to([database_id])
        rollups = await self._repository.rollups_over([item.id for item in relations])
        used = {uuid.UUID(item.config["relation_property_id"]) for item in rollups}
        return await self._repository.rows_pointing_to(used, row_ids)


def _in_order(formulas: Mapping[str, Property], analysis: Analysis) -> list[Property]:
    """Each formula after those it uses. Formulas in a cycle get a problem."""
    uses: dict[str, set[str]] = {}
    for name, formula in formulas.items():
        try:
            source = config_of(FormulaConfig, formula.config).expression
            compiled_names = _references(source)
        except FormulaError:
            compiled_names = set()
        uses[name] = compiled_names & set(formulas)
    ordered: list[Property] = []
    state: dict[str, str] = {}

    def visit(name: str, path: tuple[str, ...]) -> bool:
        if state.get(name) == "done":
            return True
        if name in path:
            return False
        fine = all(visit(other, (*path, name)) for other in sorted(uses[name]))
        state[name] = "done"
        if fine:
            ordered.append(formulas[name])
        else:
            analysis.problems[formulas[name].id] = "This formula depends on itself."
        return fine

    for name in sorted(formulas):
        visit(name, ())
    return ordered


def _references(source: str) -> set[str]:
    return references(parse(source))


def aggregate(function: str, values: Sequence[Result]) -> Result:
    """The result of a rollup over the values of the related rows."""
    flat = list(_flatten(values))
    filled = [value for value in values if value not in (None, "", ())]
    total = len(values)
    match function:
        case "show_original":
            return ", ".join(describe(value) for value in flat if value not in (None, "")) or None
        case "count_all":
            return float(total)
        case "count_values":
            return float(len([value for value in flat if value not in (None, "")]))
        case "count_unique":
            return float(len({describe(value) for value in flat if value not in (None, "")}))
        case "count_empty":
            return float(total - len(filled))
        case "count_not_empty":
            return float(len(filled))
        case "percent_empty":
            return _percent(total - len(filled), total)
        case "percent_not_empty":
            return _percent(len(filled), total)
        case "checked":
            return float(sum(1 for value in values if value is True))
        case "unchecked":
            return float(sum(1 for value in values if value is not True))
        case "percent_checked":
            return _percent(sum(1 for value in values if value is True), total)
        case "percent_unchecked":
            return _percent(sum(1 for value in values if value is not True), total)
    numbers = [
        float(value)
        for value in values
        if isinstance(value, float | int) and not isinstance(value, bool)
    ]
    dates = [value for value in values if isinstance(value, datetime)]
    match function:
        case "sum":
            return float(sum(numbers))
        case "average":
            return statistics.fmean(numbers) if numbers else None
        case "median":
            return float(statistics.median(numbers)) if numbers else None
        case "min":
            return min(numbers, default=None)
        case "max":
            return max(numbers, default=None)
        case "range":
            return max(numbers) - min(numbers) if numbers else None
        case "earliest_date":
            return min(dates, default=None)
        case "latest_date":
            return max(dates, default=None)
        case "date_range":
            return float((max(dates) - min(dates)).days) if dates else None
    raise FormulaError(f"Unknown calculation {function}.")


def _percent(part: int, total: int) -> float | None:
    return round(part / total * 100, 2) if total else None


def _flatten(values: Iterable[Result]) -> Iterable[Result]:
    for value in values:
        if isinstance(value, tuple):
            yield from value
        else:
            yield value
