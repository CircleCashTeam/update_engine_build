#!/usr/bin/env bash
set -euo pipefail

TAG="android-17.0.0_r1"
FETCH_FROM="https://mirrors.bfsu.edu.cn/git/AOSP/"
SHALLOW_CLONE=true

GIT_CLONE_ARGS=(
    "-q"
)

GIT_CLONE_REPOS=(
    "platform/system/update_engine"
    "platform/external/avb"
    "platform/external/gflags"
    "platform/external/boringssl"
    "platform/system/core" # fs_mgr/libsnapshot
    "platform/external/libchrome"
    "platform/external/xz-embedded"
    "platform/external/lzma"
    "platform/external/libbrillo"
    "platform/external/bsdiff"
    "platform/external/bzip2"
    "platform/external/brotli"
    "platform/external/fec" # libfec_rs
    "platform/external/puffin"
    "platform/system/extras" # libverity_tree
    "platform/external/zlib"
    "platform/external/zstd"
    "platform/external/lz4"
    "platform/system/logging"
    "platform/system/libbase"
    "platform/external/libevent"
    "platform/system/libziparchive"
    "platform/external/libdivsufsort"
    "platform/external/zucchini"
    "platform/external/erofs-utils"
    "platform/external/selinux"
    "platform/external/e2fsprogs"
    "platform/external/squashfs-tools"
    "platform/external/fmtlib"
    "platform/external/modp_b64"
    "platform/external/googletest"
    "platform/external/protobuf"
    "platform/external/pcre"
    "platform/system/tools/mkbootimg"
    "platform/external/abseil-cpp"
    "platform/system/fs/fs_mgr"
    "platform/external/googletest"
)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "${SCRIPT_DIR}")"
CLONE_DIR="${ROOT_DIR}/platform"

mkdir -p "${CLONE_DIR}"
cd "${CLONE_DIR}"

for repo in "${GIT_CLONE_REPOS[@]}"; do
    url="${FETCH_FROM}/${repo}"
    dir="${repo#platform/}"  # strip 'platform/' prefix

    if [[ -d "${dir}" ]]; then
        echo "=== [SKIP] ${dir} already exists ==="
        continue
    fi

    echo "=== Cloning ${repo} @ ${TAG} ==="

    if [[ "${SHALLOW_CLONE}" == true ]]; then
        git clone "${GIT_CLONE_ARGS[@]}" \
            "-c" "advice.detachedHead=false"\
            --branch "${TAG}" \
            --depth 1 \
            "${url}" "${dir}"
    else
        git clone "${GIT_CLONE_ARGS[@]}" \
            "-c" "advice.detachedHead=false"\
            --branch "${TAG}" \
            "${url}" "${dir}"
    fi
done

echo ""
echo "=== All repos cloned. ==="