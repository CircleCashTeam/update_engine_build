#!/usr/bin/env bash
# =====================================================================
# 应用/回滚/检查 Cygwin 移植源码补丁（patches/cygwin/*.patch）
#
# 用法:
#   scripts/apply_patches.sh              # 应用全部补丁
#   scripts/apply_patches.sh libchrome    # 只应用指定补丁（可多个，用文件名不带 .patch）
#   scripts/apply_patches.sh --check      # 只检查（dry-run），不实际修改
#   scripts/apply_patches.sh --reverse    # 回滚（反向应用）
#   scripts/apply_patches.sh -R libchrome # 回滚指定补丁
#
# 说明:
#   - platform/ 下每个 AOSP 库是独立 git 仓库，补丁按文件名映射到仓库
#   - 在仓库根目录 git apply，补丁内含新增文件（如 event-config-cygwin.h）会自动创建
#   - 退出码: 全部成功=0；有失败=1
# =====================================================================
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PATCH_DIR="${ROOT_DIR}/patches/cygwin"

# ---- 补丁文件名(不带 .patch) -> 仓库相对路径 ----
declare -A REPOS=(
  [abseil-cpp]=platform/external/abseil-cpp
  [e2fsprogs]=platform/external/e2fsprogs
  [libbrillo]=platform/external/libbrillo
  [libchrome]=platform/external/libchrome
  [libevent]=platform/external/libevent
  [protobuf]=platform/external/protobuf
  [selinux]=platform/external/selinux
  [system-extras]=platform/system/extras
  [libbase]=platform/system/libbase
  [liblog]=platform/system/logging
  [update_engine]=platform/system/update_engine
  [libsnapshot]=platform/system/fs/fs_mgr
)

MODE="apply"   # apply | reverse | check
SELECTED=()    # 空 = 全部

usage() {
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --check|-c)    MODE="check";   shift ;;
        --reverse|-R)  MODE="reverse"; shift ;;
        --help|-h)     usage 0 ;;
        -*)            echo "未知选项: $1"; usage 1 ;;
        *)             SELECTED+=("$1"); shift ;;
    esac
done

[[ -d "${PATCH_DIR}" ]] || { echo "错误: 补丁目录不存在 ${PATCH_DIR}"; exit 1; }

# 决定要处理的补丁列表
if [[ ${#SELECTED[@]} -gt 0 ]]; then
    PATCHES=()
    for name in "${SELECTED[@]}"; do
        name="${name%.patch}"
        [[ -f "${PATCH_DIR}/${name}.patch" ]] || { echo "错误: 补丁不存在 ${name}.patch"; exit 1; }
        PATCHES+=("${name}")
    done
else
    mapfile -t PATCHES < <(ls "${PATCH_DIR}"/*.patch 2>/dev/null | xargs -n1 basename | sed 's/\.patch$//' | sort)
fi

[[ ${#PATCHES[@]} -gt 0 ]] || { echo "错误: ${PATCH_DIR} 下没有补丁"; exit 1; }

case "${MODE}" in
    apply)   ACTION="应用"; ;;
    reverse) ACTION="回滚"; ;;
    check)   ACTION="检查"; ;;
esac

echo "=== ${ACTION} ${#PATCHES[@]} 个补丁 (${MODE}) ==="

fail=0
for name in "${PATCHES[@]}"; do
    repo="${REPOS[${name}]:-}"
    if [[ -z "${repo}" ]]; then
        echo "跳过 ${name}: 未映射到仓库（请检查 REPOS 表）"
        fail=1
        continue
    fi
    if [[ ! -d "${ROOT_DIR}/${repo}/.git" ]]; then
        echo "跳过 ${name}: 仓库不存在 ${repo}"
        fail=1
        continue
    fi

    patch="${PATCH_DIR}/${name}.patch"

    # 已应用判定：补丁的修改已存在于工作区时，反向 check 会通过
    already_applied() {
        git -C "${ROOT_DIR}/${repo}" apply --reverse --check "${patch}" >/dev/null 2>&1
    }

    case "${MODE}" in
        apply)
            if already_applied; then
                echo "跳过 ${name}: 补丁已应用"
            elif git -C "${ROOT_DIR}/${repo}" apply "${patch}" 2>/tmp/apply_patch_err; then
                echo "OK   ${name} -> ${repo}"
            else
                echo "失败 ${name} -> ${repo}"
                sed 's/^/      /' /tmp/apply_patch_err | head -6
                fail=1
            fi
            ;;
        reverse)
            if ! already_applied; then
                echo "跳过 ${name}: 补丁未应用（无需回滚）"
            elif git -C "${ROOT_DIR}/${repo}" apply -R "${patch}" 2>/tmp/apply_patch_err; then
                echo "OK   ${name} -> ${repo} 已回滚"
            else
                echo "失败 ${name} -> ${repo}"
                sed 's/^/      /' /tmp/apply_patch_err | head -6
                fail=1
            fi
            ;;
        check)
            if already_applied; then
                echo "已应用 ${name} -> ${repo}"
            elif git -C "${ROOT_DIR}/${repo}" apply --check "${patch}" 2>/tmp/apply_patch_err; then
                echo "可应用 ${name} -> ${repo}"
            else
                echo "冲突 ${name} -> ${repo}"
                sed 's/^/      /' /tmp/apply_patch_err | head -6
                fail=1
            fi
            ;;
    esac
done

echo "=== 完成 ==="
[[ "${fail}" -eq 0 ]]
