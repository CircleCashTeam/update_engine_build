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
