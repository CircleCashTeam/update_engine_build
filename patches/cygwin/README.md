# delta_generator Cygwin 移植 —— 源码补丁集

本目录保存 bpparser 项目把 `update_engine` 的 `delta_generator` 交叉移植到
Cygwin（`x86_64-pc-cygwin`，llvm-cygwin 工具链）过程中，**对 AOSP 源码的全部修改**。

`platform/` 下每个 AOSP 库都是独立 git 仓库，因此每个补丁对应一个仓库，
可在仓库根目录 `git apply` 直接重放。

## 应用方法

### 方式一：脚本（推荐）

`scripts/apply_patches.sh` 自动把 `patches/cygwin/` 下所有补丁按映射应用到各自仓库，
并自动识别"已应用"状态：

```sh
scripts/apply_patches.sh              # 应用全部补丁
scripts/apply_patches.sh libchrome    # 只应用指定补丁（可多个）
scripts/apply_patches.sh --check      # 只检查：输出 已应用/可应用/冲突
scripts/apply_patches.sh --reverse    # 回滚全部（还原干净源码）
scripts/apply_patches.sh -R libchrome # 回滚指定补丁
```

### 方式二：手动 git apply

在 bpparser 根目录执行：

```sh
git -C platform/external/libchrome  apply patches/cygwin/libchrome.patch
git -C platform/external/abseil-cpp apply patches/cygwin/abseil-cpp.patch
git -C platform/external/libevent   apply patches/cygwin/libevent.patch
git -C platform/external/libbrillo  apply patches/cygwin/libbrillo.patch
git -C platform/external/selinux    apply patches/cygwin/selinux.patch
git -C platform/system/update_engine apply patches/cygwin/update_engine.patch
git -C platform/system/fs/fs_mgr    apply patches/cygwin/libsnapshot.patch
git -C platform/external/protobuf   apply patches/cygwin/protobuf.patch
git -C platform/system/libbase      apply patches/cygwin/libbase.patch
git -C platform/system/logging      apply patches/cygwin/liblog.patch
git -C platform/external/e2fsprogs  apply patches/cygwin/e2fsprogs.patch
git -C platform/system/extras       apply patches/cygwin/system-extras.patch
```

回滚（还原干净源码）用 `git apply -R` 反向应用。

## 补丁清单

| 补丁 | 仓库 | 修改文件 | 内容 |
|------|------|---------|------|
| `libchrome.patch` | `external/libchrome` | 12 个文件（见下） | libchrome 的 Cygwin 平台适配（最大） |
| `abseil-cpp.patch` | `external/abseil-cpp` | `policy_checks.h`、`internal/sysinfo.cc`、`config.h` | 允许 Cygwin；`GetTID()` 用 `pthread_self()` 转换 |
| `libevent.patch` | `external/libevent` | `event-config.h` + **新增** `event-config-cygwin.h`、`glibc_arc4random_fix.h` | Cygwin 分支：undef epoll/eventfd/sendfile；`HAVE_ARC4RANDOM` |
| `libbrillo.patch` | `external/libbrillo` | `process.cc`、`process_reaper.cc` | `Start()` 用 `fork()+exec`（无 clone）；`HandleSIGCHLD` 用 `waitpid(-1,WNOHANG)` 替代 `waitid/P_ALL/WEXITED` |
| `selinux.patch` | `external/selinux` | `procattr.c`、`selinux_internal.h` | `selinux_gettid()` 用 `pthread_self()`；`__selinux_once` 直接 `pthread_once` |
| `update_engine.patch` | `system/update_engine` | `common/utils.cc` | 补 `<sys/ioctl.h>`、`__CYGWIN__` 下 include `<linux/fs.h>`；`Mount/UnmountFilesystem` 返回 false |
| `protobuf.patch` | `external/protobuf` | `port_def.inc`、`upb/port/def.inc` | setjmp/longjmp 的 Cygwin 分支 |
| `libbase.patch` | `system/libbase` | `file.cpp` | `__linux__ \|\| __CYGWIN__` 条件 |
| `liblog.patch` | `system/logging` | `logger_write.cpp` | `getprogname` 排除 `__CYGWIN__` |
| `e2fsprogs.patch` | `external/e2fsprogs` | `lib/ext2fs/getsize.c` | Cygwin 走 POSIX 分支（去掉把 Cygwin 当 Windows 的 `_get_osfhandle` 分支） |
| `system-extras.patch` | `system/extras` | `libfec/fec_open.cpp` | `__CYGWIN__` 下 include `<linux/fs.h>`（BLKGETSIZE64） |

