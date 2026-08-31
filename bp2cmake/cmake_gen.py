"""CMake generator: converts a parsed android.bp File into a CMakeLists.txt.

Module-type mapping (Soong -> CMake):

    cc_library / cc_library_shared  -> add_library(name SHARED ...)
    cc_library_static               -> add_library(name STATIC ...)
    cc_library_headers              -> add_library(name INTERFACE ...)
    cc_binary / cc_binary_host      -> add_executable(name ...)
    cc_defaults                     -> inlined into consuming modules
    filegroup                       -> set(var) + add_custom_target(SOURCES ...)
    cc_prebuilt_library_shared      -> add_library(name SHARED IMPORTED)
    other                           -> comment + add_custom_target placeholder

Key features beyond simple property mapping:

  * defaults resolution: a module's `defaults: ["x"]` references are inlined
    (srcs/cflags/include_dirs/arch/target merged) into the consuming module,
    mirroring Soong's property extension. This is what makes `libz` (whose
    srcs live in `libz_defaults`) actually track its source files.

  * architecture handling: an `arch: { arm, arm64, x86, x86_64, ... }` map is
    emitted as a mutually-exclusive `if/elseif` chain keyed on
    CMAKE_SYSTEM_PROCESSOR and CMAKE_SIZEOF_VOID_P. The `neon` sub-map under
    `arm` is gated on a __ARM_NEON feature check.

  * target/platform handling: a `target: { android_x86, windows, ... }` map
    is emitted as separate `if()` blocks keyed on CMAKE_SYSTEM_NAME / ANDROID.

  * source path prefixing: when the generated cmake lives outside the
    android.bp's directory, source/include paths are prefixed so they resolve
    correctly (e.g. generating root-level zlib.cmake from zlib/Android.bp
    prefixes paths with "zlib/").
"""

from __future__ import annotations

import os
from typing import List, Optional

from .ast_nodes import (
    Bool,
    Expression,
    File,
    Int64,
    List as BPList,
    Map,
    Module,
    Operator,
    Property,
    Select,
    String,
    UnsetProperty,
    Variable,
)


# --------------------------------------------------------------------------- #
# Architecture / target -> CMake condition mappings.
# --------------------------------------------------------------------------- #

# Mutually exclusive arch conditions. Order matters for the if/elseif chain.
_ARCH_ORDER = ["arm", "arm64", "riscv64", "x86", "x86_64", "mips", "mips64"]
_ARCH_CONDITIONS = {
    "arm":    '(CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^arm")',
    "arm64":  '(CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)")',
    "riscv64": '(CMAKE_SYSTEM_PROCESSOR MATCHES "^riscv64")',
    "x86":    '(CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(i[3-6]86|x86)$")',
    "x86_64": '(CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64)")',
    "mips":   '(CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^mips")',
    "mips64": '(CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^mips64")',
}

# Target conditions are independent (a target can combine platform + arch).
_TARGET_CONDITIONS = {
    "android":        'ANDROID',
    "android_arm":    'ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^arm")',
    "android_arm64":  'ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)")',
    "android_x86":    'ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^i?86")',
    "android_x86_64": 'ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64)")',
    "android_mips":   'ANDROID AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^mips") AND (CMAKE_SIZEOF_VOID_P EQUAL 4)',
    "android_mips64": 'ANDROID AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^mips64") AND (CMAKE_SIZEOF_VOID_P EQUAL 8)',
    "linux_arm":      '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^arm")',
    "linux_arm64":    '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)")',
    "linux_x86":      '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 4) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(i[3-6]86|x86)$")',
    "linux_x86_64":   '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID AND (CMAKE_SIZEOF_VOID_P EQUAL 8) AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64)")',
    "linux_bionic":   'ANDROID',  # bionic is Android's libc
    "linux_riscv64":  '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^riscv64")',
    "darwin_arm64":   '(CMAKE_SYSTEM_NAME STREQUAL "Darwin") AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)")',
    "darwin_x86_64":  '(CMAKE_SYSTEM_NAME STREQUAL "Darwin") AND (CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64)")',
    "linux":          '(CMAKE_SYSTEM_NAME STREQUAL "Linux") AND NOT ANDROID',
    "darwin":         'CMAKE_SYSTEM_NAME STREQUAL "Darwin"',
    "windows":        'WIN32',
    "host":           'TRUE',  # host tools build everywhere; refine as needed
}

# Property name -> emission kind.
_LIST_PROPS = {
    "srcs", "exclude_src", "cflags", "cppflags", "conlyflags", "asflags",
    "ldflags", "include_dirs", "local_include_dirs", "export_include_dirs",
    "static_libs", "shared_libs", "whole_static_libs", "system_shared_libs",
    "header_libs", "deps", "defaults", "generated_headers", "generated_sources",
}

# Module-relative (prefixable) path properties vs AOSP source-root-relative ones.
_PREFIXED_PATH_PROPS = {"srcs", "local_include_dirs", "export_include_dirs"}
_ROOT_RELATIVE_PATH_PROPS = {"include_dirs"}

NEON_VAR = "BP_HAVE_ARM_NEON"

# Module types that map to a real (compilable / linkable) CMake target.
_REAL_TYPES = {
    "cc_library", "cc_library_shared", "cc_library_static",
    "cc_library_headers", "cc_binary", "cc_binary_host",
    "cc_prebuilt_library_shared", "cc_object",
}
# Module types that carry only metadata and produce no CMake target at all.
_METADATA_TYPES = {"license", "package", "ndk_headers", "ndk_library"}


