"""The formula language of database properties. The rules are in docs/FORMULA_LANGUAGE.md.

`compile_formula` parses and type-checks a formula once; the result evaluates it for each row.
Formulas come from users, so everything has limits: the length of the source, the size of the
tree, the steps of an evaluation and the length of texts.
"""

import calendar
import math
import operator
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

MAX_SOURCE = 2000
MAX_NODES = 300
MAX_DEPTH = 40
MAX_STEPS = 10_000
MAX_TEXT = 10_000


class FormulaType(StrEnum):
    NUMBER = "number"
    TEXT = "text"
    BOOLEAN = "boolean"
    DATE = "date"
    # Several texts: the names of options, people or related rows.
    LIST = "list"


# A value while evaluating. None is an empty value of any type.
type Result = float | str | bool | datetime | tuple[str, ...] | None


class FormulaError(Exception):
    """A formula that cannot be used, or that failed for one row. The message is for users."""


# --- Syntax ---


@dataclass(frozen=True, slots=True)
class Token:
    kind: str  # number, text, name, op, end
    value: str
    at: int


_TOKEN = re.compile(
    r"""
    (?P<space>\s+)
    | (?P<number>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
    | (?P<text>"(?:[^"\\]|\\.)*")
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<op>==|!=|<=|>=|&&|\|\||[-+*/%^<>(),!])
    """,
    re.VERBOSE,
)
_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    at = 0
    while at < len(source):
        match = _TOKEN.match(source, at)
        if match is None:
            raise FormulaError(f"Unexpected character {source[at]!r} at position {at + 1}.")
        kind = match.lastgroup
        assert kind is not None  # noqa: S101
        if kind != "space":
            tokens.append(Token(kind, match.group(), at))
        at = match.end()
    tokens.append(Token("end", "", len(source)))
    return tokens


def _unquote(literal: str) -> str:
    out: list[str] = []
    chars = iter(literal[1:-1])
    for char in chars:
        if char == "\\":
            escaped = next(chars)
            if escaped not in _ESCAPES:
                raise FormulaError(f"Unknown escape \\{escaped} in a text.")
            out.append(_ESCAPES[escaped])
        else:
            out.append(char)
    return "".join(out)


@dataclass(frozen=True, slots=True)
class Literal:
    value: Result
    type: FormulaType


@dataclass(frozen=True, slots=True)
class Prop:
    name: str


@dataclass(frozen=True, slots=True)
class Call:
    name: str
    args: tuple[Node, ...]


@dataclass(frozen=True, slots=True)
class Unary:
    op: str
    operand: Node


@dataclass(frozen=True, slots=True)
class Binary:
    op: str
    left: Node
    right: Node


type Node = Literal | Prop | Call | Unary | Binary

