"""AST node definitions for Android Blueprint (android.bp) files.

Mirrors the structure of the Go parser at
../android_build_blueprint/parser/ast.go. Provides the data model that the
parser fills in and that the CMake generator consumes.
"""

from __future__ import annotations

from typing import List, Optional, Union


class Position:
    """A source position. Subset of Go's text/scanner.Position."""

    __slots__ = ("filename", "offset", "line", "column")

    def __init__(self, filename: str = "", offset: int = 0, line: int = 1, column: int = 1):
        self.filename = filename
        self.offset = offset
        self.line = line
        self.column = column

    def is_valid(self) -> bool:
        return self.line > 0

    def __str__(self) -> str:
        if self.filename:
            return f"{self.filename}:{self.line}:{self.column}"
        return f"{self.line}:{self.column}"

    def __repr__(self) -> str:
        return f"Position({self.filename!r}, {self.offset}, {self.line}, {self.column})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Position):
            return NotImplemented
        return (
            self.filename == other.filename
            and self.offset == other.offset
            and self.line == other.line
            and self.column == other.column
        )

    def __hash__(self) -> int:
        return hash((self.filename, self.offset, self.line, self.column))


NO_POSITION = Position()


def end_pos(pos: Position, n: int) -> Position:
    """Return a position advanced by n columns/bytes from pos."""
    new = Position(pos.filename, pos.offset + n, pos.line, pos.column + n)
    return new


# Expression type enum (mirrors ast.go Type).
class ExprType:
    UNKNOWN = "unknown"
    BOOL = "bool"
    STRING = "string"
    INT64 = "int64"
    LIST = "list"
    MAP = "map"
    SELECT = "select"
    UNSET = "unset"


class Node:
    """Base class for all AST nodes with a position."""

    def pos(self) -> Position:
        raise NotImplementedError

    def end(self) -> Position:
        raise NotImplementedError


class Expression(Node):
    """Base class for expressions (values in properties / assignments)."""

    def kind(self) -> str:
        return ExprType.UNKNOWN

    def eval(self, scope: "Scope") -> "Expression":
        """Evaluate this expression against a variable scope.

        Default: literals evaluate to themselves. Subclasses override as
        needed (Variable, Operator, Map, List, Select).
        """
        return self

    def repr(self) -> str:
        """Render the expression back to Blueprints-like syntax (debug)."""
        raise NotImplementedError


class String(Expression):
    """A string literal. Both "..." and `...` unquote to the same node."""

    def __init__(self, value: str = "", literal_pos: Position = NO_POSITION):
        self.value = value
        self.literal_pos = literal_pos

    def pos(self) -> Position:
        return self.literal_pos

    def end(self) -> Position:
        return end_pos(self.literal_pos, len(self.value) + 2)

    def kind(self) -> str:
        return ExprType.STRING

    def repr(self) -> str:
        return _quote(self.value)

    def __repr__(self) -> str:
        return f"String({self.value!r})"


class Bool(Expression):
    def __init__(self, value: bool = False, token: str = "", literal_pos: Position = NO_POSITION):
        self.value = value
        self.token = token
        self.literal_pos = literal_pos

    def pos(self) -> Position:
        return self.literal_pos

    def end(self) -> Position:
        return end_pos(self.literal_pos, len(self.token))

    def kind(self) -> str:
        return ExprType.BOOL

    def repr(self) -> str:
        return "true" if self.value else "false"

    def __repr__(self) -> str:
        return f"Bool({self.value})"


