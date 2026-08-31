#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "${SCRIPT_DIR}")"
PLATFORM_DIR="${ROOT_DIR}/platform"
OUT_DIR="${ROOT_DIR}/generated_cmake"

mkdir -p "${OUT_DIR}"

# ==== 在此添加需要生成 cmake 的 repo 路径 ====
# 格式: "platform/<subdir>/<repo>"
# 生成时会自动查找其中的 Android.bp
REPO_DIRS=(
    # 示例: "platform/external/abseil-cpp"
    # 示例: "platform/external/zlib"
    # 请在此添加后续的 repo 路径
    "platform/external/fmtlib"
    "platform/system/logging/liblog"
    "platform/system/core/libutils"
    "platform/system/libbase"
    "platform/system/core/libcutils"
    "platform/external/pcre"
    "platform/external/boringssl"
    "platform/external/avb"
    "platform/external/selinux/libsepol"
    "platform/external/selinux/libselinux"
    "platform/external/gflags"
    "platform/external/modp_b64"

    "platform/external/zlib"
    "platform/external/xz-embedded"
    "platform/external/bzip2"
    "platform/external/brotli"
    "platform/external/zstd"
    "platform/external/lz4"
    "platform/external/lzma"

    "platform/system/libziparchive"

    "platform/system/core/libcrypto_utils"
    "platform/system/extras/libfec"
    "platform/external/fec"
    "platform/external/abseil-cpp"
    "platform/external/protobuf"
    "platform/external/libdivsufsort"
    "platform/external/bsdiff"
    "platform/external/puffin"
    "platform/system/core/libsparse"
    "platform/system/extras/verity"
    "platform/system/fs/fs_mgr/libsnapshot"
    "platform/external/libbrillo"


    "platform/system/extras/ext4_utils"
    "platform/external/e2fsprogs"
    "platform/external/e2fsprogs/lib"
    "platform/external/e2fsprogs/lib/uuid"
    "platform/external/e2fsprogs/lib/et"
    "platform/external/e2fsprogs/lib/ext2fs"

    #"platform/external/squashfs-tools"

    "platform/external/erofs-utils"
    
    "platform/external/googletest/googlemock"
    "platform/external/googletest/googletest"

    "platform/system/update_engine"
)

# ============================================

# 根据 repo 列表查找 Android.bp 文件
BP_FILES=()
for repo in "${REPO_DIRS[@]}"; do
    bp="${ROOT_DIR}/${repo}/Android.bp"
    if [[ -f "${bp}" ]]; then
        BP_FILES+=("${bp}")
    else
        echo "WARNING: Android.bp not found in ${repo}" >&2
    fi
done

if [[ ${#BP_FILES[@]} -eq 0 ]]; then
    echo "No Android.bp files found. Please add repo paths to REPO_DIRS."
    exit 1
fi

# Generate cmake fragment for each Android.bp
declare -a CMAKE_FRAGMENTS
for bp in "${BP_FILES[@]}"; do
    # Get the relative path from the workspace root
    rel="${bp#$ROOT_DIR/}"
    # dirname: e.g. "platform/external/abseil-cpp"
    dir="$(dirname "${rel}")"
    # Use directory path as the cmake name (replace / with _)
    name="${dir//\//-}"
    cmake_file="${OUT_DIR}/${name}.cmake"

    echo "=== [${name}] ${rel} ==="
    python -m bp2cmake \
        "${bp}" \
        -o "${cmake_file}" \
        --project "${name}" \
        --prefix "${dir}/" \
        --fragment

    CMAKE_FRAGMENTS+=("${name}.cmake")
done

# Write the unified CMakeLists.txt
cat > "${OUT_DIR}/CMakeLists.txt" << 'CMAKE_EOF'
# Auto-generated CMakeLists.txt that includes all bp2cmake fragments.
# Do not edit by hand; regenerate with generate_cmake.sh
CMAKE_EOF
echo "" >> "${OUT_DIR}/CMakeLists.txt"

for cmake in "${CMAKE_FRAGMENTS[@]}"; do
    echo "include(\"\${CMAKE_CURRENT_LIST_DIR}/${cmake}\")" >> "${OUT_DIR}/CMakeLists.txt"
done

echo ""
echo "=== Generated ${#CMAKE_FRAGMENTS[@]} cmake fragments ==="
echo "=== Unified file: ${OUT_DIR}/CMakeLists.txt ==="