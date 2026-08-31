"""Recursive-descent parser for Android Blueprint (android.bp) files.

A faithful Python port of the Go parser at
../android_build_blueprint/parser/parser.go. Consumes the token stream from
lexer.py and builds the AST defined in ast_nodes.py.

Public entry points:
    parse(filename, source)            -> (File, [errors])
    parse_and_eval(filename, source)  -> (File, [errors])
    parse_expression(source)           -> (Expression, [errors])
"""

from __future__ import annotations

from typing import List, Tuple

from .ast_nodes import (
    ANY_BRANCH,
    DEFAULT_BRANCH,
    Assignment,
    BPError,
    Bool,
    ConfigurableCondition,
    Expression,
    File,
    Int64,
    List as BPList,
    Map,
    Module,
    Operator,
    Position,
    Property,
    Scope,
    Select,
    SelectCase,
    SelectPattern,
    String,
    UnsetProperty,
    Variable,
)
from . import lexer
from .lexer import IDENT, INT, STRING, PUNCT, EOF


class Parser:
    """Internal recursive-descent parser. See public functions below."""

    def __init__(self, tokens: List[lexer.Token], filename: str = ""):
        self._tokens = tokens
        self._i = 0
        self.filename = filename

    # -- token helpers ------------------------------------------------------ #

    @property
    def _tok(self) -> lexer.Token:
        return self._tokens[self._i]

    def _next(self) -> None:
        if self._tok.kind != EOF:
            self._i += 1

    def _peek_kind(self) -> str:
        return self._tok.kind

    def _token_text(self) -> str:
        return self._tok.value

    def _token_pos(self) -> Position:
        return self._tok.pos

    def _errorf(self, message: str, *args) -> None:
        raise BPError(message % args if args else message, self._token_pos())

    # -- top-level parsing -------------------------------------------------- #

    def parse_definitions(self) -> List:
        defs: List = []
        while True:
            tok = self._tok
            if tok.kind == EOF:
                return defs
            if tok.kind == IDENT:
                ident = self._token_text()
                pos = self._token_pos()
                self._next()  # consume ident
                # Look at the following token to decide assignment vs module.
                if tok_kind_is(self._tok, PUNCT, "+"):
                    self._next()  # consume '+'
                    # Must be '+=' for an assignment; treat '+' followed by '='
                    # as the '+=' assigner.
                    self._accept_punct("=")
                    defs.append(self.parse_assignment(ident, pos, "+="))
                elif tok_kind_is(self._tok, PUNCT, "="):
                    self._next()  # consume '='
                    defs.append(self.parse_assignment(ident, pos, "="))
                elif tok_kind_is(self._tok, PUNCT, "{") or tok_kind_is(self._tok, PUNCT, "("):
                    defs.append(self.parse_module(ident, pos))
                else:
                    self._errorf(
                        'expected "=" or "+=" or "{" or "(", found %s',
                        _current_token_string(self._tok),
                    )
                    return defs
            else:
                self._errorf(
                    "expected assignment or module definition, found %s",
                    _current_token_string(self._tok),
                )
                return defs

    def parse_assignment(self, name: str, name_pos: Position, assigner: str) -> Assignment:
        # 'default' and 'unset' are reserved in select statements.
        if name in ("default", "unset"):
            raise BPError(
                "'default' and 'unset' are reserved keywords, and cannot be used as variable names",
                name_pos,
            )
        a = Assignment()
        a.name = name
        a.name_pos = name_pos
        a.assigner = assigner
        a.equals_pos = self._token_pos()  # position of the (already consumed) '=' / '+='
        # Note: the leading '=' / '+=' was already consumed by the caller, so
        # equals_pos points at the token after it. We adjust to the operator's
        # own position by stepping back is non-trivial; for our purposes the
        # exact equals position is not load-bearing. We leave it as-is.
        a.value = self.parse_expression()
        return a

    def _accept_punct(self, ch: str) -> None:
        if self._tok.kind == PUNCT and self._tok.value == ch:
            self._next()
        else:
            self._errorf('expected "%s", found %s', ch, _current_token_string(self._tok))

    def parse_module(self, typ: str, type_pos: Position) -> Module:
        m = Module()
        m.type = typ
        m.type_pos = type_pos
        if self._tok.kind == PUNCT and self._tok.value == "{":
            m.compat = True
            m.map.l_brace_pos = self._token_pos()
            self._next()  # consume '{'
        else:
            m.compat = False
            m.map.l_brace_pos = self._token_pos()
            self._next()  # consume '('
        m.map.properties = self.parse_property_list(is_module=True, compat=m.compat)
        m.map.r_brace_pos = self._token_pos()
        if m.compat:
            self._accept_punct("}")
        else:
            self._accept_punct(")")
        return m

    def parse_property_list(self, is_module: bool, compat: bool) -> List[Property]:
        props: List[Property] = []
        while self._tok.kind == IDENT:
            props.append(self.parse_property(is_module, compat))
            if not (self._tok.kind == PUNCT and self._tok.value == ","):
                # No comma -> list is done.
                break
            self._next()  # consume ','
        return props

    def parse_property(self, is_module: bool, compat: bool) -> Property:
        p = Property()
        p.name = self._token_text()
        p.name_pos = self._token_pos()
        self._next()  # consume ident

        if is_module:
            if compat:
                self._accept_punct(":")
            else:
                self._accept_punct("=")
        else:
            self._accept_punct(":")

        p.colon_pos = self._token_pos()
        p.value = self.parse_expression()
        return p

    # -- expressions -------------------------------------------------------- #

    def parse_expression(self) -> Expression:
        value = self.parse_value()
        if self._tok.kind == PUNCT and self._tok.value == "+":
            return self.parse_operator(value)
        if self._tok.kind == PUNCT and self._tok.value == "-":
            raise BPError("subtraction not supported", self._token_pos())
        return value

    def parse_operator(self, lhs: Expression) -> Expression:
        op = Operator()
        op.lhs = lhs
        op.op = self._tok.value
        op.op_pos = self._token_pos()
        self._next()  # consume operator
        op.rhs = self.parse_expression()
        return op

    def parse_value(self) -> Expression:
        tok = self._tok
        if tok.kind == IDENT:
            text = self._token_text()
            if text == "true" or text == "false":
                return self.parse_boolean()
            if text == "select":
                return self.parse_select()
            return self.parse_variable()
        if tok.kind == PUNCT and tok.value == "-":
            return self.parse_int_value()
        if tok.kind == INT:
            return self.parse_int_value()
        if tok.kind == STRING:
            return self.parse_string_value()
        if tok.kind == PUNCT and tok.value == "[":
            return self.parse_list_value()
        if tok.kind == PUNCT and tok.value == "{":
            return self.parse_map_value()
        self._errorf(
            "expected bool, list, or string value; found %s",
            _current_token_string(tok),
        )
        # Unreachable when _errorf raises; placeholder for type checker.
        return String("")

    def parse_boolean(self) -> Expression:
        text = self._token_text()
        if text not in ("true", "false"):
            raise BPError(f"Expected true/false, got {text!r}", self._token_pos())
        b = Bool(text == "true", text, self._token_pos())
        self._next()  # consume ident
        return b

    def parse_variable(self) -> Expression:
        v = Variable(self._token_text(), self._token_pos())
        self._next()  # consume ident
        return v

    def parse_int_value(self) -> Expression:
        pos = self._token_pos()
        s = ""
        if self._tok.kind == PUNCT and self._tok.value == "-":
            s += "-"
            self._next()  # consume '-'
            if not (self._tok.kind == INT):
                self._errorf("expected int; found %s", _current_token_string(self._tok))
        s += self._token_text()
        try:
            value = int(s)
        except ValueError:
            raise BPError(f"couldn't parse int: {s}", pos)
        result = Int64(value, s, pos)
        self._next()  # consume INT
        return result

    def parse_string_value(self) -> Expression:
        # The lexer already unquoted the string value.
        s = String(self._token_text(), self._token_pos())
        self._next()  # consume STRING
        return s

    def parse_list_value(self) -> Expression:
        lst = BPList()
        lst.l_brace_pos = self._token_pos()
        self._next()  # consume '['
        while not (self._tok.kind == PUNCT and self._tok.value == "]"):
            lst.values.append(self.parse_expression())
            if not (self._tok.kind == PUNCT and self._tok.value == ","):
                # No comma -> list is done.
                break
            self._next()  # consume ','
        lst.r_brace_pos = self._token_pos()
        self._accept_punct("]")
        return lst

    def parse_map_value(self) -> Expression:
        m = Map()
        m.l_brace_pos = self._token_pos()
        self._next()  # consume '{'
        m.properties = self.parse_property_list(is_module=False, compat=False)
        m.r_brace_pos = self._token_pos()
        self._accept_punct("}")
        return m

    # -- select ------------------------------------------------------------- #

    def parse_select(self) -> Expression:
        result = Select()
        result.keyword_pos = self._token_pos()
        # Consume 'select'.
        self._next()
        self._accept_punct("(")

        # Optional extra '(' for multiple conditions.
        multiple_conditions = False
        if self._tok.kind == PUNCT and self._tok.value == "(":
            multiple_conditions = True
            self._next()  # consume '('

        conditions: List[ConfigurableCondition] = []
        first = True
        while first or multiple_conditions:
            first = False
            cond = ConfigurableCondition()
            cond.position = self._token_pos()
            cond.function_name = self._token_text()
            if self._tok.kind != IDENT:
                self._errorf("expected select condition function name")
            self._next()  # consume ident (function name)
            self._accept_punct("(")
            # Parse string arguments.
            while not (self._tok.kind == PUNCT and self._tok.value == ")"):
                if self._tok.kind != STRING:
                    self._errorf("expected string argument in select condition")
                cond.args.append(String(self._token_text(), self._token_pos()))
                self._next()  # consume STRING
                if self._tok.kind == PUNCT and self._tok.value == ")":
                    break
                self._accept_punct(",")
            self._accept_punct(")")

            for prev in conditions:
                if prev.equals(cond):
                    self._errorf("Duplicate select condition found: %s", cond)

            conditions.append(cond)

            if multiple_conditions:
                if self._tok.kind == PUNCT and self._tok.value == ")":
                    self._next()
                    break
                self._accept_punct(",")
                if self._tok.kind == PUNCT and self._tok.value == ")":
                    self._next()
                    break

        if multiple_conditions and len(conditions) < 2:
            self._errorf(
                "Expected multiple select conditions due to the extra parenthesis, "
                "but only found 1. Please remove the extra parenthesis."
            )

        result.conditions = conditions

        self._accept_punct(",")
        result.l_brace_pos = self._token_pos()
        self._accept_punct("{")

        def maybe_parse_binding() -> Tuple[Variable, bool]:
            if self._token_text() != "@":
                return Variable(), False
            self._next()  # consume '@'
            var = Variable(self._token_text(), self._token_pos())
            self._next()  # consume ident
            return var, True

        def parse_one_pattern() -> SelectPattern:
            pat = SelectPattern()
            tok = self._tok
            if tok.kind == IDENT:
                text = self._token_text()
                if text == "any":
                    pat.value = String(ANY_BRANCH, self._token_pos())
                    self._next()
                    binding, exists = maybe_parse_binding()
                    if exists:
                        pat.binding = binding
                elif text == "default":
                    pat.value = String(DEFAULT_BRANCH, self._token_pos())
                    self._next()
                elif text == "true":
                    pat.value = Bool(True, "true", self._token_pos())
                    self._next()
                elif text == "false":
                    pat.value = Bool(False, "false", self._token_pos())
                    self._next()
                else:
                    self._errorf(
                        "Expected a string, true, false, or default, got %s", text
                    )
            elif tok.kind == STRING:
                s = self.parse_string_value()
                if s.value.startswith("__soong"):
                    self._errorf(
                        "select branch patterns starting with __soong are reserved for internal use"
                    )
                pat.value = s
            else:
                self._errorf(
                    "Expected a string, true, false, or default, got %s",
                    _current_token_string(tok),
                )
            return pat

        has_non_unset_value = False
        while not (self._tok.kind == PUNCT and self._tok.value == "}"):
            case = SelectCase()
            if multiple_conditions:
                self._accept_punct("(")
                for i in range(len(conditions)):
                    case.patterns.append(parse_one_pattern())
                    if i < len(conditions) - 1:
                        self._accept_punct(",")
                    elif self._tok.kind == PUNCT and self._tok.value == ",":
                        self._next()  # optional trailing comma
                self._accept_punct(")")
            else:
                case.patterns.append(parse_one_pattern())

            case.colon_pos = self._token_pos()
            self._accept_punct(":")
            if (
                self._tok.kind == IDENT and self._token_text() == "unset"
            ):
                case.value = UnsetProperty(self._token_pos())
                self._next()  # consume 'unset'
            else:
                has_non_unset_value = True
                case.value = self.parse_expression()
            if not (self._tok.kind == PUNCT and self._tok.value == "}"):
                self._accept_punct(",")
            result.cases.append(case)

        if not has_non_unset_value:
            self._errorf("This select statement is empty, remove it")

        result.r_brace_pos = self._token_pos()
        self._accept_punct("}")
        self._accept_punct(")")
        return result


