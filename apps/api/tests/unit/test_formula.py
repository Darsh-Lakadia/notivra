from datetime import UTC, datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.modules.databases.formula import (
    MAX_SOURCE,
    FormulaError,
    FormulaType,
    Result,
    compile_formula,
    rename_property,
)

TYPES = {
    "Price": FormulaType.NUMBER,
    "Count": FormulaType.NUMBER,
    "Name": FormulaType.TEXT,
    "Done": FormulaType.BOOLEAN,
    "Due": FormulaType.DATE,
    "Tags": FormulaType.LIST,
}
ROW: dict[str, Result] = {
    "Price": 12.5,
    "Count": 4.0,
    "Name": "Café",
    "Done": False,
    "Due": datetime(2026, 1, 31, tzinfo=UTC),
    "Tags": ("red", "blue"),
}


def run(source: str, row: dict[str, Result] | None = None) -> Result:
    return compile_formula(source, TYPES).evaluate(ROW if row is None else row)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('prop("Price") * prop("Count")', 50.0),
        ("1 + 2 * 3 ^ 2", 19.0),
        ("2 ^ 3 ^ 2", 512.0),
        ("-2 ^ 2", 4.0),
        ("7 % 3", 1.0),
        ('"a" + 1', "a1"),
        ('concat(prop("Name"), " #", format(prop("Count")))', "Café #4"),
        ('if(prop("Done"), "yes", "no")', "no"),
        ('not prop("Done") and prop("Count") > 3', True),
        ('prop("Done") || prop("Count") == 4', True),
        ("round(2.5)", 3.0),
        ("round(-2.5)", -3.0),
        ("round(3.14159, 2)", 3.14),
        ("min(3, 1, 2) + max(4, 9)", 10.0),
        ('length(prop("Name"))', 4.0),
        ('length(prop("Tags"))', 2.0),
        ('contains(prop("Tags"), "red")', True),
        ('join(prop("Tags"), " / ")', "red / blue"),
        ('upper(slice(prop("Name"), 0, 2))', "CA"),
        ('replace("a-b-c", "-", "+")', "a+b+c"),
        ('toNumber("1,250.5")', 1250.5),
        ('toNumber("x")', None),
        ('formatDate(dateAdd(prop("Due"), 1, "months"), "D MMM YYYY")', "28 Feb 2026"),
        ('dateBetween(parseDate("2026-03-01"), prop("Due"), "days")', 29.0),
        ('dateBetween(parseDate("2026-02-28"), prop("Due"), "months")', 0.0),
        ('dateBetween(parseDate("2027-01-31"), prop("Due"), "years")', 1.0),
        ('weekday(prop("Due"))', 6.0),
        ('empty(prop("Name"))', False),
        ('format(prop("Due"))', "2026-01-31"),
    ],
)
def test_evaluates(source: str, expected: Result) -> None:
    assert run(source) == expected


def test_empty_values_give_empty_results() -> None:
    empty: dict[str, Result] = {}
    assert run('prop("Price") * 2', empty) is None
    assert run('concat("a", prop("Name"))', empty) == "a"
    assert run('empty(prop("Due"))', empty) is True
    assert run('prop("Count") > 3', empty) is False
    assert run('if(prop("Done"), 1, 2)', empty) == 2.0
    assert run('length(prop("Tags"))', empty) == 0.0


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "empty"),
        ('prop("Nope")', 'no property "Nope"'),
        ('prop("Name") * 2', "two numbers"),
        ('if(true, 1, "a")', "same type"),
        ("nope(1)", "no function nope"),
        ("round()", "1 to 2 arguments"),
        ("abs(1, 2)", "1 arguments"),
        ('abs("a")', "must be a number"),
        ("1 +", "the end"),
        ("1 < 2 < 3", "chained"),
        ("(1", r"Expected '\)'"),
        ('"\\q"', "Unknown escape"),
        ("1 # 2", "Unexpected character"),
        ("prop(1)", "prop needs"),
        ('prop("Done") == 1', "cannot be compared"),
        ("(" * 50 + "1" + ")" * 50, "nested too deeply"),
        ("+".join(["1"] * 400), "too long"),
        ("x" * (MAX_SOURCE + 1), "at most"),
    ],
)
def test_explains_what_is_wrong(source: str, message: str) -> None:
    with pytest.raises(FormulaError, match=message):
        compile_formula(source, TYPES)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("1 / 0", "Division by zero"),
        ("10 ^ 400", "not a"),
        ("sqrt(-1)", "not negative"),
        (
            'replace(replace(replace("aaaaaaaaaaa", "a", "aaaaaaaaaa"), "a", "aaaaaaaaaa"), '
            '"a", "aaaaaaaaaa")',
            "at most",
        ),
        ('dateAdd(prop("Due"), 100000, "years")', "out of range"),
    ],
)
def test_fails_for_a_row(source: str, message: str) -> None:
    with pytest.raises(FormulaError, match=message):
        run(source)


def test_renaming_a_property_updates_formulas() -> None:
    source = 'prop("Price") + prop( "Price" ) + prop("Price 2") + prop("Na\\"me")'
    assert rename_property(source, "Price", 'Cost "net"') == (
        'prop("Cost \\"net\\"") + prop("Cost \\"net\\"") + prop("Price 2") + prop("Na\\"me")'
    )
    assert rename_property(source, 'Na"me', "Title").endswith('prop("Title")')


@settings(max_examples=400, deadline=None)
@given(st.text(alphabet='prop()"Name, Price+-*/%^<>=!&|01.5 truefalseifandornot\\', max_size=80))
def test_any_input_either_works_or_is_explained(source: str) -> None:
    try:
        compiled = compile_formula(source, TYPES)
    except FormulaError:
        return
    try:
        compiled.evaluate(ROW)
    except FormulaError:
        return
