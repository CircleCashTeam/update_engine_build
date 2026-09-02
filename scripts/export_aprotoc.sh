#!/usr/bin/env bash
# =====================================================================
# 把本机构建出的 aprotoc（host 工具）提取到固定位置，供后续使用
# （交叉编译时用它生成 .pb 文件，或手动离线生成 proto 代码）。
#
# 说明：aprotoc 是构建机工具，自动生成的 CMake 在本机构建时直接用
# 本机工具链编译它（见 build/aprotoc），无需改动 bp2cmake。本脚本只是
# 把这份二进制从构建目录提取/保存到固定路径，方便复用与分发。
#
# 用法:
#   ./scripts/export_aprotoc.sh [目标路径]
#     默认存到 <项目根>/prebuilts/host_tools/aprotoc
#     可用环境变量 APROTOC_SRC 指定来源（默认 build/aprotoc）
#
# 提取后用它生成 .pb.cc/.pb.h，例如:
#   prebuilts/host_tools/aprotoc \
#       --cpp_out=<输出目录> \
#       -I<proto 根目录> \
#       <xxx.proto>
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "${SCRIPT_DIR}")"

SRC="${APROTOC_SRC:-${ROOT_DIR}/build/aprotoc}"
if [[ ! -x "${SRC}" ]]; then
    echo "error: 未找到本机 aprotoc: ${SRC}" >&2
    echo "请先在本机构建 aprotoc:" >&2
    echo "  cmake --build ${ROOT_DIR}/build --target aprotoc -j\$(nproc)" >&2
    exit 1
fi

DEST="${1:-${ROOT_DIR}/prebuilts/host_tools/aprotoc}"
mkdir -p "$(dirname "${DEST}")"
cp -f "${SRC}" "${DEST}"
chmod +x "${DEST}"

echo "aprotoc 已提取到: ${DEST}"
echo "  来源: ${SRC}"
echo "  类型: $(file -b "${DEST}")"
echo
echo "用它生成 .pb.cc/.pb.h 示例:"
echo "  ${DEST} --cpp_out=<输出目录> -I<proto根目录> <xxx.proto>"
