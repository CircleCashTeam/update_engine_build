"""Command-line entry point. Run as `python -m bp2cmake`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import parse_and_eval, generate_cmake


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bp2cmake",
        description="Parse an Android Blueprint (android.bp) file and generate "
                    "a CMakeLists.txt.",
    )
    parser.add_argument("input", help="Path to an android.bp file.")
    parser.add_argument(
        "-o", "--output",
        help="Output CMakeLists.txt path. Defaults to CMakeLists.txt next to the input.",
        default=None,
    )
    parser.add_argument(
        "--project",
        help="CMake project name (default: android_bp_project).",
        default="android_bp_project",
    )
    parser.add_argument(
        "--no-eval",
        action="store_true",
        help="Skip variable/expression evaluation (parse only).",
    )
    parser.add_argument(
        "--print-ast",
        action="store_true",
        help="Print the parsed AST to stderr instead of generating CMake.",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Prefix prepended to all module-relative source/include paths "
             "(e.g. 'zlib/'). Auto-computed from the output path's directory "
             "relative to the input's directory when -o is in a different dir.",
    )
    parser.add_argument(
        "--fragment",
        action="store_true",
        help="Generate a CMake fragment (skip cmake_minimum_required / project), "
             "suitable for include() from a root CMakeLists.txt.",
    )
    args = parser.parse_args(argv)

    src_path = Path(args.input)
    if not src_path.is_file():
        print(f"error: input file not found: {src_path}", file=sys.stderr)
        return 2

    # Compute the source path prefix: when the generated cmake lives outside
    # the android.bp's directory, prefix module-relative paths so they resolve.
    out_path = Path(args.output) if args.output else src_path.parent / "CMakeLists.txt"
    if args.prefix is not None:
        source_prefix = args.prefix.replace("\\", "/")
    else:
        in_dir = src_path.resolve().parent
        out_dir = out_path.resolve().parent
        try:
            rel = out_dir.relative_to(in_dir)
            # output is inside the input dir -> no prefix (paths are at output level)
            source_prefix = ""
        except ValueError:
            import os
            rel = os.path.relpath(in_dir, out_dir).replace("\\", "/")
            source_prefix = "" if rel == "." else rel.rstrip("/") + "/"

    source = src_path.read_text(encoding="utf-8")
    # 处理顶层 `build = ["xxx.bp"]` 属性：把引用的 .bp 文件内容合并进来，
    # 这些文件通常定义源文件变量 / cc_defaults，被主文件模块引用。
    source = _merge_build_files(src_path, source)

    if args.no_eval:
        from . import parse
        f, errs = parse(str(src_path), source)
    else:
        f, errs = parse_and_eval(str(src_path), source)

    if errs:
        for e in errs:
            print(f"error: {e}", file=sys.stderr)
        return 1

    if args.print_ast:
        _print_ast(f, sys.stderr)
        return 0

    cmake = generate_cmake(f, project_name=args.project, source_prefix=source_prefix,
                           fragment=args.fragment)

    out_path.write_text(cmake, encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


def _merge_build_files(src_path: Path, source: str) -> str:
    """Merge files referenced by a top-level `build = [...]` property.

    Blueprint allows an Android.bp to pull in additional .bp files via a
    top-level assignment `build = ["foo.bp"]`. Those files are parsed in the
    same global scope (typically defining shared source lists / cc_defaults
    used by modules in the main file). We prepend their contents so variable
    definitions are available before the main file is evaluated.
    """
    try:
        from . import parse
        from .ast_nodes import Assignment
        f, errs = parse(str(src_path), source)
        if errs:
            return source
        build_files: list = []
        for d in f.defs:
            if isinstance(d, Assignment) and d.name == "build":
                build_files = _expr_strings(d.value)
                break
        if not build_files:
            return source
        parts = []
        for bf in build_files:
            p = src_path.parent / bf
            if not p.is_file():
                print(f"warning: build file not found: {p}", file=sys.stderr)
                continue
            parts.append(f"// === {bf} (merged by bp2cmake) ===\n"
                         + p.read_text(encoding="utf-8"))
        if not parts:
            return source
        print(f"info: merged build files: {', '.join(build_files)}",
              file=sys.stderr)
        return "\n".join(parts) + "\n" + source
    except Exception:
        # Fall back to the unmerged source on any parse hiccup.
        return source


def _expr_strings(v) -> list:
    """Extract plain string values from a parsed expression."""
    from .ast_nodes import List as BPList, String
    if isinstance(v, String):
        return [v.value]
    if isinstance(v, BPList):
        out = []
        for item in v.values:
            if isinstance(item, String):
                out.append(item.value)
        return out
    return []


def _print_ast(f, stream) -> None:
    """Dump a human-readable summary of the parsed File to `stream`."""
    print(f"File: {f.name}", file=stream)
    print(f"  {len(f.defs)} top-level definitions:", file=stream)
    for d in f.defs:
        from .ast_nodes import Assignment, Module
        if isinstance(d, Assignment):
            val_repr = d.value.repr() if d.value else "<none>"
            print(f"    Assignment {d.name} {d.assigner} {val_repr}", file=stream)
        elif isinstance(d, Module):
            print(f"    Module {d.type} '{d.name()}' (compat={d.compat}):",
                  file=stream)
            for p in d.map.properties:
                v = p.value.repr() if p.value else "<none>"
                print(f"      {p.name}: {v}", file=stream)


if __name__ == "__main__":
    raise SystemExit(main())
