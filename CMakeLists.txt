cmake_minimum_required(VERSION 3.15)
project(testtest LANGUAGES C CXX)

set(CMAKE_C_STANDARD 17)
set(CMAKE_CXX_STANDARD 23)

# =====================================================================
# 全项目优化：-O2 + full LTO + 函数/数据段分离（配合 --gc-sections 裁剪）
# 注意：本机无 LLVMgold 插件，LTO 必须用 lld 链接器 (-fuse-ld=lld)
# Cygwin/PE 目标下 lld 的 full LTO 会触发 _tls_index 未定义等 TLS 问题，
# 故交叉编译到 Cygwin 时禁用 LTO。
# =====================================================================
add_compile_options(-O2 -ffunction-sections -fdata-sections)
add_link_options(-fuse-ld=lld)
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    add_compile_options(-flto=full)
    add_link_options(-flto=full)
endif()

# Suppress warnings
add_compile_options(
    "-Wno-error=deprecated-declarations"
    "-Wno-error=unused"
    "-Wno-error=#warnings"
    "-Wno-error=incompatible-pointer-types-discards-qualifiers"
    "-Wno-error=inconsistent-missing-override"
    "-Wno-error=vla-cxx-extension"
    "-Wno-error=macro-redefined"
    "-Wno-error=c99-designator"
    "-Wno-error=format-extra-args"
    "-D_DEFAULT_SOURCE"
)

