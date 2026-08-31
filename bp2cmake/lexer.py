"""Lexer / tokenizer for Android Blueprint (android.bp) files.

Produces a stream of tokens consumed by the recursive-descent parser in
parser.py. Mirrors the behaviour of Go's text/scanner as used by the
reference parser at ../android_build_blueprint/parser/parser.go.

Token kinds:
  IDENT   - identifier (e.g. module type, property name, true/false, select)
  INT     - integer literal (value is the textual form, e.g. "-5")
  STRING  - string literal, already unquoted (value is the decoded text)
  PUNCT   - a single punctuation character (value is the character)
            '+' '=' '{' '}' '(' ')' '[' ']' ',' ':' '-'   (and '+=' handled in parser)
  EOF     - end of input

Comments (// line and /* block */) are consumed and skipped; they are not
emitted as tokens. This is a deliberate simplification over the Go parser,
which collects comments into CommentGroups for pretty-printing. Skipping
comments does not affect CMake generation.
"""

from __future__ import annotations

from typing import Iterator, List

from .ast_nodes import Position


# Token kinds.
IDENT = "IDENT"
INT = "INT"
STRING = "STRING"
PUNCT = "PUNCT"
EOF = "EOF"

# Punctuation that the lexer emits as single-character PUNCT tokens. The
# two-character '+=' operator is recognized contextually by the parser from
# a '+' followed by '=' (Blueprints only uses '+=' for assignment, which the
# parser handles at the definition level).
_PUNCT_CHARS = set("+-={}()[],:")


class Token:
    __slots__ = ("kind", "value", "pos")

    def __init__(self, kind: str, value: str, pos: Position):
        self.kind = kind
        self.value = value
        self.pos = pos

    def __repr__(self) -> str:
        return f"Token({self.kind}, {self.value!r}, {self.pos})"


class LexError(Exception):
    """Raised on unrecoverable lexer errors. Carries a position."""