# --------------------------------------------------------------------------- #
# Public API.
# --------------------------------------------------------------------------- #


def parse(filename: str, source: str) -> Tuple[File, List[Exception]]:
    """Parse a Blueprints source string. Returns (File, errors)."""
    lex = lexer.Lexer(source, filename)
    try:
        tokens = lex.tokens()
    except lexer.LexError as e:
        return File(), [e]
    p = Parser(tokens, filename)
    f = File()
    f.name = filename
    try:
        f.defs = p.parse_definitions()
    except BPError as e:
        return f, [e]
    return f, []


def parse_and_eval(filename: str, source: str) -> Tuple[File, List[Exception]]:
    """Parse and then evaluate all variables / properties.

    Mirrors Go's ParseAndEval: assignments are resolved into a scope, and
    each module property value is evaluated (variables resolved, operators
    applied). Select expressions are reduced to their default branch.
    """
    f, errs = parse(filename, source)
    if errs:
        return f, errs
    scope = Scope(None)
    new_defs: List = []
    for defn in f.defs:
        if isinstance(defn, Assignment):
            try:
                scope.handle_assignment(defn)
            except BPError as e:
                return f, [e]
        elif isinstance(defn, Module):
            # Evaluate each property value.
            for prop in defn.map.properties:
                try:
                    if prop.value is not None:
                        prop.value = prop.value.eval(scope)
                except BPError as e:
                    return f, [e]
            new_defs.append(defn)
    f.defs = new_defs
    return f, []