_COMPARISONS = {"==", "!=", "<", "<=", ">", ">="}


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._at = 0
        self._nodes = 0
        self._depth = 0

    def parse(self) -> Node:
        node = self._or()
        if self._peek().kind != "end":
            raise self._unexpected()
        return node

    # Lowest precedence first.

    def _or(self) -> Node:
        node = self._and()
        while self._accept("||", "or"):
            node = self._made(Binary("||", node, self._and()))
        return node

    def _and(self) -> Node:
        node = self._not()
        while self._accept("&&", "and"):
            node = self._made(Binary("&&", node, self._not()))
        return node

    def _not(self) -> Node:
        if self._accept("!", "not"):
            with self._deeper():
                return self._made(Unary("!", self._not()))
        return self._comparison()

    def _comparison(self) -> Node:
        node = self._additive()
        token = self._peek()
        if token.kind == "op" and token.value in _COMPARISONS:
            self._at += 1
            node = self._made(Binary(token.value, node, self._additive()))
            if self._peek().value in _COMPARISONS:
                raise FormulaError("Comparisons cannot be chained. Use and.")
        return node

    def _additive(self) -> Node:
        node = self._term()
        while (op := self._accept("+", "-")) is not None:
            node = self._made(Binary(op, node, self._term()))
        return node

    def _term(self) -> Node:
        node = self._power()
        while (op := self._accept("*", "/", "%")) is not None:
            node = self._made(Binary(op, node, self._power()))
        return node

    def _power(self) -> Node:
        node = self._unary()
        if self._accept("^"):
            with self._deeper():
                # Right to left: 2 ^ 3 ^ 2 is 2 ^ 9.
                return self._made(Binary("^", node, self._power()))
        return node

    def _unary(self) -> Node:
        if self._accept("-"):
            with self._deeper():
                return self._made(Unary("-", self._unary()))
        return self._primary()

    def _primary(self) -> Node:
        token = self._peek()
        self._at += 1
        if token.kind == "number":
            return self._made(Literal(float(token.value), FormulaType.NUMBER))
        if token.kind == "text":
            return self._made(Literal(_unquote(token.value), FormulaType.TEXT))
        if token.kind == "name":
            if token.value in ("true", "false"):
                return self._made(Literal(token.value == "true", FormulaType.BOOLEAN))
            if token.value in ("and", "or", "not"):
                self._at -= 1
                raise self._unexpected()
            return self._call(token)
        if token.value == "(":
            with self._deeper():
                node = self._or()
            self._expect(")")
            return node
        self._at -= 1
        raise self._unexpected()

    def _call(self, name: Token) -> Node:
        self._expect("(")
        args: list[Node] = []
        with self._deeper():
            if not self._accept(")"):
                args.append(self._or())
                while self._accept(","):
                    args.append(self._or())
                self._expect(")")
        if name.value == "prop":
            if len(args) != 1 or not isinstance(args[0], Literal) or args[0].type != "text":
                raise FormulaError('prop needs the name of a property in quotes: prop("Name").')
            return self._made(Prop(str(args[0].value)))
        if name.value not in FUNCTIONS:
            raise FormulaError(f"There is no function {name.value}.")
        return self._made(Call(name.value, tuple(args)))

    # Helpers.

    def _peek(self) -> Token:
        return self._tokens[self._at]

    def _accept(self, *values: str) -> str | None:
        token = self._peek()
        if token.kind in ("op", "name") and token.value in values:
            self._at += 1
            # The words are another way to write the symbols.
            return {"and": "&&", "or": "||", "not": "!"}.get(token.value, token.value)
        return None

    def _expect(self, value: str) -> None:
        if self._accept(value) is None:
            raise self._unexpected(f"Expected {value!r}")

    def _unexpected(self, prefix: str = "Unexpected") -> FormulaError:
        token = self._peek()
        what = "the end" if token.kind == "end" else repr(token.value)
        return FormulaError(f"{prefix}: {what} at position {token.at + 1}.")

    def _made[NodeT: Node](self, node: NodeT) -> NodeT:
        self._nodes += 1
        if self._nodes > MAX_NODES:
            raise FormulaError("This formula is too long.")
        return node

    def _deeper(self) -> _Depth:
        return _Depth(self)


class _Depth:
    def __init__(self, parser: _Parser) -> None:
        self._parser = parser

    def __enter__(self) -> None:
        self._parser._depth += 1
        if self._parser._depth > MAX_DEPTH:
            raise FormulaError("This formula is nested too deeply.")

    def __exit__(self, *_: object) -> None:
        self._parser._depth -= 1


def parse(source: str) -> Node:
    if len(source) > MAX_SOURCE:
        raise FormulaError(f"A formula can have at most {MAX_SOURCE} characters.")
    if not source.strip():
        raise FormulaError("The formula is empty.")
    return _Parser(tokenize(source)).parse()


def references(node: Node) -> set[str]:
    """The names of the properties the formula uses."""
    return {child.name for child in _walk(node) if isinstance(child, Prop)}


