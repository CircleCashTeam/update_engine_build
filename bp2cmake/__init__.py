"""bp2cmake - a Python parser for Android Blueprint (android.bp) files that
generates CMakeLists.txt files.

Public API:
    parse(filename, source)            -> (File, [errors])
    parse_and_eval(filename, source)  -> (File, [errors])
    generate_cmake(file)              -> str
"""

from .ast_nodes import (
    Assignment,
    Bool,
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
    String,
    Variable,
    BPError,
)
from .parser import parse, parse_and_eval, parse_expression
from .cmake_gen import generate_cmake, CMakeGenerator

__all__ = [
    "Assignment", "Bool", "Expression", "File", "Int64", "BPList", "Map",
    "Module", "Operator", "Position", "Property", "Scope", "Select",
    "String", "Variable", "BPError",
    "parse", "parse_and_eval", "parse_expression",
    "generate_cmake", "CMakeGenerator",
]