class Lexer:
    def __init__(self, source: str, filename: str = ""):
        self.src = source
        self.filename = filename
        # Lexer state. We operate on a Python str (decoded) view; positions are
        # in bytes to match Go's scanner.Position semantics (offset/column).
        # For ASCII sources (the common case for android.bp) byte and char
        # offsets coincide. Non-ASCII bytes are counted as their UTF-8 length.
        self._i = 0  # character index into self.src
        self._offset = 0  # byte offset
        self._line = 1
        self._col = 1  # byte column, 1-based

    # -- position helpers --------------------------------------------------- #

    def _pos(self) -> Position:
        return Position(self.filename, self._offset, self._line, self._col)

    def _advance(self, ch: str) -> None:
        """Advance the position counters by one character."""
        blen = len(ch.encode("utf-8"))
        self._offset += blen
        if ch == "\n":
            self._line += 1
            self._col = 1
        else:
            self._col += blen
        self._i += 1

    # -- main entry --------------------------------------------------------- #

    def tokens(self) -> List[Token]:
        """Tokenize the entire source, returning a list ending with an EOF token."""
        out: List[Token] = []
        while True:
            tok = self._next_token()
            out.append(tok)
            if tok.kind == EOF:
                break
        return out

    def iter_tokens(self) -> Iterator[Token]:
        """Yield tokens lazily (useful for streaming parsers)."""
        while True:
            tok = self._next_token()
            yield tok
            if tok.kind == EOF:
                return

    # -- token production --------------------------------------------------- #

    def _next_token(self) -> Token:
        self._skip_space_and_comments()
        if self._i >= len(self.src):
            return Token(EOF, "", self._pos())

        ch = self.src[self._i]

        # Identifier: [a-zA-Z_][a-zA-Z0-9_]*
        if ch.isalpha() or ch == "_":
            return self._scan_ident()

        # Integer: [0-9]+  (a leading '-' is handled by the parser to support
        # negative integers; the lexer emits '-' as PUNCT and digits as INT,
        # matching the Go parser's parseIntValue which accepts '-' separately).
        if ch.isdigit():
            return self._scan_int()

        # String literals.
        if ch == '"':
            return self._scan_quoted_string()
        if ch == "`":
            return self._scan_raw_string()

        # Punctuation.
        if ch in _PUNCT_CHARS:
            pos = self._pos()
            self._advance(ch)
            return Token(PUNCT, ch, pos)

        raise LexError(f"{self._pos()}: invalid character {ch!r}")

    def _scan_ident(self) -> Token:
        pos = self._pos()
        start = self._i
        while self._i < len(self.src):
            ch = self.src[self._i]
            if ch.isalnum() or ch == "_":
                self._advance(ch)
            else:
                break
        return Token(IDENT, self.src[start:self._i], pos)

    def _scan_int(self) -> Token:
        pos = self._pos()
        start = self._i
        while self._i < len(self.src) and self.src[self._i].isdigit():
            self._advance(self.src[self._i])
        return Token(INT, self.src[start:self._i], pos)

    def _scan_quoted_string(self) -> Token:
        """Scan a double-quoted Go-style string literal and decode escapes."""
        pos = self._pos()
        # Skip opening quote.
        self._advance('"')
        out: List[str] = []
        while True:
            if self._i >= len(self.src):
                raise LexError(f"{pos}: unterminated string literal")
            ch = self.src[self._i]
            if ch == '"':
                self._advance('"')
                break
            if ch == "\n":
                raise LexError(f"{self._pos()}: newline in string literal")
            if ch == "\\":
                self._advance("\\")
                if self._i >= len(self.src):
                    raise LexError(f"{pos}: unterminated escape sequence")
                esc = self.src[self._i]
                out.append(self._decode_escape(esc, pos))
            else:
                out.append(ch)
                self._advance(ch)
        return Token(STRING, "".join(out), pos)

    def _scan_raw_string(self) -> Token:
        """Scan a backtick raw string literal (no escapes, newlines kept)."""
        pos = self._pos()
        self._advance("`")
        out: List[str] = []
        while True:
            if self._i >= len(self.src):
                raise LexError(f"{pos}: unterminated raw string literal")
            ch = self.src[self._i]
            if ch == "`":
                self._advance("`")
                break
            out.append(ch)
            self._advance(ch)
        return Token(STRING, "".join(out), pos)

    def _decode_escape(self, esc: str, startPos: Position) -> str:
        """Decode a Go escape sequence (the char after the backslash)."""
        if esc in ("n", "t", "r", "\\", '"', "a", "b", "f", "v"):
            self._advance(esc)
            simple = {
                "n": "\n", "t": "\t", "r": "\r", "\\": "\\",
                '"': '"', "a": "\a", "b": "\b", "f": "\f", "v": "\v",
            }
            return simple[esc]
        if esc == "x" or esc == "u" or esc == "U":
            return self._decode_hex_escape(esc, startPos)
        if esc.isdigit():
            return self._decode_octal_escape(startPos)
        raise LexError(f"{self._pos()}: unknown escape sequence \\{esc}")

    def _decode_hex_escape(self, esc: str, startPos: Position) -> str:
        n = {"x": 2, "u": 4, "U": 8}[esc]
        self._advance(esc)
        digits = ""
        for _ in range(n):
            if self._i >= len(self.src) or self.src[self._i] not in "0123456789abcdefABCDEF":
                raise LexError(f"{startPos}: bad hex escape")
            digits += self.src[self._i]
            self._advance(self.src[self._i])
        return chr(int(digits, 16))

    def _decode_octal_escape(self, startPos: Position) -> str:
        digits = ""
        for _ in range(3):
            if self._i < len(self.src) and self.src[self._i] in "01234567":
                digits += self.src[self._i]
                self._advance(self.src[self._i])
            else:
                break
        if not digits:
            raise LexError(f"{startPos}: bad octal escape")
        return chr(int(digits, 8))

    def _skip_space_and_comments(self) -> None:
        while self._i < len(self.src):
            ch = self.src[self._i]
            if ch in " \t\r\n":
                self._advance(ch)
            elif ch == "/" and self._i + 1 < len(self.src) and self.src[self._i + 1] == "/":
                self._skip_line_comment()
            elif ch == "/" and self._i + 1 < len(self.src) and self.src[self._i + 1] == "*":
                self._skip_block_comment()
            else:
                break

    def _skip_line_comment(self) -> None:
        # Assumes current char is the first '/'.
        while self._i < len(self.src) and self.src[self._i] != "\n":
            self._advance(self.src[self._i])
        # newline (if any) is consumed by the outer space loop

    def _skip_block_comment(self) -> None:
        # Assumes current char is the first '/' of '/*'.
        self._advance("/")  # /
        self._advance("*")  # *
        while self._i < len(self.src):
            ch = self.src[self._i]
            if ch == "*" and self._i + 1 < len(self.src) and self.src[self._i + 1] == "/":
                self._advance("*")
                self._advance("/")
                return
            self._advance(ch)
        raise LexError(f"{self._pos()}: unterminated block comment")