def _walk(node: Node) -> Iterator[Node]:
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        if isinstance(current, Call):
            pending.extend(current.args)
        elif isinstance(current, Unary):
            pending.append(current.operand)
        elif isinstance(current, Binary):
            pending.extend((current.left, current.right))


_PROP = re.compile(r'prop\(\s*("(?:[^"\\]|\\.)*")\s*\)')


def rename_property(source: str, old: str, new: str) -> str:
    """Make a formula use the new name of a property."""

    def replace(match: re.Match[str]) -> str:
        try:
            name = _unquote(match.group(1))
        except FormulaError, StopIteration:
            return match.group()
        if name != old:
            return match.group()
        escaped = new.replace("\\", "\\\\").replace('"', '\\"')
        return f'prop("{escaped}")'

    return _PROP.sub(replace, source)


# --- Types ---

N, T, B, D, L = (
    FormulaType.NUMBER,
    FormulaType.TEXT,
    FormulaType.BOOLEAN,
    FormulaType.DATE,
    FormulaType.LIST,
)
_ANY = None  # Any type, in a parameter list.

type ParamType = FormulaType | tuple[FormulaType, ...] | None


@dataclass(frozen=True, slots=True)
class Function:
    params: tuple[ParamType, ...]
    # The type of the result, or how it follows from the types of the arguments.
    result: FormulaType | Callable[[Sequence[FormulaType]], FormulaType]
    run: Callable[..., Result]
    # How many of the last parameters can be left out.
    optional: int = 0
    # The last parameter can be repeated.
    variadic: bool = False
    # Called with None arguments too. Otherwise an empty argument gives an empty result.
    takes_empty: bool = False
    doc: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True)
class Compiled:
    node: Node
    type: FormulaType
    references: frozenset[str]

    def evaluate(self, values: Mapping[str, Result]) -> Result:
        """Raises FormulaError when it fails for this row, such as a division by zero."""
        result = _Evaluator(values).run(self.node)
        return _checked(result)


def compile_formula(source: str, types: Mapping[str, FormulaType]) -> Compiled:
    """`types` are the properties a formula can use, by name."""
    node = parse(source)
    return Compiled(node, _type_of(node, types), frozenset(references(node)))


def _type_of(node: Node, types: Mapping[str, FormulaType]) -> FormulaType:
    if isinstance(node, Literal):
        return node.type
    if isinstance(node, Prop):
        if node.name not in types:
            raise FormulaError(f'There is no property "{node.name}" that a formula can use.')
        return types[node.name]
    if isinstance(node, Unary):
        operand = _type_of(node.operand, types)
        expected = B if node.op == "!" else N
        if operand != expected:
            raise FormulaError(f"{node.op} needs a {expected}, not a {operand}.")
        return expected
    if isinstance(node, Binary):
        left, right = _type_of(node.left, types), _type_of(node.right, types)
        if node.op in ("&&", "||"):
            if left != B or right != B:
                raise FormulaError(f"{_WORDS[node.op]} needs two booleans.")
            return B
        if node.op in ("==", "!="):
            if left != right:
                raise FormulaError(f"A {left} cannot be compared with a {right}.")
            return B
        if node.op in _COMPARISONS:
            if left != right or left not in (N, T, D):
                raise FormulaError(f"{node.op} compares two numbers, texts or dates.")
            return B
        if node.op == "+" and T in (left, right):
            if not {left, right} <= {T, N}:
                raise FormulaError("+ adds numbers or joins texts.")
            return T
        if left != N or right != N:
            raise FormulaError(f"{node.op} needs two numbers.")
        return N
    function = FUNCTIONS[node.name]
    arguments = [_type_of(arg, types) for arg in node.args]
    _check_arguments(node.name, function, arguments)
    if callable(function.result):
        return function.result(arguments)
    return function.result


_WORDS = {"&&": "and", "||": "or"}