class CMakeGenerator:
    """Generates a CMakeLists.txt string from a parsed Blueprints File."""

    def __init__(self, file: File, project_name: str = "android_bp_project",
                 cmake_min_version: str = "3.14", source_prefix: str = "",
                 fragment: bool = False):
        self.file = file
        self.project_name = project_name
        self.cmake_min_version = cmake_min_version
        self.source_prefix = source_prefix
        self.fragment = fragment
        self._lines: List[str] = []
        self._indent = 0
        # Index cc_defaults modules for inlining.
        self._defaults_by_name = {
            m.name(): m for m in file.defs
            if isinstance(m, Module) and m.type == "cc_defaults"
        }
        # Index genrule modules for generated_headers lookup.
        self._genrule_by_name = {
            m.name(): m for m in file.defs
            if isinstance(m, Module) and m.type == "genrule"
        }
        self._needs_neon_check = False
        # Module classification (filled by _classify()).
        self._real_names = set()       # names that produce a real CMake target
        self._utility_names = set()    # names that produce a UTILITY placeholder
        self._no_target_names = set()  # names that produce no target at all
        # Names that must not appear in target_link_libraries: UTILITY
        # placeholders (can't be linked) and metadata/defaults (no target).
        self._skip_link_names = set()
        # Names that must not appear in add_dependencies: only metadata/defaults
        # (no target emitted). UTILITY placeholders DO exist as targets and are
        # valid add_dependencies operands (just not linkable).
        self._skip_dep_names = set()

    # -- public ----------------------------------------------------------- #

    def generate(self) -> str:
        self._classify()
        if not self.fragment:
            self._emit_header()
            self._emit(f'cmake_minimum_required(VERSION {self.cmake_min_version})')
            self._emit(f'project({self.project_name} LANGUAGES {self._project_languages()})')
            self._emit("")

        # Decide whether NEON detection is needed by scanning effective maps.
        self._needs_neon_check = self._any_neon_block()
        if self._needs_neon_check:
            self._emit("# ---- ARM NEON feature detection ----")
            self._emit("include(CheckCSourceCompiles)")
            self._emit("check_c_source_compiles([==[")
            self._emit("#if defined(__ARM_NEON)")
            self._emit("int main(void) { return 0; }")
            self._emit("#else")
            self._emit("#error")
            self._emit("#endif")
            self._emit(f"]==] {NEON_VAR})")
            self._emit("")

        

        for defn in self.file.defs:
            if isinstance(defn, Module):
                if defn.type == "cc_defaults":
                    self._emit(f"# cc_defaults '{defn.name()}' "
                               f"inlined into modules that reference it")
                    self._emit("")
                    continue
                self._emit_module(defn)
                self._emit("")

        return "\n".join(self._lines) + "\n"

    # -- classification --------------------------------------------------- #

    def _classify(self) -> None:
        """Pre-scan all modules to classify target names.

        Populates _real_names / _utility_names / _no_target_names so that:
          * collision-prone placeholders can be suppressed when an unknown
            module shares its name with a real target,
          * link/dependency references to non-compilable / non-existent
            targets can be filtered out of target_link_libraries.

        AOSP frequently reuses a name across module types (e.g. both
        `cc_library { name: "libz" }` and `ndk_library { name: "libz" }`);
        the real target wins and the others emit no target.
        """
        for m in self.file.defs:
            if not isinstance(m, Module):
                continue
            name = m.name()
            if not name:
                continue
            if m.type in _REAL_TYPES:
                self._real_names.add(name)
            elif m.type in _METADATA_TYPES or m.type == "cc_defaults":
                self._no_target_names.add(name)
            else:
                # filegroup, java_*, proto, android_app, and anything else
                # unknown -> INTERFACE placeholder (linkable).
                self._utility_names.add(name)
        # Names that must not be passed to target_link_libraries: only
        # metadata / defaults (no target emitted at all). INTERFACE placeholders
        # ARE valid targets and can be linked.
        self._skip_link_names = self._no_target_names - self._real_names
        # Names that must not be passed to add_dependencies: only metadata /
        # defaults (no target emitted at all). UTILITY placeholders DO exist as
        # targets (add_custom_target) and are valid add_dependencies operands.
        self._skip_dep_names = self._no_target_names - self._real_names

    # -- header / helpers ------------------------------------------------- #

    def _emit(self, line: str = "") -> None:
        if line:
            self._lines.append("    " * self._indent + line)
        else:
            self._lines.append("")

    def _emit_block(self, line: str) -> None:
        self._lines.append("    " * self._indent + line)

    def _emit_header(self) -> None:
        self._emit("# Auto-generated CMakeLists.txt from android.bp")
        self._emit("# Do not edit by hand; regenerate with bp2cmake.")
        if self.source_prefix:
            self._emit(f'# Source paths are prefixed with "{self.source_prefix}"')
        self._emit("# Note: include_dirs are AOSP source-root-relative and are")
        self._emit("#       emitted verbatim; adjust if your layout differs.")
        self._emit("")

    def _project_languages(self) -> str:
        has_c = False
        has_cxx = False
        for m in self.file.defs:
            if not isinstance(m, Module):
                continue
            for src in _get_property_strings(m.map, "srcs"):
                ext = os.path.splitext(src)[1].lower()
                if ext in (".c", ".s", ".S"):
                    has_c = True
                elif ext in (".cc", ".cpp", ".cxx", ".c++"):
                    has_cxx = True
        if has_c and has_cxx:
            return "C CXX"
        if has_cxx:
            return "CXX"
        if has_c:
            return "C"
        return "CXX"

    def _any_neon_block(self) -> bool:
        for m in self.file.defs:
            if not isinstance(m, Module) or m.type == "cc_defaults":
                # cc_defaults' arch/neon is inlined into consumers; still scan
                # it so the NEON check is emitted when needed.
                if isinstance(m, Module):
                    eff = self._effective_map(m)
                    if self._map_has_neon(eff):
                        return True
                continue
            eff = self._effective_map(m)
            if self._map_has_neon(eff):
                return True
        return False

    def _map_has_neon(self, m: Map) -> bool:
        arch_prop = m.get_property("arch")
        if arch_prop is None or not isinstance(arch_prop.value, Map):
            return False
        for ap in arch_prop.value.properties:
            if isinstance(ap.value, Map) and ap.value.get_property("neon") is not None:
                return True
        return False

    # -- defaults resolution (inlining) ---------------------------------- #

    def _effective_map(self, module: Module) -> Map:
        """Return a fresh Map with `defaults` inlined into the module.

        Merge semantics (approximating Soong property extension):
          * Lists are concatenated: defaults' values first, then module's own.
          * Maps (arch/target) are recursively merged (per sub-key).
          * Scalars: later source wins (defaults applied in order, then module
            on top), so the module's own scalar overrides a default's.
          * `name` and `defaults` properties are not merged; the result keeps
            the module's own `name`.
        """
        result = Map()
        defaults_prop = module.map.get_property("defaults")
        if defaults_prop is not None:
            for name_expr in _expr_to_strings(defaults_prop.value):
                d = self._defaults_by_name.get(name_expr)
                if d is None:
                    continue
                d_eff = self._effective_map(d)
                for prop in d_eff.properties:
                    if prop.name in ("name", "defaults"):
                        continue
                    self._merge_property_into(result, prop)
        for prop in module.map.properties:
            if prop.name == "defaults":
                continue
            self._merge_property_into(result, _copy_property(prop))
        # Ensure name is preserved.
        if result.get_property("name") is None:
            name_prop = module.map.get_property("name")
            if name_prop is not None:
                result.properties.insert(0, _copy_property(name_prop))
        result.l_brace_pos = module.map.l_brace_pos
        result.r_brace_pos = module.map.r_brace_pos
        return result

    def _merge_property_into(self, dest: Map, src_prop: Property) -> None:
        existing = dest.get_property(src_prop.name)
        if existing is None:
            dest.properties.append(_copy_property(src_prop))
            return
        existing.value = self._merge_values(existing.value, src_prop.value)

    def _merge_values(self, base: Optional[Expression],
                      addition: Optional[Expression]) -> Optional[Expression]:
        if base is None:
            return _copy_expression(addition) if addition is not None else None
        if addition is None:
            return base
        if isinstance(base, BPList) and isinstance(addition, BPList):
            merged = BPList()
            merged.l_brace_pos = base.l_brace_pos
            merged.r_brace_pos = addition.r_brace_pos
            merged.values = list(base.values) + [_copy_expression(v)
                                                 for v in addition.values]
            return merged
        if isinstance(base, Map) and isinstance(addition, Map):
            merged = Map()
            merged.l_brace_pos = base.l_brace_pos
            merged.r_brace_pos = addition.r_brace_pos
            for p in base.properties:
                merged.properties.append(_copy_property(p))
            for p in addition.properties:
                self._merge_property_into(merged, p)
            return merged
        # Scalars or type mismatch: addition wins.
        return _copy_expression(addition)

    # -- module dispatch -------------------------------------------------- #

    def _emit_module(self, m: Module) -> None:
        mtype = m.type
        eff = self._effective_map(m)
        name = m.name()
        if not name:
            self._emit(f"# skipped {mtype} module without a name")
            return

        enabled = _get_property_bool(eff, "enabled")
        if enabled is False:
            self._emit(f"# {mtype} '{name}' is disabled (enabled: false); skipped")
            return

        if mtype in ("cc_library", "cc_library_static"):
            self._emit_cc_library(eff, name, kind="STATIC")
        elif mtype == "cc_library_shared":
            self._emit_cc_library(eff, name, kind="SHARED")
        elif mtype == "cc_library_headers":
            self._emit_header_library(eff, name)
        elif mtype in ("cc_binary", "cc_binary_host"):
            self._emit_binary(eff, name, is_host=(mtype == "cc_binary_host"))
        elif mtype == "filegroup":
            self._emit_filegroup(eff, name)
        elif mtype == "cc_object":
            self._emit_cc_object(eff, name)
        elif mtype == "cc_prebuilt_library_shared":
            self._emit_prebuilt_shared(eff, name)
        elif mtype == "genrule":
            self._emit_genrule(eff, name)
        elif mtype in ("license", "package", "ndk_headers", "ndk_library"):
            self._emit(f"# module type '{mtype}' ('{name}') is metadata; skipped")
        else:
            self._emit_unknown(eff, name, mtype)

    # -- per-type emitters ------------------------------------------------ #

    def _emit_cc_object(self, eff: Map, name: str) -> None:
        """cc_object -> add_library(name OBJECT ...).

        Soong cc_object produces a collection of object files consumed via
        whole_static_libs / static_libs. CMake OBJECT libraries are the direct
        equivalent and can be linked into other targets (CMake >= 3.12).
        """
        srcs = _get_property_strings(eff, "srcs")
        exclude = set(_get_property_strings(eff, "exclude_src"))
        srcs = [s for s in srcs if s not in exclude]
        real_srcs, mod_refs = _split_srcs(srcs)
        _skip_ext = {".proto", ".aidl", ".py", ".java"}
        concrete_srcs = []
        glob_srcs = []
        skipped_srcs = []
        for s in real_srcs:
            if "*" in s or "?" in s:
                glob_srcs.append(s)
            elif os.path.splitext(s)[1].lower() in _skip_ext:
                skipped_srcs.append(s)
            else:
                concrete_srcs.append(s)
        if concrete_srcs:
            self._emit(f"add_library({name} OBJECT")
            self._indent += 1
            for src in concrete_srcs:
                self._emit(self._quote_path(src, prefixed=True))
            self._indent -= 1
            self._emit(")")
        else:
            dummy = f"${{CMAKE_CURRENT_BINARY_DIR}}/_{name}_dummy.c"
            self._emit(f"file(WRITE \"{dummy}\" \"\")")
            self._emit(f"add_library({name} OBJECT \"{dummy}\")")
        for s in glob_srcs:
            self._emit(f"# [glob] {self._prefixed_path(s, prefixed=True)}")
        for s in skipped_srcs:
            self._emit(f"# [skip] {self._prefixed_path(s, prefixed=True)}")
        self._emit_src_module_refs(name, mod_refs)
        self._emit_common_properties(eff, name)
        self._emit_arch_target_blocks(eff, name)

    def _emit_cc_library(self, eff: Map, name: str, kind: str) -> None:
        srcs = _get_property_strings(eff, "srcs")
        exclude = set(_get_property_strings(eff, "exclude_src"))
        srcs = [s for s in srcs if s not in exclude]
        real_srcs, mod_refs = _split_srcs(srcs)
        # Filter out glob patterns and non-compilable extensions.
        _skip_ext = {".proto", ".aidl", ".py", ".java"}
        concrete_srcs = []
        glob_srcs = []
        skipped_srcs = []
        for s in real_srcs:
            if "*" in s or "?" in s:
                glob_srcs.append(s)
            elif os.path.splitext(s)[1].lower() in _skip_ext:
                skipped_srcs.append(s)
            else:
                concrete_srcs.append(s)
        if concrete_srcs:
            self._emit(f"add_library({name} {kind}")
            self._indent += 1
            for src in concrete_srcs:
                self._emit(self._quote_path(src, prefixed=True))
            self._indent -= 1
            self._emit(")")
        else:
            # No real source files (only globs, protos, or module refs).
            # CMake requires at least one source, so create a dummy file.
            dummy = f"${{CMAKE_CURRENT_BINARY_DIR}}/_{name}_dummy.c"
            self._emit(f"file(WRITE \"{dummy}\" \"\")")
            self._emit(f"add_library({name} {kind} \"{dummy}\")")
        for s in glob_srcs:
            self._emit(f"# [glob] {self._prefixed_path(s, prefixed=True)}")
        for s in skipped_srcs:
            self._emit(f"# [skip] {self._prefixed_path(s, prefixed=True)}")
        # AOSP module names already carry the "lib" prefix; suppress CMake's
        # default prefix so libz -> libz.so (not liblibz.so).
        self._emit(f'set_target_properties({name} PROPERTIES PREFIX "")')
        self._emit_src_module_refs(name, mod_refs)
        self._emit_common_properties(eff, name)
        self._emit_arch_target_blocks(eff, name)

    def _emit_header_library(self, eff: Map, name: str) -> None:
        self._emit(f"add_library({name} INTERFACE)")
        # header-only 库的所有 include 目录都以 INTERFACE 暴露，
        # 这样通过 header_libs / target_link_libraries 链接它的目标
        # 会自动获得头文件搜索路径。
        inc: List[str] = []
        # 计算 AOSP 源码根路径前缀
        aosp_root = ""
        if self.source_prefix:
            parts = self.source_prefix.strip("/").split("/")
            if len(parts) >= 2:
                aosp_root = parts[0] + "/"
        # include_dirs 是 AOSP 源码根相对路径，加上 AOSP 根前缀。
        for d in _get_property_strings(eff, "include_dirs"):
            q = self._quote_path(aosp_root + d, prefixed=False)
            if q not in inc:
                inc.append(q)
        # export_include_dirs / local_include_dirs 是模块相对路径。
        for d in _get_property_strings(eff, "export_include_dirs"):
            q = self._quote_path(d, prefixed=True)
            if q not in inc:
                inc.append(q)
        for d in _get_property_strings(eff, "local_include_dirs"):
            q = self._quote_path(d, prefixed=True)
            if q not in inc:
                inc.append(q)
        # generated_headers / export_generated_headers 引用的 genrule：
        # 头文件位于模块根目录，暴露模块根 "." 以便 #include "absl/..."。
        gen_headers = _get_property_strings(eff, "generated_headers")
        export_gen = _get_property_strings(eff, "export_generated_headers")
        if self.source_prefix and (gen_headers or export_gen):
            root = self._quote_path(".", prefixed=True)
            if root not in inc:
                inc.append(root)
        # 模块根目录总加入，支持 #include "subdir/header.h" 风格。
        if self.source_prefix:
            root = self._quote_path(".", prefixed=True)
            if root not in inc:
                inc.append(root)
        if inc:
            self._emit(f"target_include_directories({name} INTERFACE "
                       f"{' '.join(inc)})")
        self._emit_interface_links(eff, name)

    def _emit_binary(self, eff: Map, name: str, is_host: bool = False) -> None:
        srcs = _get_property_strings(eff, "srcs")
        exclude = set(_get_property_strings(eff, "exclude_src"))
        srcs = [s for s in srcs if s not in exclude]
        real_srcs, mod_refs = _split_srcs(srcs)
        # Filter out glob patterns and non-compilable extensions.
        _skip_ext = {".proto", ".aidl", ".py", ".java"}
        concrete_srcs = []
        glob_srcs = []
        skipped_srcs = []
        for s in real_srcs:
            if "*" in s or "?" in s:
                glob_srcs.append(s)
            elif os.path.splitext(s)[1].lower() in _skip_ext:
                skipped_srcs.append(s)
            else:
                concrete_srcs.append(s)
        if concrete_srcs:
            self._emit(f"add_executable({name}")
            self._indent += 1
            for src in concrete_srcs:
                self._emit(self._quote_path(src, prefixed=True))
            self._indent -= 1
            self._emit(")")
        else:
            # No real source files; create a dummy file to satisfy CMake.
            dummy = f"${{CMAKE_CURRENT_BINARY_DIR}}/_{name}_dummy.c"
            self._emit(f"file(WRITE \"{dummy}\" \"\")")
            self._emit(f"add_executable({name} \"{dummy}\")")
        for s in glob_srcs:
            self._emit(f"# [glob] {self._prefixed_path(s, prefixed=True)}")
        for s in skipped_srcs:
            self._emit(f"# [skip] {self._prefixed_path(s, prefixed=True)}")
        self._emit_src_module_refs(name, mod_refs)
        self._emit_common_properties(eff, name)
        self._emit_arch_target_blocks(eff, name)
        if is_host:
            self._emit(f"# '{name}' is a host tool")
        # multilib (both 32/64) - emit a comment if present.
        if _get_property_strings(eff, "multilib") or \
                _get_property(eff, "compile_multilib") is not None:
            self._emit(f"# '{name}' requests multilib 'both'; build 32/64 "
                       f"variants via separate CMake configurations")

    def _emit_filegroup(self, eff: Map, name: str) -> None:
        srcs = _get_property_strings(eff, "srcs")
        real_srcs, mod_refs = _split_srcs(srcs)
        if real_srcs:
            # Filter out glob patterns (containing * or ?) - CMake's
            # add_custom_target SOURCES does not expand globs.
            concrete_srcs = [s for s in real_srcs
                             if "*" not in s and "?" not in s]
            if concrete_srcs:
                joined = " ".join(self._quote_path(s, prefixed=True) for s in concrete_srcs)
                self._emit(f"set({name}_SOURCES {joined})")
            for s in real_srcs:
                if "*" in s or "?" in s:
                    self._emit(f"# [glob] {self._prefixed_path(s, prefixed=True)}")
        self._emit(f"add_custom_target({name})")
        # filegroup-to-filegroup references: ensure build ordering.
        self._emit_src_module_refs(name, mod_refs)

    def _emit_prebuilt_shared(self, eff: Map, name: str) -> None:
        self._emit(f"# prebuilt shared library '{name}'")
        self._emit(f"add_library({name} SHARED IMPORTED)")
        export_includes = _get_property_strings(eff, "export_include_dirs")
        if export_includes:
            inc = " ".join(self._quote_path(d, prefixed=True) for d in export_includes)
            self._emit(f"set_target_properties({name} PROPERTIES "
                       f"INTERFACE_INCLUDE_DIRECTORIES {inc})")

    def _emit_genrule(self, eff: Map, name: str) -> None:
        """genrule -> add_custom_command + add_custom_target.

        Soong genrule runs a shell command to produce output files from inputs.
        Maps to CMake's add_custom_command(OUTPUT ...) + add_custom_target(...).
        """
        srcs = _get_property_strings(eff, "srcs")
        out = _get_property_strings(eff, "out")
        cmd = _get_property_strings(eff, "cmd")
        tools = _get_property_strings(eff, "tools")
        real_srcs, mod_refs = _split_srcs(srcs)
        self._emit(f"# genrule '{name}'")
        if out:
            prefixed_out = " ".join(
                self._quote_path(o, prefixed=True) for o in out
            )
            prefixed_srcs = " ".join(
                self._quote_path(s, prefixed=True) for s in real_srcs
            )
            self._emit(f"# Soong genrule: {name}")
            self._emit(f"#   srcs: {prefixed_srcs}")
            self._emit(f"#   out:  {prefixed_out}")
            if tools:
                self._emit(f"#   tools: {' '.join(tools)}")
            if cmd:
                import re as _re
                cmake_cmd = cmd[0]
                # Replace Soong placeholders with CMake equivalents.
                cmake_cmd = cmake_cmd.replace("$(genDir)", "${CMAKE_CURRENT_BINARY_DIR}")
                cmake_cmd = cmake_cmd.replace("$(out)", "${CMAKE_CURRENT_BINARY_DIR}")
                # Replace $(location src) with the actual source path.
                for src in real_srcs:
                    cmake_cmd = cmake_cmd.replace(
                        f"$(location {src})",
                        self._prefixed_path(src, prefixed=True),
                    )
                # Replace $(location tool) with just the tool name (assume in PATH).
                for tool in tools:
                    cmake_cmd = cmake_cmd.replace(
                        f"$(location {tool})", tool
                    )
                # Fallback for any remaining $(location ...)
                cmake_cmd = _re.sub(r'\$\(location\s+(\S+)\)', r'\1', cmake_cmd)
                # Replace newlines with literal \n so the comment stays on one line.
                cmake_cmd = cmake_cmd.replace("\n", "\\n")
                cmake_cmd = cmake_cmd.replace("\r", "\\r")
                self._emit(f"#   cmd:  {cmake_cmd}")
            self._emit(f"# NOTE: genrule '{name}' requires manual translation "
                       f"to add_custom_command / add_custom_target")
            import re as _re
            cmake_cmd_safe = cmd[0] if cmd else ""
            # Escape newlines and other special chars for CMake string.
            cmake_cmd_safe = cmake_cmd_safe.replace("\\", "\\\\")
            cmake_cmd_safe = cmake_cmd_safe.replace("\"", "\\\"")
            cmake_cmd_safe = cmake_cmd_safe.replace("\n", "\\n")
            cmake_cmd_safe = cmake_cmd_safe.replace("\r", "\\r")
            cmake_cmd_safe = cmake_cmd_safe.replace("\t", "\\t")
            self._emit(f"set({name}_SOONG_CMD \"{cmake_cmd_safe}\")")
            self._emit(f"add_custom_target({name})")
        else:
            self._emit(f"# genrule '{name}' has no 'out' property; "
                       f"emitted as a placeholder")
            self._emit(f"add_custom_target({name})")
        self._emit_src_module_refs(name, mod_refs)

    def _emit_unknown(self, eff: Map, name: str, mtype: str) -> None:
        # Unknown module types (java_*, proto, android_app, ...) are emitted
        # as a placeholder so that other targets referencing them by
        # name still resolve. We use INTERFACE library instead of
        # add_custom_target so that target_link_libraries works.
        if name in self._real_names:
            # A real target of the same name exists; skip the placeholder to
            # avoid a duplicate-target definition error.
            self._emit(f"# module type '{mtype}' for '{name}' collides with a "
                       f"real target of the same name; placeholder skipped")
            return
        self._emit(f"# unsupported module type '{mtype}' for '{name}'; "
                    f"emitted as an INTERFACE placeholder")
        self._emit(f"add_library({name} INTERFACE)")
        # 暴露 include 目录，让链接它的目标自动获得头文件搜索路径。
        # 计算 AOSP 源码根路径前缀
        aosp_root = ""
        if self.source_prefix:
            parts = self.source_prefix.strip("/").split("/")
            if len(parts) >= 2:
                aosp_root = parts[0] + "/"
        inc: List[str] = []
        for d in _get_property_strings(eff, "include_dirs"):
            q = self._quote_path(aosp_root + d, prefixed=False)
            if q not in inc:
                inc.append(q)
        for d in _get_property_strings(eff, "export_include_dirs"):
            q = self._quote_path(d, prefixed=True)
            if q not in inc:
                inc.append(q)
        for d in _get_property_strings(eff, "local_include_dirs"):
            q = self._quote_path(d, prefixed=True)
            if q not in inc:
                inc.append(q)
        if self.source_prefix and (inc or eff.get_property("export_include_dirs")):
            root = self._quote_path(".", prefixed=True)
            if root not in inc:
                inc.append(root)
        if inc:
            self._emit(f"target_include_directories({name} INTERFACE "
                       f"{' '.join(inc)})")
        for prop in eff.properties:
            if prop.name == "name" or prop.value is None:
                continue
            vals = _expr_to_strings(prop.value)
            if vals:
                self._emit(f"# {name}.{prop.name} = {' '.join(vals)}")

    # -- common property emission ----------------------------------------- #

    def _emit_common_properties(self, eff: Map, name: str) -> None:
        self._emit_compile_options(eff, name)
        self._emit_include_dirs(eff, name)
        self._emit_link_libraries(eff, name)
        self._emit_link_options(eff, name)
        self._emit_metadata_properties(eff, name)

    def _emit_compile_options(self, eff: Map, name: str) -> None:
        cflags = _get_property_strings(eff, "cflags")
        cppflags = _get_property_strings(eff, "cppflags")
        conlyflags = _get_property_strings(eff, "conlyflags")
        if cflags:
            self._emit_options(name, "PRIVATE", cflags)
        if cppflags:
            self._emit_options(name, "PRIVATE", cppflags, lang="CXX")
        if conlyflags:
            self._emit_options(name, "PRIVATE", conlyflags, lang="C")
        compile_flags = _get_property_strings(eff, "compile_flags")
        if compile_flags:
            self._emit_options(name, "PRIVATE", compile_flags)
        rtti = _get_property_bool(eff, "rtti")
        if rtti is True:
            self._emit_options(name, "PRIVATE", ["-frtti"])
        elif rtti is False:
            self._emit_options(name, "PRIVATE", ["-fno-rtti"])

    def _emit_options(self, name: str, scope: str, flags: List[str],
                      lang: Optional[str] = None) -> None:
        joined = " ".join(self._quote_flag(f) for f in flags)
        if lang:
            self._emit(f"target_compile_options({name} {scope} "
                       f"$<$<COMPILE_LANGUAGE:{lang}>:{joined}>)")
        else:
            self._emit(f"target_compile_options({name} {scope} {joined})")

    def _emit_include_dirs(self, eff: Map, name: str) -> None:
        pub = _get_property_strings(eff, "include_dirs")      # root-relative (AOSP root)
        export = _get_property_strings(eff, "export_include_dirs")  # module-rel
        priv = _get_property_strings(eff, "local_include_dirs")      # module-rel
        # 计算 AOSP 源码根路径前缀：source_prefix 是第一级路径组件。
        # e.g. "platform/external/bsdiff/" -> AOSP root = "platform/"
        aosp_root = ""
        if self.source_prefix:
            parts = self.source_prefix.strip("/").split("/")
            if len(parts) >= 2:
                aosp_root = parts[0] + "/"
        # generated_headers / export_generated_headers: look up the referenced
        # genrule and pull in its export_include_dirs.
        gen_headers = _get_property_strings(eff, "generated_headers")
        export_gen = _get_property_strings(eff, "export_generated_headers")
        for ref in set(gen_headers + export_gen):
            gr = self._genrule_by_name.get(ref)
            if gr is None:
                continue
            # The genrule copies headers from the module directory to an
            # output directory (e.g. "my_include_dir"). The source headers
            # exist in the module tree, so we add the module root (".") as an
            # include directory to resolve #include "absl/..." paths.
            if self.source_prefix and "." not in export:
                export.append(".")
        if pub:
            # include_dirs 是 AOSP 源码根相对路径；需要加上 AOSP 根前缀。
            inc = " ".join(
                self._quote_path(aosp_root + d, prefixed=False) for d in pub
            )
            self._emit(f"target_include_directories({name} PUBLIC {inc})")
        if export:
            inc = " ".join(self._quote_path(d, prefixed=True) for d in export)
            self._emit(f"target_include_directories({name} PUBLIC {inc})")
        if priv:
            inc = " ".join(self._quote_path(d, prefixed=True) for d in priv)
            self._emit(f"target_include_directories({name} PRIVATE {inc})")
        # Add the module root as a PRIVATE include directory so that
        # source files can use #include "subdir/file.h" relative to the
        # module root (e.g. #include "upb_generator/minitable/names.h").
        if self.source_prefix and "." not in priv:
            priv_extra = self._quote_path(".", prefixed=True)
            self._emit(f"target_include_directories({name} PRIVATE {priv_extra})")

    def _emit_link_libraries(self, eff: Map, name: str) -> None:
        def linkable(lib: str) -> bool:
            # Drop references to UTILITY placeholders (java libs, etc.) and to
            # metadata/defaults modules that emit no target: linking them is
            # either forbidden or would yield "cannot find target".
            return lib not in self._skip_link_names

        static = [l for l in _get_property_strings(eff, "static_libs") if linkable(l)]
        shared = [l for l in _get_property_strings(eff, "shared_libs") if linkable(l)]
        whole = [l for l in _get_property_strings(eff, "whole_static_libs") if linkable(l)]
        sys_shared = [l for l in _get_property_strings(eff, "system_shared_libs") if linkable(l)]
        header_libs = [l for l in _get_property_strings(eff, "header_libs") if linkable(l)]
        # export_header_lib_headers: 当前模块的链接者也需要这些 header 库，
        # 用 PUBLIC 链接使其 include 目录传播给链接方。
        export_hdr = [l for l in _get_property_strings(eff, "export_header_lib_headers")
                      if linkable(l)]
        # export_static_lib_headers: 同上，静态库的头文件依赖。
        export_static_hdr = [l for l in _get_property_strings(eff, "export_static_lib_headers")
                             if linkable(l)]
        plain_deps = [d for d in _get_property_strings(eff, "deps")
                      if not d.startswith(":") and linkable(d)]
        colon_deps = [d[1:] for d in _get_property_strings(eff, "deps")
                      if d.startswith(":") and d[1:] not in self._skip_dep_names]

        libs: List[str] = []
        if whole:
            libs += [f"-Wl,--whole-archive {w} -Wl,--no-whole-archive"
                     for w in whole]
        libs += static
        libs += shared
        libs += sys_shared
        libs += plain_deps

        # header-only 依赖：
        # 同时出现在 export_header_lib_headers 中的 -> PUBLIC（传播给链接者）
        # 其余 header_libs -> PRIVATE（仅自己需要头文件）
        pub_headers = [l for l in header_libs if l in export_hdr]
        priv_headers = [l for l in header_libs if l not in export_hdr]
        for l in export_hdr:
            if l not in header_libs and l not in pub_headers:
                pub_headers.append(l)
        if priv_headers:
            hl = " ".join(priv_headers)
            self._emit(f"target_link_libraries({name} PRIVATE {hl})")
        if pub_headers:
            hl = " ".join(pub_headers)
            self._emit(f"target_link_libraries({name} PUBLIC {hl})")
            self._emit(f"# (from export_header_lib_headers)")
        if export_static_hdr:
            hl = " ".join(export_static_hdr)
            self._emit(f"target_link_libraries({name} PUBLIC {hl})")
            self._emit(f"# (from export_static_lib_headers)")
        if libs:
            joined = " ".join(libs)
            self._emit(f"target_link_libraries({name} PRIVATE {joined})")
        if colon_deps:
            joined = " ".join(colon_deps)
            self._emit(f"add_dependencies({name} {joined})")

    def _emit_link_options(self, eff: Map, name: str) -> None:
        ldflags = _get_property_strings(eff, "ldflags")
        if ldflags:
            joined = " ".join(self._quote_flag(f) for f in ldflags)
            self._emit(f"target_link_options({name} PRIVATE {joined})")

    def _emit_metadata_properties(self, eff: Map, name: str) -> None:
        """Emit non-functional properties as comments for documentation."""
        stl = _get_property_strings(eff, "stl")
        if stl:
            self._emit(f"# {name}.stl = {' '.join(stl)}")
        sdk = _get_property_strings(eff, "sdk_version")
        if sdk:
            self._emit(f"# {name}.sdk_version = {' '.join(sdk)}")
        min_sdk = _get_property_strings(eff, "min_sdk_version")
        if min_sdk:
            self._emit(f"# {name}.min_sdk_version = {' '.join(min_sdk)}")

    def _emit_interface_links(self, eff: Map, name: str) -> None:
        # INTERFACE libraries can still only link against real (non-UTILITY)
        # targets; filter out placeholders/metadata just like the normal path.
        static = [l for l in _get_property_strings(eff, "static_libs")
                  if l not in self._skip_link_names]
        shared = [l for l in _get_property_strings(eff, "shared_libs")
                  if l not in self._skip_link_names]
        header_libs = [l for l in _get_property_strings(eff, "header_libs")
                       if l not in self._skip_link_names]
        libs = static + shared + header_libs
        if libs:
            joined = " ".join(libs)
            self._emit(f"target_link_libraries({name} INTERFACE {joined})")

    # -- arch / target conditional blocks -------------------------------- #

    def _emit_arch_target_blocks(self, eff: Map, name: str) -> None:
        arch_prop = eff.get_property("arch")
        target_prop = eff.get_property("target")
        static_prop = eff.get_property("static")
        if arch_prop is None and target_prop is None and static_prop is None:
            return
        self._emit("# ---- architecture / target / static specific configuration "
                   "(from arch {} / target {} / static {}) ----")
        if arch_prop is not None and isinstance(arch_prop.value, Map):
            self._emit_arch_blocks(arch_prop.value, name)
        if target_prop is not None and isinstance(target_prop.value, Map):
            self._emit_target_blocks(target_prop.value, name)
        if static_prop is not None and isinstance(static_prop.value, Map):
            self._emit_static_block(static_prop.value, name)

    def _emit_arch_blocks(self, arch_map: Map, name: str) -> None:
        # Known arches -> mutually exclusive if/elseif chain.
        known = [a for a in _ARCH_ORDER
                 if arch_map.get_property(a) is not None
                 and isinstance(arch_map.get_property(a).value, Map)]
        emitted = False
        for arch_key in known:
            cond = _ARCH_CONDITIONS[arch_key]
            keyword = "if" if not emitted else "elseif"
            emitted = True
            self._emit(f"{keyword}({cond})  # {arch_key}")
            self._indent += 1
            self._emit_arch_body(arch_map.get_property(arch_key).value, name, arch_key)
            self._indent -= 1
        if emitted:
            self._emit("endif()")
        # Unknown arches -> emit as commented blocks.
        for ap in arch_map.properties:
            if ap.name in _ARCH_ORDER or not isinstance(ap.value, Map):
                continue
            self._emit(f"# unsupported arch '{ap.name}' (skipped)")

    def _emit_arch_body(self, arch_map: Map, name: str, arch_key: str) -> None:
        cflags = _get_property_strings(arch_map, "cflags")
        srcs = _get_property_strings(arch_map, "srcs")
        ldflags = _get_property_strings(arch_map, "ldflags")
        real_srcs, mod_refs = _split_srcs(srcs)
        if real_srcs:
            joined = " ".join(self._quote_path(s, prefixed=True) for s in real_srcs)
            self._emit(f"target_sources({name} PRIVATE {joined})")
        if cflags:
            joined = " ".join(self._quote_flag(f) for f in cflags)
            self._emit(f"target_compile_options({name} PRIVATE {joined})")
        if ldflags:
            joined = " ".join(self._quote_flag(f) for f in ldflags)
            self._emit(f"target_link_options({name} PRIVATE {joined})")
        self._emit_src_module_refs(name, mod_refs)
        # NEON sub-block (arm).
        neon = arch_map.get_property("neon")
        if neon is not None and isinstance(neon.value, Map):
            self._emit(f"if({NEON_VAR})  # ARM NEON")
            self._indent += 1
            n_cflags = _get_property_strings(neon.value, "cflags")
            n_srcs = _get_property_strings(neon.value, "srcs")
            n_real, n_refs = _split_srcs(n_srcs)
            if n_real:
                joined = " ".join(self._quote_path(s, prefixed=True) for s in n_real)
                self._emit(f"target_sources({name} PRIVATE {joined})")
            self._emit_src_module_refs(name, n_refs)
            if n_cflags:
                joined = " ".join(self._quote_flag(f) for f in n_cflags)
                self._emit(f"target_compile_options({name} PRIVATE {joined})")
            self._indent -= 1
            self._emit("endif()")
        # Comment-only for unsupported scalar props (pack_relocations, etc.).
        for p in arch_map.properties:
            if p.name in ("cflags", "srcs", "ldflags", "neon"):
                continue
            self._emit(f"# arch.{arch_key}.{p.name} (non-list; skipped)")

    def _emit_target_blocks(self, target_map: Map, name: str) -> None:
        for tp in target_map.properties:
            if not isinstance(tp.value, Map):
                continue
            # Check if explicitly disabled.
            enabled = _get_property_bool(tp.value, "enabled")
            if enabled is False:
                self._emit(f"# target '{tp.name}' for '{name}' is disabled "
                           f"(enabled: false); skipped")
                continue
            cond = _TARGET_CONDITIONS.get(tp.name)
            if cond is None:
                self._emit(f"# unsupported target '{tp.name}' for '{name}'")
                continue
            self._emit(f"if({cond})  # {tp.name}")
            self._indent += 1
            self._emit_target_body(tp.value, name, tp.name)
            self._indent -= 1
            self._emit("endif()")

    def _emit_static_block(self, static_map: Map, name: str) -> None:
        """Emit static-specific configuration.

        Soong's `static: { ... }` property applies when the library is
        linked statically. We emit it under an if(NOT BUILD_SHARED_LIBS) guard.
        """
        self._emit("if(NOT BUILD_SHARED_LIBS)  # static-specific")
        self._indent += 1
        cflags = _get_property_strings(static_map, "cflags")
        srcs = _get_property_strings(static_map, "srcs")
        ldflags = _get_property_strings(static_map, "ldflags")
        enabled = _get_property_bool(static_map, "enabled")
        real_srcs, mod_refs = _split_srcs(srcs)
        if real_srcs:
            joined = " ".join(self._quote_path(s, prefixed=True) for s in real_srcs)
            self._emit(f"target_sources({name} PRIVATE {joined})")
        self._emit_src_module_refs(name, mod_refs)
        if cflags:
            joined = " ".join(self._quote_flag(f) for f in cflags)
            self._emit(f"target_compile_options({name} PRIVATE {joined})")
        if ldflags:
            joined = " ".join(self._quote_flag(f) for f in ldflags)
            self._emit(f"target_link_options({name} PRIVATE {joined})")
        if enabled is not None:
            self._emit(f"# static.enabled = {'true' if enabled else 'false'}")
        for p in static_map.properties:
            if p.name in ("cflags", "srcs", "ldflags", "enabled"):
                continue
            self._emit(f"# static.{p.name} (skipped)")
        self._indent -= 1
        self._emit("endif()")

    def _emit_target_body(self, tmap: Map, name: str, tname: str) -> None:
        cflags = _get_property_strings(tmap, "cflags")
        srcs = _get_property_strings(tmap, "srcs")
        ldflags = _get_property_strings(tmap, "ldflags")
        host_ldlibs = _get_property_strings(tmap, "host_ldlibs")
        shared_libs = _get_property_strings(tmap, "shared_libs")
        static_libs = _get_property_strings(tmap, "static_libs")
        enabled = _get_property_bool(tmap, "enabled")
        rtti = _get_property_bool(tmap, "rtti")
        real_srcs, mod_refs = _split_srcs(srcs)
        if real_srcs:
            joined = " ".join(self._quote_path(s, prefixed=True) for s in real_srcs)
            self._emit(f"target_sources({name} PRIVATE {joined})")
        self._emit_src_module_refs(name, mod_refs)
        if cflags:
            joined = " ".join(self._quote_flag(f) for f in cflags)
            self._emit(f"target_compile_options({name} PRIVATE {joined})")
        if ldflags:
            joined = " ".join(self._quote_flag(f) for f in ldflags)
            self._emit(f"target_link_options({name} PRIVATE {joined})")
        if host_ldlibs:
            joined = " ".join(self._quote_flag(f) for f in host_ldlibs)
            self._emit(f"target_link_options({name} PRIVATE {joined})")
        if rtti is True:
            self._emit(f"target_compile_options({name} PRIVATE -frtti)")
        elif rtti is False:
            self._emit(f"target_compile_options({name} PRIVATE -fno-rtti)")
        libs = [l for l in shared_libs if l not in self._skip_link_names]
        libs += [l for l in static_libs if l not in self._skip_link_names]
        if libs:
            joined = " ".join(libs)
            self._emit(f"target_link_libraries({name} PRIVATE {joined})")
        if enabled is not None:
            self._emit(f"# target.{tname}.enabled = {'true' if enabled else 'false'}")
        for p in tmap.properties:
            if p.name in ("cflags", "srcs", "ldflags", "enabled", "host_ldlibs",
                          "rtti", "shared_libs", "static_libs"):
                continue
            self._emit(f"# target.{tname}.{p.name} (skipped)")

    # -- quoting / path helpers ------------------------------------------- #

    def _emit_src_module_refs(self, name: str, mod_refs: List[str]) -> None:
        """Emit add_dependencies for `:module` references found in srcs.

        AOSP `srcs: [":foo"]` pulls in filegroup/generated sources of `foo`.
        We model that as a build-order dependency on the corresponding CMake
        target (if one exists). References to metadata/defaults (no target)
        are dropped to avoid CMake errors; UTILITY placeholders (filegroups,
        java libs, etc.) are valid add_dependencies operands.
        """
        deps = []
        for ref in mod_refs:
            dep = ref[1:]  # strip leading ':'
            if dep in self._skip_dep_names:
                continue
            deps.append(dep)
        if deps:
            joined = " ".join(deps)
            self._emit(f"add_dependencies({name} {joined})")

    def _prefixed_path(self, path: str, prefixed: bool) -> str:
        path = path.replace("\\", "/")
        if not prefixed or not self.source_prefix:
            return path
        if path == ".":
            return self.source_prefix.rstrip("/")
        return self.source_prefix + path

    def _quote_path(self, path: str, prefixed: bool = True) -> str:
        p = self._prefixed_path(path, prefixed)
        if any(c in p for c in (' ', '"', '(', ')', '#', ';')):
            escaped = p.replace('"', '\\"')
            return f'"{escaped}"'
        return p

    def _quote_flag(self, flag: str) -> str:
        if any(c in flag for c in (' ', '"', '(', ')', '#', ';')):
            escaped = flag.replace('"', '\\"')
            return f'"{escaped}"'
        return flag