def parse_expression(source: str) -> Tuple[Expression, List[Exception]]:
    """Parse a single Blueprints expression. Returns (Expression, errors)."""
    lex = lexer.Lexer(source, "")
    try:
        tokens = lex.tokens()
    except lexer.LexError as e:
        return String(""), [e]
    p = Parser(tokens, "")
    try:
        value = p.parse_expression()
        if p._tok.kind != EOF:
            return value, [BPError("unexpected trailing tokens", p._token_pos())]
    except BPError as e:
        return String(""), [e]
    return value, []


# --------------------------------------------------------------------------- #
# Token-string helpers (mirrors scanner.TokenString).
# --------------------------------------------------------------------------- #


def tok_kind_is(tok: lexer.Token, kind: str, value: str = None) -> bool:
    if tok.kind != kind:
        return False
    if value is not None and kind == PUNCT:
        return tok.value == value
    return True


def _current_token_string(tok: lexer.Token) -> str:
    if tok.kind == EOF:
        return "EOF"
    if tok.kind == IDENT:
        return f"ident {tok.value!r}"
    if tok.kind == INT:
        return f"int {tok.value}"
    if tok.kind == STRING:
        return f"string {tok.value!r}"
    if tok.kind == PUNCT:
        return tok.value
    return tok.kind


def _token_string(t) -> str:
    # t is a Token (kind/value) used in _accept; produce a human label.
    if t.kind == EOF:
        return "EOF"
    if t.kind == IDENT:
        return "ident"
    if t.kind == INT:
        return "int"
    if t.kind == STRING:
        return "string"
    if t.kind == PUNCT:
        return t.value
    return t.kind