def _check_arguments(name: str, function: Function, arguments: Sequence[FormulaType]) -> None:
    params = function.params
    least = len(params) - function.optional
    if len(arguments) < least or (len(arguments) > len(params) and not function.variadic):
        count = f"{least}" if least == len(params) else f"{least} to {len(params)}"
        if function.variadic:
            count = f"at least {least}"
        raise FormulaError(f"{name} takes {count} arguments, not {len(arguments)}.")
    for index, argument in enumerate(arguments):
        expected = params[min(index, len(params) - 1)]
        allowed = (expected,) if isinstance(expected, FormulaType) else expected
        if allowed is not None and argument not in allowed:
            wanted = " or ".join(allowed)
            raise FormulaError(
                f"Argument {index + 1} of {name} must be a {wanted}, not a {argument}."
            )


# --- Evaluation ---


class _Evaluator:
    def __init__(self, values: Mapping[str, Result]) -> None:
        self._values = values
        self._steps = 0

    def run(self, node: Node) -> Result:
        self._steps += 1
        if self._steps > MAX_STEPS:
            raise FormulaError("This formula takes too many steps.")
        if isinstance(node, Literal):
            return node.value
        if isinstance(node, Prop):
            return self._values.get(node.name)
        if isinstance(node, Unary):
            value = self.run(node.operand)
            if node.op == "!":
                return not value
            return None if value is None else -_number(value)
        if isinstance(node, Binary):
            if node.op == "&&":
                return bool(self.run(node.left)) and bool(self.run(node.right))
            if node.op == "||":
                return bool(self.run(node.left)) or bool(self.run(node.right))
            return _binary(node.op, self.run(node.left), self.run(node.right))
        if node.name == "if":
            # Only the branch that is taken runs.
            condition = self.run(node.args[0])
            return self.run(node.args[1] if condition else node.args[2])
        function = FUNCTIONS[node.name]
        arguments = [self.run(arg) for arg in node.args]
        if not function.takes_empty and any(argument is None for argument in arguments):
            return None
        return _checked(function.run(*arguments))


def _binary(op: str, left: Result, right: Result) -> Result:
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op in _COMPARISONS:
        if left is None or right is None:
            return False
        compare: Callable[[Any, Any], bool] = _ORDER[op]
        return compare(_comparable(left), _comparable(right))
    if op == "+" and (isinstance(left, str) or isinstance(right, str)):
        return _text(left) + _text(right)
    if left is None or right is None:
        return None
    a, b = _number(left), _number(right)
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op in ("/", "%"):
        if b == 0:
            raise FormulaError("Division by zero.")
        return a / b if op == "/" else math.fmod(a, b)
    try:
        return math.pow(a, b)
    except (OverflowError, ValueError) as exc:
        raise FormulaError("The result of ^ is not a number.") from exc


_ORDER: dict[str, Callable[[Any, Any], bool]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


def _comparable(value: Result) -> float | str | datetime:
    if isinstance(value, bool | tuple):
        raise FormulaError("Only numbers, texts and dates can be compared.")
    assert value is not None  # noqa: S101
    return value


def _number(value: Result) -> float:
    if isinstance(value, bool) or not isinstance(value, float | int):
        raise FormulaError("Expected a number.")
    return float(value)


def _checked(value: Result) -> Result:
    if isinstance(value, float) and not math.isfinite(value):
        raise FormulaError("The result is not a finite number.")
    if isinstance(value, str) and len(value) > MAX_TEXT:
        raise FormulaError(f"A text can have at most {MAX_TEXT} characters.")
    if isinstance(value, tuple) and sum(map(len, value)) > MAX_TEXT:
        raise FormulaError("The list is too long.")
    return value


def format_number(value: float) -> str:
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.15g}"


def _text(value: Result) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float | int):
        return format_number(float(value))
    if isinstance(value, datetime):
        return _format_date(value, "YYYY-MM-DD" if _is_midnight(value) else "YYYY-MM-DD HH:mm")
    if isinstance(value, tuple):
        return ", ".join(value)
    return value