# --------------------------------------------------------------------------- #
# AST copy helpers (avoid aliasing when inlining defaults into many consumers).
# --------------------------------------------------------------------------- #


def _copy_expression(e: Optional[Expression]) -> Optional[Expression]:
    if e is None:
        return None
    if isinstance(e, (String, Bool, Int64, Variable, UnsetProperty, Select)):
        return e  # treated as immutable
    if isinstance(e, BPList):
        out = BPList()
        out.l_brace_pos = e.l_brace_pos
        out.r_brace_pos = e.r_brace_pos
        out.values = [_copy_expression(v) for v in e.values]
        return out
    if isinstance(e, Map):
        out = Map()
        out.l_brace_pos = e.l_brace_pos
        out.r_brace_pos = e.r_brace_pos
        out.properties = [_copy_property(p) for p in e.properties]
        return out
    if isinstance(e, Operator):
        out = Operator()
        out.op = e.op
        out.op_pos = e.op_pos
        out.lhs = _copy_expression(e.lhs)
        out.rhs = _copy_expression(e.rhs)
        return out
    return e


def _copy_property(p: Property) -> Property:
    np = Property()
    np.name = p.name
    np.name_pos = p.name_pos
    np.colon_pos = p.colon_pos
    np.value = _copy_expression(p.value)
    return np