# ---- Cygwin 交叉移植（llvm-cygwin 工具链）----
if(CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    # abseil 默认拒绝 Cygwin，显式放行（见 policy_checks.h 的 ABSL_ALLOW_CYGWIN）
    add_compile_options(-DABSL_ALLOW_CYGWIN)
    # Cygwin sysroot 的 <stdatomic.h> 使用 GCC 私有类型名 ___wchar_t，
    # Clang 无此内置类型，映射为 __wchar_t（llvm-cygwin 未提供补丁）。
    add_compile_options(-D___wchar_t=__wchar_t)
    # Cygwin newlib 不提供 glibc 的 64 位文件 API（off64_t/lseek64/ftruncate64），
    # 且 off_t 本身就是 64 位，映射到普通版本（libchrome 侧由 build_config.h 处理）
    add_compile_options(-Doff64_t=off_t -Dlseek64=lseek -Dftruncate64=ftruncate)
    add_compile_options(-Dpread64=pread -Dpwrite64=pwrite)
endif()

include(cmake/libevent.cmake)
include(cmake/libchrome.cmake)
include(cmake/libzucchini.cmake)
# fragment 之前需定义的目标（INTERFACE 存根 / 手动库）
include(cmake/pre_libs.cmake)

# 启用 GNU 扩展（libchrome.cmake 内设了 OFF，在此恢复）
set(CMAKE_CXX_EXTENSIONS ON)

include(generated_cmake/CMakeLists.txt)

# 库级补丁（fragment 生成后补齐源文件 / 编译选项 / 头文件依赖）
include(cmake/libzstd.cmake)
include(cmake/libbz.cmake)
include(cmake/libbrotli.cmake)
include(cmake/liberofs.cmake)
include(cmake/libsepol_selinux.cmake)
include(cmake/libfec.cmake)
include(cmake/libcutils.cmake)
include(cmake/boringssl.cmake)
include(cmake/compat.cmake)

# =====================================================================
# 以下为 update_engine 项目集成逻辑（非库本身，保留在根 CMakeLists.txt）
# =====================================================================

# 生成 proto 文件（puffin 等模块依赖 .pb.h 头文件）
set(PROTO_OUTPUT_DIR "${CMAKE_BINARY_DIR}/proto_gen")
file(MAKE_DIRECTORY "${PROTO_OUTPUT_DIR}")

# aprotoc 是 host 工具（在构建机上运行以生成 .pb.cc/.pb.h）。
# 交叉编译（如 Cygwin）时它会被编译成目标平台二进制、无法在本机执行，
# 因此允许通过 -DAPROTOC_EXECUTABLE=<本机 aprotoc 路径> 覆盖为预构建的
# 本机版本（可用 scripts/export_aprotoc.sh 提取）。默认仍用自动生成的 aprotoc。
if(NOT DEFINED APROTOC_EXECUTABLE)
    set(APROTOC_EXECUTABLE "$<TARGET_FILE:aprotoc>")
endif()

# aprotoc 是 host 工具。交叉编译时使用本机预构建版本（APROTOC_EXECUTABLE）
# 生成 proto，无需构建目标平台版的 aprotoc target（及其 libprotoc 依赖），
# 因此交叉编译时不声明对它的构建依赖。
if(CMAKE_CROSSCOMPILING)
    set(APROTOC_DEP "")
else()
    set(APROTOC_DEP aprotoc)
endif()

# libpayload_extent_utils 通过 ue_defaults -> libbrillo -> libchrome -> libbase 间接依赖 libbase，
# 但 libbase 是 PRIVATE 链接，include 不传播。手动补上头文件路径。
target_include_directories(libpayload_extent_utils PRIVATE
    "platform/system/libbase/include")
target_include_directories(libpayload_extent_utils PRIVATE
    "platform/system/libbase")
target_include_directories(libpayload_extent_utils PRIVATE "${PROTO_OUTPUT_DIR}")
target_include_directories(libpayload_extent_utils PRIVATE
    "platform/external/protobuf/src")
target_include_directories(libpayload_extent_ranges PRIVATE
    "platform/system/libbase/include")
target_include_directories(libpayload_extent_ranges PRIVATE
    "platform/system/libbase")
target_include_directories(libpayload_extent_ranges PRIVATE "${PROTO_OUTPUT_DIR}")
target_include_directories(libpayload_extent_ranges PRIVATE
    "platform/external/protobuf/src")

# update_metadata protos
set(PROTO_UPDATE_META_SRC "${CMAKE_SOURCE_DIR}/platform/system/update_engine/update_engine/update_metadata.proto")
set(PROTO_UPDATE_META_OUT_H "${PROTO_OUTPUT_DIR}/update_engine/update_metadata.pb.h")
set(PROTO_UPDATE_META_OUT_CC "${PROTO_OUTPUT_DIR}/update_engine/update_metadata.pb.cc")
add_custom_command(
    OUTPUT "${PROTO_UPDATE_META_OUT_H}" "${PROTO_UPDATE_META_OUT_CC}"
    COMMAND "${APROTOC_EXECUTABLE}" "--cpp_out=${PROTO_OUTPUT_DIR}"
        "-I${CMAKE_SOURCE_DIR}/platform/system/update_engine"
        "update_engine/update_metadata.proto"
    DEPENDS ${APROTOC_DEP} "${PROTO_UPDATE_META_SRC}"
    COMMENT "Generating update_metadata.pb.h/pb.cc"
)
add_custom_target(proto_update_meta_gen DEPENDS "${PROTO_UPDATE_META_OUT_H}" "${PROTO_UPDATE_META_OUT_CC}")
target_include_directories(update_metadata-protos PRIVATE "${PROTO_OUTPUT_DIR}" "platform/external/protobuf/src")
target_sources(update_metadata-protos PRIVATE "${PROTO_UPDATE_META_OUT_CC}")
target_include_directories(update_metadata-protos-full PRIVATE "${PROTO_OUTPUT_DIR}")
target_sources(update_metadata-protos-full PRIVATE "${PROTO_UPDATE_META_OUT_CC}")
add_dependencies(update_metadata-protos proto_update_meta_gen)
add_dependencies(update_metadata-protos-full proto_update_meta_gen)

# libpuffdiff 也需要 proto 输出目录
target_include_directories(libpuffdiff PRIVATE "${PROTO_OUTPUT_DIR}" "platform/external/protobuf/src")
target_compile_options(libpuffdiff PRIVATE "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cxx23_compat.h")

# puffin
set(PROTO_PUFFIN_SRC "${CMAKE_SOURCE_DIR}/platform/external/puffin/src/puffin.proto")
set(PROTO_PUFFIN_OUT_H "${PROTO_OUTPUT_DIR}/puffin/src/puffin.pb.h")
set(PROTO_PUFFIN_OUT_CC "${PROTO_OUTPUT_DIR}/puffin/src/puffin.pb.cc")
add_custom_command(
    OUTPUT "${PROTO_PUFFIN_OUT_H}" "${PROTO_PUFFIN_OUT_CC}"
    COMMAND "${APROTOC_EXECUTABLE}" "--cpp_out=${PROTO_OUTPUT_DIR}"
        "-I${CMAKE_SOURCE_DIR}/platform/external"
        "puffin/src/puffin.proto"
    DEPENDS ${APROTOC_DEP} "${PROTO_PUFFIN_SRC}"
    COMMENT "Generating puffin.pb.h/puffin.pb.cc"
)
add_custom_target(proto_puffin_gen DEPENDS "${PROTO_PUFFIN_OUT_H}" "${PROTO_PUFFIN_OUT_CC}")
target_include_directories(libpuffpatch PRIVATE "${PROTO_OUTPUT_DIR}")
target_sources(libpuffpatch PRIVATE "${PROTO_PUFFIN_OUT_CC}")
add_dependencies(libpuffpatch proto_puffin_gen)

# lz4diff protos
set(PROTO_LZ4DIFF_SRC "${CMAKE_SOURCE_DIR}/platform/system/update_engine/lz4diff/lz4diff.proto")
set(PROTO_LZ4DIFF_OUT_H "${PROTO_OUTPUT_DIR}/lz4diff/lz4diff.pb.h")
set(PROTO_LZ4DIFF_OUT_CC "${PROTO_OUTPUT_DIR}/lz4diff/lz4diff.pb.cc")
add_custom_command(
    OUTPUT "${PROTO_LZ4DIFF_OUT_H}" "${PROTO_LZ4DIFF_OUT_CC}"
    COMMAND "${APROTOC_EXECUTABLE}" "--cpp_out=${PROTO_OUTPUT_DIR}"
        "-I${CMAKE_SOURCE_DIR}/platform/system/update_engine"
        "lz4diff/lz4diff.proto"
    DEPENDS ${APROTOC_DEP} "${PROTO_LZ4DIFF_SRC}"
    COMMENT "Generating lz4diff.pb.h/pb.cc"
)
add_custom_target(proto_lz4diff_gen DEPENDS "${PROTO_LZ4DIFF_OUT_H}" "${PROTO_LZ4DIFF_OUT_CC}")
target_include_directories(lz4diff-protos PRIVATE "${PROTO_OUTPUT_DIR}")
target_sources(lz4diff-protos PRIVATE "${PROTO_LZ4DIFF_OUT_CC}")
add_dependencies(lz4diff-protos proto_lz4diff_gen)

# 为所有依赖 proto 生成头文件的目标补充 include 目录与生成顺序依赖
foreach(_tgt
        libcow_operation_convert libpayload_consumer libpayload_extent_utils
        libpayload_extent_ranges libpayload_generator libpayload_verity_tree
        libcow_size_estimator liblz4diff liblz4patch libsnapshot
        libpuffdiff libpuffpatch ota_extractor map_file_generator lz4diff
        update_metadata-protos update_metadata-protos-full lz4diff-protos)
    if(TARGET ${_tgt})
        target_include_directories(${_tgt} PRIVATE "${PROTO_OUTPUT_DIR}")
        target_include_directories(${_tgt} PRIVATE
            "platform/external/protobuf/src")
        target_include_directories(${_tgt} PRIVATE
            "platform/system/libbase/include")
        add_dependencies(${_tgt} proto_update_meta_gen proto_lz4diff_gen)
    endif()
endforeach()

# libpayload_consumer 需要 fec/zucchini 的头文件
# - fec/io.h, fec/ecc.h 位于 system/extras/libfec/include（不在 REPO_DIRS）
# - zucchini 头文件位于 aosp/include（local_include_dirs，未传播）
target_include_directories(libpayload_consumer PRIVATE
    "platform/system/extras/libfec/include"
    "platform/external/zucchini/aosp/include"
    "platform/system/core/libcrypto_utils/include")
# update_metadata-protos 需要链接 protobuf 运行时
target_link_libraries(update_metadata-protos PUBLIC libprotobuf-cpp-full)
target_link_libraries(update_metadata-protos-full PUBLIC libprotobuf-cpp-full)
# lz4diff-protos 也需要 protobuf 运行时
target_link_libraries(lz4diff-protos PUBLIC libprotobuf-cpp-lite)
# libpayload_generator 也需要 fec 头文件（其依赖链同样引用 crypto_utils）
target_include_directories(libpayload_generator PRIVATE
    "platform/system/extras/libfec/include"
    "platform/system/core/libcrypto_utils/include")
# erofs 类型定义与 host 系统头冲突，定义 HAVE_LINUX_TYPES_H 让 erofs/defs.h
# 跳过 typedef u64 __u64（避免与 linux/types.h 中的 __u64 冲突）
target_compile_options(libpayload_generator PRIVATE
    "-DHAVE_LINUX_TYPES_H")
# delta_generator 自身也需要上述依赖 + proto 头文件
target_include_directories(delta_generator PRIVATE
    "${PROTO_OUTPUT_DIR}"
    "platform/system/libbase/include"
    "platform/system/extras/libfec/include"
    "platform/system/core/libcrypto_utils/include")
target_link_libraries(delta_generator PRIVATE
    -Wl,--start-group
    libprotobuf-cpp-full libcrypto bcm_object libzucchini libpcre2
    -Wl,--end-group)
# payload_generator 等需要 bootimg.h（位于 system/tools/mkbootimg/include）
# bootimg_headers 是被引用的 header lib，但 mkbootimg 不在 REPO_DIRS
# （bootimg_headers 目标定义见 cmake/pre_libs.cmake）
target_include_directories(libpayload_generator PRIVATE
    "platform/system/tools/mkbootimg/include/bootimg")
target_include_directories(map_file_generator PRIVATE
    "platform/system/tools/mkbootimg/include/bootimg")
# libpayload_generator 也需要 fec 头文件
target_include_directories(libpayload_generator PRIVATE
    "platform/system/extras/libfec/include")

# Cygwin 下不能用 -static（静态链接 libcygwin 的启动/TLS 初始化在 wine 下崩溃，
# 程序无法进入 main）；改用 -static-libgcc -static-libstdc++（libcygwin1 保持动态）
if(CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    target_link_options(delta_generator PRIVATE -static-libgcc -static-libstdc++)
else()
    target_link_options(delta_generator PRIVATE -static)
endif()

# 链接后 strip：去掉调试信息与符号表，大幅减小最终产物体积
# （delta_generator 编译选项含 -g3，会产生大量 debug info）
# 注：CMake 认为 Cygwin 可执行文件无后缀，而 lld 对 x86_64-pc-cygwin 目标自动补
# .exe，导致 $<TARGET_FILE:> 展开成不带 .exe 的路径、strip 找不到文件。Cygwin 下
# 显式用带 .exe 的路径。
if(CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    set(DELTA_GEN_STRIP_TARGET "${CMAKE_BINARY_DIR}/delta_generator.exe")
else()
    set(DELTA_GEN_STRIP_TARGET "$<TARGET_FILE:delta_generator>")
endif()
add_custom_command(TARGET delta_generator POST_BUILD
    COMMAND "${CMAKE_STRIP}" --strip-all --strip-debug
        "${DELTA_GEN_STRIP_TARGET}"
    COMMENT "Stripping delta_generator (reduce size)"
)