def _is_midnight(value: datetime) -> bool:
    return (value.hour, value.minute, value.second) == (0, 0, 0)


# --- Functions ---


def _round(value: float, digits: float = 0) -> float:
    places = int(digits)
    if not 0 <= places <= 10:
        raise FormulaError("round keeps 0 to 10 digits.")
    # Half away from zero, as people round by hand.
    factor = 10.0**places
    return math.copysign(math.floor(abs(value) * factor + 0.5) / factor, value)


def _sqrt(value: float) -> float:
    if value < 0:
        raise FormulaError("sqrt needs a number that is not negative.")
    return math.sqrt(value)


def _to_number(value: Result) -> Result:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, float | int):
        return float(value)
    if isinstance(value, datetime):
        return value.timestamp() * 1000
    if isinstance(value, tuple):
        return float(len(value))
    try:
        number = float(value.strip().replace(",", ""))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _length(value: Result) -> float:
    if value is None:
        return 0.0
    assert isinstance(value, str | tuple)  # noqa: S101
    return float(len(value))


def _contains(container: Result, part: Result) -> bool:
    if container is None or part is None:
        return False
    assert isinstance(part, str)  # noqa: S101
    if isinstance(container, tuple):
        return part in container
    assert isinstance(container, str)  # noqa: S101
    return part in container


def _slice(value: str, start: float, end: float | None = None) -> str:
    return value[int(start) : None if end is None else int(end)]


def _replace(value: str, find: str, replacement: str) -> str:
    if not find:
        return value
    # The result could grow with every match, so check the size first.
    if len(value) + value.count(find) * max(0, len(replacement) - len(find)) > MAX_TEXT:
        raise FormulaError(f"A text can have at most {MAX_TEXT} characters.")
    return value.replace(find, replacement)


def _join(values: tuple[str, ...], separator: str) -> str:
    return separator.join(values)


_UNITS = ("years", "months", "weeks", "days", "hours", "minutes")


def _unit(unit: str) -> str:
    if unit not in _UNITS:
        raise FormulaError(f"The unit must be one of {', '.join(_UNITS)}.")
    return unit


def _add_months(value: datetime, months: int) -> datetime:
    index = value.year * 12 + value.month - 1 + months
    year, month = divmod(index, 12)
    if not 1 <= year <= 9999:
        raise FormulaError("The date is out of range.")
    day = min(value.day, calendar.monthrange(year, month + 1)[1])
    return value.replace(year=year, month=month + 1, day=day)


def _date_add(value: datetime, amount: float, unit: str) -> datetime:
    whole = int(amount)
    try:
        match _unit(unit):
            case "years":
                return _add_months(value, whole * 12)
            case "months":
                return _add_months(value, whole)
            case "weeks":
                return value + timedelta(weeks=amount)
            case "days":
                return value + timedelta(days=amount)
            case "hours":
                return value + timedelta(hours=amount)
            case _:
                return value + timedelta(minutes=amount)
    except OverflowError as exc:
        raise FormulaError("The date is out of range.") from exc


def _date_subtract(value: datetime, amount: float, unit: str) -> datetime:
    return _date_add(value, -amount, unit)


def _date_between(end: datetime, start: datetime, unit: str) -> float:
    match _unit(unit):
        case "years" | "months":
            months = (end.year - start.year) * 12 + end.month - start.month
            # Not a whole month yet.
            end_in_month, start_in_month = (end.day, end.timetz()), (start.day, start.timetz())
            if months > 0 and end_in_month < start_in_month:
                months -= 1
            elif months < 0 and end_in_month > start_in_month:
                months += 1
            return float(int(months / 12) if unit == "years" else months)
        case "weeks":
            seconds = 7 * 86400
        case "days":
            seconds = 86400
        case "hours":
            seconds = 3600
        case _:
            seconds = 60
    return float(int((end - start).total_seconds() / seconds))


