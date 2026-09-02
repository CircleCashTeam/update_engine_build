# 全局兼容处理：C++23 模式下的标准库传递包含缺失，以及
# libsnapshot_flags_cc_lib（aconfig 生成）的 stub 头文件目录注入。

# 部分 AOSP 源码在 C++23 模式下缺少 <cstring>/<cmath> 等标准库包含，
# 强制包含 cxx23_compat.h。
target_compile_options(libsnapshot_cow PRIVATE
    "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cxx23_compat.h")
target_compile_options(libpuffdiff PRIVATE
    "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cxx23_compat.h")

# libsnapshot_flags_cc_lib（aconfig 生成）的 stub 头文件
target_include_directories(libsnapshot_cow PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
target_include_directories(libsnapshot PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
target_include_directories(libsnapshot_static PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
target_include_directories(libsnapshot_nobinder PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
target_include_directories(libsnapshot_init PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")

# =====================================================================
# Cygwin 移植：部分源文件依赖 Linux 特有头文件，不参与编译
# =====================================================================
if(CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    # libbase 的 cmsg.cpp 依赖 <sys/user.h>（Linux 特有），Cygwin 无此头
    set_source_files_properties(
        "${CMAKE_SOURCE_DIR}/platform/system/libbase/cmsg.cpp"
        PROPERTIES HEADER_FILE_ONLY TRUE)
    # libbase 使用 glibc 的 off64_t，Cygwin 下映射为 off_t（同为 64 位）
    target_compile_options(libbase PRIVATE "-Doff64_t=off_t")
    # libselinux 的 android 专属源文件依赖 Linux 内核头（linux/magic.h 等），Cygwin 下不编译
    set_source_files_properties(
        "${CMAKE_SOURCE_DIR}/platform/external/selinux/libselinux/src/android/android.c"
        "${CMAKE_SOURCE_DIR}/platform/external/selinux/libselinux/src/android/android_seapp.c"
        PROPERTIES HEADER_FILE_ONLY TRUE)
    # libselinux 的 load_policy.c 用 Linux 版 5 参数 mount()/umount2()/MS_* 标志，
    # Cygwin 无这些接口，且这些函数（selinux_mkload_policy 等）无调用者，不编译
    set_source_files_properties(
        "${CMAKE_SOURCE_DIR}/platform/external/selinux/libselinux/src/load_policy.c"
        PROPERTIES HEADER_FILE_ONLY TRUE)
    # libselinux 依赖 <linux/netlink.h>/<linux/types.h>，用 cmake/headers 下的 Cygwin stub
    target_include_directories(libselinux PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # libchrome 的 <sys/syscall.h>（Cygwin 无 raw syscall 接口），用 cmake/headers 下的 stub
    target_include_directories(chrome PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # libchrome string16.cc 仅在 WCHAR_T_IS_UTF32 时提供实现；Cygwin 是 2 字节
    # wchar_t (WCHAR_T_IS_UTF16)，功能由 string16.h 的 inline 实现提供，与 Windows 相同
    set_source_files_properties(
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/strings/string16.cc"
        PROPERTIES HEADER_FILE_ONLY TRUE)
    # libsnapshot_cow 用 pwritev（POSIX 2008，Cygwin 无），注入声明 + 附加实现源
    target_compile_options(libsnapshot_cow PRIVATE
        "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cygwin_pwritev.h")
    target_sources(libsnapshot_cow PRIVATE "${CMAKE_SOURCE_DIR}/cmake/cygwin_compat.c")
    # liberofs 定义 HAVE_LINUX_TYPES_H 会 include <linux/types.h>，用 cmake/headers stub
    target_include_directories(liberofs PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # libfec：<sys/syscall.h> 用 stub；日志走 FEC_NO_KLOG（GetThreadId 跨平台），
    # 避免 KLOG + syscall(SYS_gettid)（Cygwin 无 kernel log / SYS_gettid）
    target_include_directories(libfec PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    target_compile_options(libfec PRIVATE "-DFEC_NO_KLOG")
    # libcutils fs_config.cpp 依赖 <linux/capability.h>，用 cmake/headers stub
    target_include_directories(libcutils PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # libpuffpatch 用 glibc 的 TEMP_FAILURE_RETRY（Cygwin 无），注入兼容宏
    target_compile_options(libpuffpatch PRIVATE
        "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cygwin_glibc_compat.h")
    # libpayload_consumer utils.cc 用 sendfile（Cygwin 无），用 stub + cygwin_compat.c 实现
    target_include_directories(libpayload_consumer PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # libpayload_consumer 也用 glibc 的 TEMP_FAILURE_RETRY / MS_* mount 标志，注入兼容宏
    target_compile_options(libpayload_consumer PRIVATE
        "SHELL:-include ${CMAKE_SOURCE_DIR}/cmake/headers/cygwin_glibc_compat.h")
    # libpayload_generator 依赖 erofs 头（linux/types.h）与 sys/user.h，用 cmake/headers stub
    target_include_directories(libpayload_generator PRIVATE "${CMAKE_SOURCE_DIR}/cmake/headers")
    # ---- 链接期补源：bp2cmake 生成的源列表只在 Linux/Android 分支加入以下文件 ----
    # libchrome：bp2cmake 的 libchromeLinuxSrc（仅 Linux/Android 分支加入）里有多个
    # Cygwin 可用的文件，链接期补回。它们只依赖 POSIX 接口或 /proc 字符串访问
    #（Cygwin 提供 /proc 伪文件系统），编译安全。
    # - sys_string_conversions_posix.cc：SysNativeMBToWide/SysWideToNativeMB
    #   （WCHAR_T_IS_UTF16 下走 #else 分支）
    # - platform_thread_internal_posix.cc + platform_thread_linux.cc：InitThreading/
    #   TerminateOnThread/GetDefaultThreadStackSize/SetName/internal::ThreadPriorityToNiceValue
    #   （kThreadPriorityToNiceValueMap 在 linux.cc；prctl 已按 __CYGWIN__ 排除）
    # - shared_memory_posix.cc：SharedMemory 实现（ashmem 在 OS_ANDROID 内，Cygwin 跳过）
    # - process/internal_linux.cc + process_handle_linux.cc：GetParentProcessId
    # - process/memory_linux.cc：UncheckedMalloc/UncheckedCalloc（USE_TCMALLOC 默认关闭）
    # - process_info/process_iterator/process_metrics/sys_info_linux/unix_domain_socket/
    #   file_util_linux：读 /proc、AF_UNIX、statfs（Cygwin 有 <sys/vfs.h>）
    # 注：file_path_watcher_linux.cc 依赖 inotify（Cygwin 无），不加入
    target_sources(chrome PRIVATE
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/strings/sys_string_conversions_posix.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/threading/platform_thread_internal_posix.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/threading/platform_thread_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/memory/shared_memory_posix.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/internal_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/memory_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/process_handle_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/process_info_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/process_iterator_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/process/process_metrics_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/sys_info_linux.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/posix/unix_domain_socket.cc"
        "${CMAKE_SOURCE_DIR}/platform/external/libchrome/base/files/file_util_linux.cc")
    # backtrace/backtrace_symbols/backtrace_symbols_fd 由 cygwin_compat.c 提供
    #（stack_trace_posix.cc 引用），编入 chrome 保证符号可解析
    target_sources(chrome PRIVATE "${CMAKE_SOURCE_DIR}/cmake/cygwin_compat.c")
    # libbrillo：process_reaper.cc 提供 ProcessReaper::Register/WatchForChild/~ProcessReaper
    #（subprocess.h 引用）。Cygwin 自带 <sys/signalfd.h>（类型），仅缺 waitid/P_ALL/WEXITED，
    # 由 process_reaper.cc 的 __CYGWIN__ 分支用 waitpid(-1, WNOHANG) 替代
    target_sources(libbrillo PRIVATE
        "${CMAKE_SOURCE_DIR}/platform/external/libbrillo/brillo/process_reaper.cc")
    # libavb：avb_sysdeps_posix.c 提供 avb_memcpy/avb_memcmp/avb_printv/avb_abort 等
    target_sources(libavb PRIVATE
        "${CMAKE_SOURCE_DIR}/platform/external/avb/libavb/avb_sysdeps_posix.c")
    # libfec：avb_utils.cpp 提供 parse_vbmeta_from_footer/parse_avb_image，需链接 libavb
    target_sources(libfec PRIVATE
        "${CMAKE_SOURCE_DIR}/platform/system/extras/libfec/avb_utils.cpp")
    target_link_libraries(libfec PRIVATE libavb)
endif()

# bsdiff 依赖 libutils 的 utils/Compat.h 头文件（header lib 传播缺失）
target_include_directories(libbspatch PRIVATE "platform/system/core/libutils/include")
target_include_directories(libbsdiff PRIVATE "platform/system/core/libutils/include")
