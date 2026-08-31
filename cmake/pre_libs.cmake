# 必须在 include(generated_cmake/...) 之前定义的目标。
# fragment 中的 target_link_libraries 引用它们时，只有已存在的目标才会被当作
# CMake target 链接，否则会被当成 -l<name> 裸库名（导致 ld: 找不到 -lxxx）。

# ---- 缺失的库（不在 REPO_DIRS 中）：空 INTERFACE 存根，避免链接失败 ----
foreach(_missing_lib
        libprocessgroup_headers
        libsnapshot_flags_cc_lib)
    if(NOT TARGET ${_missing_lib})
        add_library(${_missing_lib} INTERFACE)
    endif()
endforeach()

# ---- bootimg_headers（mkbootimg 不在 REPO_DIRS，手动提供）----
add_library(bootimg_headers INTERFACE)
target_include_directories(bootimg_headers INTERFACE
    "platform/system/tools/mkbootimg/include/bootimg")

# ---- libstorage_literals_headers（fs_mgr 不在 REPO_DIRS，手动提供）----
add_library(libstorage_literals_headers INTERFACE)
target_include_directories(libstorage_literals_headers INTERFACE
    "platform/system/fs/fs_mgr/libstorage_literals")

# ---- liblz4（lz4 无 Android.bp，完全手动构建）----
set(_lz4_dir "${CMAKE_SOURCE_DIR}/platform/external/lz4")
add_library(liblz4 STATIC
    "${_lz4_dir}/lib/lz4.c"
    "${_lz4_dir}/lib/lz4hc.c"
    "${_lz4_dir}/lib/lz4frame.c"
    "${_lz4_dir}/lib/xxhash.c")
target_include_directories(liblz4 PUBLIC "${_lz4_dir}/lib")