# --------------------------------------------------------------------------- #
# Value extraction helpers (operate on an evaluated File).
# --------------------------------------------------------------------------- #


def _get_property(map: Map, name: str) -> Optional[Property]:
    return map.get_property(name)


def _get_property_bool(map: Map, name: str) -> Optional[bool]:
    prop = _get_property(map, name)
    if prop is None or prop.value is None:
        return None
    if isinstance(prop.value, Bool):
        return prop.value.value
    return None


def _get_property_strings(map: Map, name: str) -> List[str]:
    prop = _get_property(map, name)
    if prop is None or prop.value is None:
        return []
    return _expr_to_strings(prop.value)


def _split_srcs(srcs: List[str]) -> tuple:
    """Split a srcs list into (real source files, module references).

    AOSP `srcs` may contain `:module_name` entries that reference another
    module's generated/filegroup sources rather than an actual file path.
    Treating those as CMake source files yields "Cannot find source file"
    errors, so they are separated out for emission as add_dependencies.
    """
    real: List[str] = []
    refs: List[str] = []
    for s in srcs:
        if s.startswith(":"):
            refs.append(s)
        else:
            real.append(s)
    return real, refs


def _expr_to_strings(v: Expression) -> List[str]:
    out: List[str] = []
    if isinstance(v, String):
        out.append(v.value)
    elif isinstance(v, Bool):
        out.append("true" if v.value else "false")
    elif isinstance(v, Int64):
        out.append(str(v.value))
    elif isinstance(v, BPList):
        for item in v.values:
            out.extend(_expr_to_strings(item))
    elif isinstance(v, Map):
        for prop in v.properties:
            if prop.name in ("file", "path", "label"):
                out.extend(_expr_to_strings(prop.value))
            elif prop.value is not None and isinstance(prop.value, String):
                out.append(prop.value.value)
    elif isinstance(v, UnsetProperty):
        pass
    elif isinstance(v, Select):
        pass
    elif isinstance(v, Operator):
        out.extend(_expr_to_strings(v.lhs) if v.lhs else [])
        out.extend(_expr_to_strings(v.rhs) if v.rhs else [])
    return out


# --------------------------------------------------------------------------- #
# Public function.
# --------------------------------------------------------------------------- #


def generate_cmake(file: File, project_name: str = "android_bp_project",
                   source_prefix: str = "", fragment: bool = False) -> str:
    """Generate a CMakeLists.txt from a parsed File."""
    return CMakeGenerator(file, project_name=project_name,
                          source_prefix=source_prefix,
                          fragment=fragment).generate()
