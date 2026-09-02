#!/usr/bin/env bash
# =====================================================================
# 编译 delta_generator（update_engine 的差分/全量 OTA 生成工具）
#
# 用法:
#   ./build.sh                 # 本机 (Linux) 构建
#   ./build.sh cygwin          # 用 llvm-cygwin 交叉工具链构建（目标 Cygwin/Windows）
#   ./build.sh clean           # 清理本机与 cygwin 构建目录
#
# 环境变量:
#   JOBS        并行编译数（默认 nproc）
#   LLVM_CYGWIN llvm-cygwin 根目录（默认 $HOME/llvm-cygwin）
#   APROTOC     本机预构建的 aprotoc（默认 <项目>/prebuilts/host_tools/aprotoc，
#               可用 scripts/export_aprotoc.sh 提取）
# =====================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
JOBS="${JOBS:-$(nproc)}"
MODE="${1:-native}"

case "${MODE}" in
  clean)
    rm -rf "${ROOT_DIR}/build" "${ROOT_DIR}/build-cygwin"
    echo "已清理 build/ 与 build-cygwin/。"
    exit 0
    ;;
  native)
    BUILD_DIR="${ROOT_DIR}/build"
    EXTRA_OPTS=()
    ;;
  cygwin)
    LLVM_CYGWIN="${LLVM_CYGWIN:-${HOME}/llvm-cygwin}"
    TOOLCHAIN="${LLVM_CYGWIN}/cmake/x86_64-pc-cygwin.cmake"
    SYSROOT="${LLVM_CYGWIN}/sysroot"
    [[ -f "${TOOLCHAIN}" ]] || { echo "错误: 找不到 CMake 工具链文件 ${TOOLCHAIN}"; exit 1; }
    [[ -d "${SYSROOT}" ]]  || { echo "错误: 找不到 Cygwin sysroot ${SYSROOT}"; exit 1; }

    BUILD_DIR="${ROOT_DIR}/build-cygwin"

    # 本机预构建的 aprotoc：交叉编译时 proto 生成步骤必须在构建机上运行，
    # 而 Cygwin 交叉编译出的 aprotoc 是 PE 程序、无法在本机直接执行，
    # 因此这里强制用本机版本（默认 scripts/export_aprotoc.sh 提取出来的）。
    APROTOC="${APROTOC:-${ROOT_DIR}/prebuilts/host_tools/aprotoc}"
    [[ -x "${APROTOC}" ]] || { echo "错误: 找不到本机 aprotoc ${APROTOC}，请先运行 scripts/export_aprotoc.sh"; exit 1; }

    # 工具链文件通过环境变量读取这两个路径
    export LLVM_CYGWIN_ROOT="${LLVM_CYGWIN}/toolchain"
    export CYGWIN_SYSROOT="${SYSROOT}"

    EXTRA_OPTS=(
        -DCMAKE_TOOLCHAIN_FILE="${TOOLCHAIN}"
        -DHAVE_GLIBC=1        # Cygwin libc 按 glibc 源码集合处理
        -DAPROTOC_EXECUTABLE="${APROTOC}"
    )
    ;;
  *)
    echo "用法: $0 [native|cygwin|clean]"
    exit 1
    ;;
esac

echo "=== 配置 (${MODE}) -> ${BUILD_DIR} ==="
cmake -S "${ROOT_DIR}" -B "${BUILD_DIR}" \
    -DCMAKE_BUILD_TYPE=Release \
    "${EXTRA_OPTS[@]}"

echo "=== 构建 delta_generator ==="
cmake --build "${BUILD_DIR}" --target delta_generator -j"${JOBS}"

echo
if [[ "${MODE}" == "cygwin" ]]; then
    # Cygwin 目标：lld 自动补 .exe 后缀
    echo "完成: ${BUILD_DIR}/delta_generator.exe"
    file "${BUILD_DIR}/delta_generator.exe" || true
else
    echo "完成: ${BUILD_DIR}/delta_generator"
    file "${BUILD_DIR}/delta_generator" || true
fi