class Int64(Expression):
    def __init__(self, value: int = 0, token: str = "", literal_pos: Position = NO_POSITION):
        self.value = value
        self.token = token
        self.literal_pos = literal_pos

    def pos(self) -> Position:
        return self.literal_pos

    def end(self) -> Position:
        return end_pos(self.literal_pos, len(self.token))

    def kind(self) -> str:
        return ExprType.INT64

    def repr(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Int64({self.value})"


class Property(Node):
    """A name: value pair inside a Map or Module."""

    def __init__(self):
        self.name: str = ""
        self.name_pos: Position = NO_POSITION
        self.colon_pos: Position = NO_POSITION
        self.value: Optional[Expression] = None

    def pos(self) -> Position:
        return self.name_pos

    def end(self) -> Position:
        return self.value.end() if self.value is not None else self.colon_pos

    def __repr__(self) -> str:
        return f"Property({self.name}={self.value!r})"


class List(Expression):
    def __init__(self):
        self.l_brace_pos: Position = NO_POSITION
        self.r_brace_pos: Position = NO_POSITION
        self.values: List[Expression] = []

    def pos(self) -> Position:
        return self.l_brace_pos

    def end(self) -> Position:
        return self.r_brace_pos

    def kind(self) -> str:
        return ExprType.LIST

    def eval(self, scope: "Scope") -> "Expression":
        new = List()
        new.l_brace_pos = self.l_brace_pos
        new.r_brace_pos = self.r_brace_pos
        new.values = [v.eval(scope) for v in self.values]
        return new

    def repr(self) -> str:
        return "[" + ", ".join(v.repr() for v in self.values) + "]"

    def __repr__(self) -> str:
        return f"List({self.values!r})"


class Map(Expression):
    def __init__(self):
        self.l_brace_pos: Position = NO_POSITION
        self.r_brace_pos: Position = NO_POSITION
        self.properties: List[Property] = []

    def pos(self) -> Position:
        return self.l_brace_pos

    def end(self) -> Position:
        return self.r_brace_pos

    def kind(self) -> str:
        return ExprType.MAP

    def eval(self, scope: "Scope") -> "Expression":
        new = Map()
        new.l_brace_pos = self.l_brace_pos
        new.r_brace_pos = self.r_brace_pos
        for prop in self.properties:
            np = Property()
            np.name = prop.name
            np.name_pos = prop.name_pos
            np.colon_pos = prop.colon_pos
            np.value = prop.value.eval(scope) if prop.value is not None else None
            new.properties.append(np)
        return new

    def get_property(self, name: str) -> Optional[Property]:
        for prop in self.properties:
            if prop.name == name:
                return prop
        return None

    def repr(self) -> str:
        body = ", ".join(f"{p.name}: {p.value.repr() if p.value else ''}" for p in self.properties)
        return "{" + body + "}"

    def __repr__(self) -> str:
        return f"Map({self.properties!r})"


class Variable(Expression):
    def __init__(self, name: str = "", name_pos: Position = NO_POSITION):
        self.name = name
        self.name_pos = name_pos

    def pos(self) -> Position:
        return self.name_pos

    def end(self) -> Position:
        return end_pos(self.name_pos, len(self.name))

    def eval(self, scope: "Scope") -> "Expression":
        assignment = scope.get(self.name)
        if assignment is None:
            raise BPError(f"undefined variable {self.name}", self.name_pos)
        assignment.referenced = True
        return assignment.value

    def repr(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return f"Variable({self.name!r})"


class Operator(Expression):
    """A binary operator. Only '+' is supported (concatenation)."""

    def __init__(self):
        self.lhs: Optional[Expression] = None
        self.rhs: Optional[Expression] = None
        self.op: str = "+"
        self.op_pos: Position = NO_POSITION

    def pos(self) -> Position:
        return self.lhs.pos() if self.lhs is not None else self.op_pos

    def end(self) -> Position:
        return self.rhs.end() if self.rhs is not None else self.op_pos

    def kind(self) -> str:
        t1 = self.lhs.kind() if self.lhs else ExprType.UNKNOWN
        t2 = self.rhs.kind() if self.rhs else ExprType.UNKNOWN
        if t1 == ExprType.UNKNOWN:
            return t2
        if t2 == ExprType.UNKNOWN:
            return t1
        if t1 != t2:
            return ExprType.UNKNOWN
        return t1

    def eval(self, scope: "Scope") -> "Expression":
        return _evaluate_operator(scope, self.op, self.lhs, self.rhs)

    def repr(self) -> str:
        l = self.lhs.repr() if self.lhs else ""
        r = self.rhs.repr() if self.rhs else ""
        return f"({l} {self.op} {r})"

    def __repr__(self) -> str:
        return f"Operator({self.lhs!r} {self.op} {self.rhs!r})"


class ConfigurableCondition:
    """A condition inside a select(...), e.g. arch("arm64")."""

    def __init__(self):
        self.position: Position = NO_POSITION
        self.function_name: str = ""
        self.args: List[String] = []

    def equals(self, other: "ConfigurableCondition") -> bool:
        if self.function_name != other.function_name:
            return False
        if len(self.args) != len(other.args):
            return False
        for a, b in zip(self.args, other.args):
            if a.value != b.value:
                return False
        return True

    def __repr__(self) -> str:
        args = ", ".join(_quote(a.value) for a in self.args)
        return f"{self.function_name}({args})"


class SelectPattern:
    def __init__(self):
        self.value: Optional[Expression] = None  # String or Bool
        self.binding: Variable = Variable()

    def pos(self) -> Position:
        if self.value is not None:
            return self.value.pos()
        return self.binding.name_pos


class SelectCase:
    def __init__(self):
        self.patterns: List[SelectPattern] = []
        self.colon_pos: Position = NO_POSITION
        self.value: Optional[Expression] = None  # may be UnsetProperty


class Select(Expression):
    """A select(...) expression. Evaluation is config-dependent; we capture
    the AST and, on eval, pick the 'default' branch when available so that
    generators have a concrete value to work with."""

    def __init__(self):
        self.keyword_pos: Position = NO_POSITION
        self.conditions: List[ConfigurableCondition] = []
        self.l_brace_pos: Position = NO_POSITION
        self.r_brace_pos: Position = NO_POSITION
        self.cases: List[SelectCase] = []
        self.append: Optional[Expression] = None

    def pos(self) -> Position:
        return self.keyword_pos

    def end(self) -> Position:
        return self.r_brace_pos

    def kind(self) -> str:
        if not self.cases:
            return ExprType.UNSET
        return ExprType.UNKNOWN

    def eval(self, scope: "Scope") -> "Expression":
        # Pick the default branch if present, else the first concrete value.
        chosen: Optional[Expression] = None
        for case in self.cases:
            for pat in case.patterns:
                if isinstance(pat.value, String) and pat.value.value == DEFAULT_BRANCH:
                    chosen = case.value
                    break
            if chosen is not None:
                break
        if chosen is None and self.cases:
            chosen = self.cases[0].value
        result = chosen if chosen is not None else UnsetProperty(self.r_brace_pos)
        if self.append is not None:
            result = _evaluate_operator(scope, "+", result, self.append)
        return result

    def repr(self) -> str:
        return "<select>"

    def __repr__(self) -> str:
        return f"Select({self.conditions!r})"


class UnsetProperty(Expression):
    """The 'unset' keyword used in select cases to remove a property."""

    def __init__(self, position: Position = NO_POSITION):
        self.position = position

    def pos(self) -> Position:
        return self.position

    def end(self) -> Position:
        return self.position

    def kind(self) -> str:
        return ExprType.UNSET

    def repr(self) -> str:
        return "unset"

    def __repr__(self) -> str:
        return "Unset"


class Assignment(Node):
    """A top-level variable assignment: name = expr  or  name += expr."""

    def __init__(self):
        self.name: str = ""
        self.name_pos: Position = NO_POSITION
        self.value: Optional[Expression] = None
        self.equals_pos: Position = NO_POSITION
        self.assigner: str = "="
        self.referenced: bool = False

    def pos(self) -> Position:
        return self.name_pos

    def end(self) -> Position:
        return self.value.end() if self.value is not None else self.equals_pos

    def __repr__(self) -> str:
        return f"Assignment({self.name} {self.assigner} {self.value!r})"


class Module(Node):
    """A module definition at the top level: type { ... }  or  type ( ... )."""

    def __init__(self):
        self.type: str = ""
        self.type_pos: Position = NO_POSITION
        self.map: Map = Map()
        self.compat: bool = False  # True if module used () instead of {}

    def pos(self) -> Position:
        return self.type_pos

    def end(self) -> Position:
        return self.map.end()

    def name(self) -> str:
        """The module's 'name' property value, or '' if absent."""
        prop = self.map.get_property("name")
        if prop is None or prop.value is None:
            return ""
        if isinstance(prop.value, String):
            return prop.value.value
        return prop.value.repr()

    def __repr__(self) -> str:
        return f"Module({self.type} {self.map!r})"


# A Definition is either an Assignment or a Module. We just store the node.
Definition = Union[Assignment, Module]


class Comment:
    def __init__(self, lines: List[str] = None, slash: Position = NO_POSITION):
        self.lines: List[str] = lines or []
        self.slash = slash

    def pos(self) -> Position:
        return self.slash

    def end(self) -> Position:
        pos = Position(self.slash.filename, self.slash.offset, self.slash.line, self.slash.column)
        for line in self.lines:
            pos.offset += len(line) + 1
            pos.column = len(line) + 1
        pos.line += len(self.lines) - 1
        return pos


class CommentGroup:
    def __init__(self):
        self.comments: List[Comment] = []

    def pos(self) -> Position:
        return self.comments[0].pos() if self.comments else NO_POSITION

    def end(self) -> Position:
        return self.comments[-1].end() if self.comments else NO_POSITION


class File:
    """The top-level container for a parsed Blueprints file."""

    def __init__(self):
        self.name: str = ""
        self.defs: List[Definition] = []
        self.comments: List[CommentGroup] = []


# Internal branch names used by select (mirrors ast.go constants).
DEFAULT_BRANCH = "__soong_conditions_default__"
ANY_BRANCH = "__soong_conditions_any__"


class BPError(Exception):
    """An error carrying a source position."""

    def __init__(self, message: str, pos: Position = NO_POSITION):
        super().__init__(f"{pos}: {message}" if pos.is_valid() else message)
        self.message = message
        self.pos = pos


# --------------------------------------------------------------------------- #
# Scope (variable resolution). Mirrors ast.go's Scope.
# --------------------------------------------------------------------------- #


class Scope:
    def __init__(self, parent: Optional["Scope"] = None):
        self._vars: dict = {}
        self._prevent_inheriting: set = set()
        self._parent = parent

    def handle_assignment(self, assignment: Assignment) -> None:
        """Process a top-level assignment, mirroring ast.go's HandleAssignment."""
        if assignment.assigner == "+=":
            if (
                self._parent is not None
                and assignment.name not in self._prevent_inheriting
                and self._parent.get(assignment.name) is not None
            ):
                raise BPError(
                    f'modified non-local variable "{assignment.name}" with +=',
                    assignment.name_pos,
                )
            old = self._vars.get(assignment.name)
            if old is None:
                raise BPError(
                    f'modified non-existent variable "{assignment.name}" with +=',
                    assignment.name_pos,
                )
            if old.referenced:
                raise BPError(
                    f'modified variable "{assignment.name}" with += after referencing',
                    assignment.name_pos,
                )
            old.value = _evaluate_operator(self, "+", old.value, assignment.value)
            return

        if assignment.assigner != "=":
            raise BPError(f"unknown assigner '{assignment.assigner}'", assignment.equals_pos)

        if assignment.name in self._vars:
            raise BPError(
                f"variable already set, previous assignment: {self._vars[assignment.name]}",
                assignment.name_pos,
            )
        if self._parent is not None and assignment.name not in self._prevent_inheriting:
            prev = self._parent.get(assignment.name)
            if prev is not None:
                raise BPError(
                    f"variable already set in inherited scope, previous assignment: {prev}",
                    assignment.name_pos,
                )
        # Evaluate the value against this scope so it can reference earlier
        # assignments in the same scope (matches Go's ParseAndEval).
        assignment.value = assignment.value.eval(self)
        self._vars[assignment.name] = assignment

    def get(self, name: str) -> Optional[Assignment]:
        if name in self._vars:
            return self._vars[name]
        if name in self._prevent_inheriting:
            return None
        return self._parent.get(name) if self._parent is not None else None

    def get_local(self, name: str) -> Optional[Assignment]:
        return self._vars.get(name)

    def dont_inherit(self, name: str) -> None:
        self._prevent_inheriting.add(name)

    def __repr__(self) -> str:
        names = sorted(self._vars.keys())
        return "\n".join(repr(self._vars[n]) for n in names)


# --------------------------------------------------------------------------- #
# Operator evaluation helper (mirrors evaluateOperator in ast.go).
# --------------------------------------------------------------------------- #


def _evaluate_operator(scope: "Scope", operator: str, left: Expression, right: Expression) -> Expression:
    if operator != "+":
        raise BPError(f"unknown operator {operator}")
    l = left.eval(scope) if left is not None else None
    r = right.eval(scope) if right is not None else None
    if l is None or r is None:
        raise BPError("operator on nil value")

    # Promote l to a select wrapper if r is a select (so we can append).
    if not isinstance(l, Select) and isinstance(r, Select):
        wrapper = Select()
        case = SelectCase()
        case.value = l
        wrapper.cases.append(case)
        l = wrapper

    # Copy l so we don't mutate the original.
    if isinstance(l, String):
        if not isinstance(r, String):
            raise BPError("cannot add string and non-string")
        return String(l.value + r.value, l.literal_pos)
    if isinstance(l, Int64):
        if not isinstance(r, Int64):
            raise BPError("cannot add int and non-int")
        return Int64(l.value + r.value, str(l.value + r.value), l.literal_pos)
    if isinstance(l, List):
        if not isinstance(r, List):
            raise BPError("cannot add list and non-list")
        out = List()
        out.l_brace_pos = l.l_brace_pos
        out.r_brace_pos = r.r_brace_pos
        out.values = list(l.values) + list(r.values)
        return out
    if isinstance(l, Map):
        if not isinstance(r, Map):
            raise BPError("cannot add map and non-map")
        out = _add_maps(scope, l.properties, r.properties)
        result = Map()
        result.l_brace_pos = l.l_brace_pos
        result.r_brace_pos = r.r_brace_pos
        result.properties = out
        return result
    if isinstance(l, Select):
        l.append = r
        return l
    raise BPError(f"operator '+' not supported on {l.kind()}")


def _add_maps(scope: Scope, map1: List[Property], map2: List[Property]) -> List[Property]:
    in_map1 = {p.name: p for p in map1}
    in_map2 = {p.name: p for p in map2}
    in_both = {name: in_map2[name] for name in in_map2 if name in in_map1}

    ret: List[Property] = []
    for p1 in map1:
        if p1.name in in_both:
            p2 = in_both[p1.name]
            np = Property()
            np.name = p1.name
            np.name_pos = p1.name_pos
            np.colon_pos = p1.colon_pos
            np.value = _evaluate_operator(scope, "+", p1.value, p2.value)
            ret.append(np)
        else:
            ret.append(p1)
    for p2 in map2:
        if p2.name not in in_both:
            ret.append(p2)
    return ret


def _quote(s: str) -> str:
    """Quote a string Go-style (used for repr/debug output)."""
    out = ['"']
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ord(ch) < 0x20:
            out.append(f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)