### libchrome.patch 内部（12 文件）

| 文件 | 内容 |
|------|------|
| `build/build_config.h` | `__CYGWIN__` → `OS_LINUX=1` + `LIBC_GLIBC=1`；64 位文件符号宏映射：`off64_t→off_t`、`stat64→stat`、`fstat64→fstat`、`lstat64→lstat`、`lseek64→lseek`、`pread64→pread`、`pwrite64→pwrite`、`ftruncate64→ftruncate` |
| `base/posix/safe_strerror.cc` | `USE_HISTORICAL_STRERRO_R` 加 `__CYGWIN__`（Cygwin 的 `strerror_r` 是 GNU `char*` 版） |
| `base/process/launch_posix.cc` | Cygwin 无 raw syscall：`ResetChildSignalHandlers` 走 `signal()`、`clone_flags` 走 `fork()`、`ForkWithFlags` 与 `prctl` 排除 |
| `base/threading/platform_thread_posix.cc` | `CurrentId()` 落 `OS_POSIX` 分支（`reinterpret_cast<int64_t>(pthread_self())`，无 `gettid`） |
| `base/files/dir_reader_posix.h` | Cygwin 用 `dir_reader_fallback.h`（`readdir`），不用 `dir_reader_linux.h`（`__NR_getdents64` 不存在） |
| `base/threading/thread_local_storage.h/.cc/_posix.cc` | Cygwin `pthread_key_t` 是指针 → `TLSKey=intptr_t`，`GetTLSValue/AllocTLS/FreeTLS/SetTLSValue` 加 `reinterpret_cast` 转换 |
| `base/synchronization/lock_impl_posix.cc` | `PRIORITY_INHERITANCE_LOCKS_POSSIBLE` Cygwin 为 0（无 `PTHREAD_PRIO_INHERIT`） |
| `base/debug/stack_trace_posix.cc` | ucontext 寄存器 dump 块排除 Cygwin（Cygwin 用 `vregs[52]` 非 `gregs[]/REG_*`） |
| `base/strings/utf_string_conversion_utils.cc` | `WCHAR_T_IS_UTF16` 相关条件（避免 wchar_t 重复实例化） |
| `base/threading/platform_thread_linux.cc` | `prctl` include 与 `SetName()` 内 `prctl(PR_SET_NAME)` 排除 Cygwin |

## 重要说明

1. 这些补丁**只含源码修改**。要完整重现 Cygwin 构建，还需要根仓库（`bpparser` 根，非 AOSP 子仓库）的构建侧配置：
   - `build.sh`（native/cygwin/clean 三种模式，cygwin 用本机 aprotoc）
   - 根 `CMakeLists.txt`（Cygwin 分支：`-DABSL_ALLOW_CYGWIN`、`-D___wchar_t=__wchar_t`、`off64_t/lseek64/...` 宏映射、禁用 LTO、`APROTOC_EXECUTABLE`、strip `.exe` 路径）
   - `cmake/compat.cmake`（Cygwin 分支：各库 HEADER_FILE_ONLY 排除、include `cmake/headers` stub、补 `libchromeLinuxSrc` 源、`process_reaper.cc`/`avb_sysdeps_posix.c`/`avb_utils.cpp`、链接 `libavb` 等）
   - `cmake/cygwin_compat.c`（`pwritev`/`sendfile`/`backtrace` 系列/`__libc_malloc` 实现）
   - `cmake/headers/`（`linux/*.h`、`sys/*.h`、`execinfo.h` 等 Cygwin stub 头）
   - `cmake/libsepol_selinux.cmake`（`-Wno-missing-braces` 等）

2. 部分补丁（如 `protobuf.patch`、`libbase.patch`）可能包含移植前项目已有的修改，
   统一纳入以保证从干净 AOSP 源码可完整复现。

3. 生成命令（备忘）：
   ```sh
   git -C <repo> diff > patches/cygwin/<name>.patch
   ```
   新增文件需先 `git add -N` 才会计入 `git diff`。