_DATE_TOKENS = re.compile(r"YYYY|MMMM|MMM|MM|DD|HH|mm|D|M")


def _format_date(value: datetime, pattern: str) -> str:
    def replace(match: re.Match[str]) -> str:
        return {
            "YYYY": f"{value.year:04d}",
            "MMMM": calendar.month_name[value.month],
            "MMM": calendar.month_abbr[value.month],
            "MM": f"{value.month:02d}",
            "M": str(value.month),
            "DD": f"{value.day:02d}",
            "D": str(value.day),
            "HH": f"{value.hour:02d}",
            "mm": f"{value.minute:02d}",
        }[match.group()]

    if len(pattern) > 100:
        raise FormulaError("The pattern is too long.")
    return _DATE_TOKENS.sub(replace, pattern)


def _parse_date(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _same(arguments: Sequence[FormulaType]) -> FormulaType:
    """The type of `if`: both branches must have the same one."""
    if arguments[1] != arguments[2]:
        raise FormulaError(
            f"Both results of if must have the same type, not {arguments[1]} and {arguments[2]}."
        )
    return arguments[1]


def _unused(*_: Result) -> Result:
    """`if` is evaluated by the evaluator itself, so that only one branch runs."""
    raise AssertionError


FUNCTIONS: dict[str, Function] = {
    # Logic
    "if": Function((B, _ANY, _ANY), _same, _unused, takes_empty=True),
    "empty": Function(
        (_ANY,), B, lambda value: value is None or value in ("", ()), takes_empty=True
    ),
    # Numbers
    "abs": Function((N,), N, abs),
    "ceil": Function((N,), N, lambda value: float(math.ceil(value))),
    "floor": Function((N,), N, lambda value: float(math.floor(value))),
    "round": Function((N, N), N, _round, optional=1),
    "sqrt": Function((N,), N, _sqrt),
    "sign": Function((N,), N, lambda value: float((value > 0) - (value < 0))),
    "pow": Function((N, N), N, lambda base, exponent: _binary("^", base, exponent)),
    "min": Function((N,), N, min, variadic=True),
    "max": Function((N,), N, max, variadic=True),
    "toNumber": Function((_ANY,), N, _to_number, takes_empty=True),
    # Texts
    "concat": Function(
        (T,), T, lambda *values: "".join(map(_text, values)), variadic=True, takes_empty=True
    ),
    "length": Function(((T, L),), N, _length, takes_empty=True),
    "lower": Function((T,), T, str.lower),
    "upper": Function((T,), T, str.upper),
    "trim": Function((T,), T, str.strip),
    "contains": Function(((T, L), T), B, _contains, takes_empty=True),
    "startsWith": Function((T, T), B, str.startswith),
    "endsWith": Function((T, T), B, str.endswith),
    "replace": Function((T, T, T), T, _replace),
    "slice": Function((T, N, N), T, _slice, optional=1),
    "format": Function((_ANY,), T, _text, takes_empty=True),
    "join": Function((L, T), T, _join),
    # Dates
    "dateAdd": Function((D, N, T), D, _date_add),
    "dateSubtract": Function((D, N, T), D, _date_subtract),
    "dateBetween": Function((D, D, T), N, _date_between),
    "formatDate": Function((D, T), T, _format_date),
    "parseDate": Function((T,), D, _parse_date),
    "year": Function((D,), N, lambda value: float(value.year)),
    "month": Function((D,), N, lambda value: float(value.month)),
    "day": Function((D,), N, lambda value: float(value.day)),
    # 1 is Monday, 7 is Sunday.
    "weekday": Function((D,), N, lambda value: float(value.isoweekday())),
    "hour": Function((D,), N, lambda value: float(value.hour)),
    "minute": Function((D,), N, lambda value: float(value.minute)),
}


def describe(value: Any) -> str:
    """A value as text, for showing related rows and lists."""
    return _text(value)
