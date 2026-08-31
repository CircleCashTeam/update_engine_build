# liberofs 的 srcs 使用了 glob 模式，bp2cmake 不展开，手动补齐源文件。

# ---- 生成 erofs-utils-version.h（genrule 产物，被 liberofs 以 -include 引入）----
file(STRINGS "${CMAKE_SOURCE_DIR}/platform/external/erofs-utils/VERSION" _erofs_ver
    REGEX "[0-9][^\\n]*|.*" LIMIT_COUNT 1)
string(STRIP "${_erofs_ver}" _erofs_ver)
if(NOT _erofs_ver OR NOT _erofs_ver MATCHES "[0-9]")
    set(_erofs_ver "1.0.0")
endif()
string(REGEX MATCH "[0-9]+\\.[0-9]+\\.[0-9]+" _erofs_ver "${_erofs_ver}")
file(WRITE "${CMAKE_BINARY_DIR}/erofs_headers/erofs-utils-version.h"
    "#define PACKAGE_VERSION \"${_erofs_ver}\"\n")
target_include_directories(liberofs PRIVATE "${CMAKE_BINARY_DIR}/erofs_headers")

# ---- 补齐源文件 ----
file(GLOB _erofs_srcs "platform/external/erofs-utils/lib/*.c")
list(FILTER _erofs_srcs EXCLUDE REGEX "compressor_libdeflate|compressor_libzstd")
if(_erofs_srcs)
    target_sources(liberofs PRIVATE ${_erofs_srcs})
endif()

# ---- bp2cmake 把 "-include erofs-utils-version.h" 当作单个参数，clang 无法解析。
#      移除该错误 flag，改为正确的两参数形式。----
get_property(_erofs_opts TARGET liberofs PROPERTY COMPILE_OPTIONS)
set(_erofs_new "")
foreach(_o IN LISTS _erofs_opts)
    if(NOT _o MATCHES "include.*erofs-utils-version\\.h")
        list(APPEND _erofs_new "${_o}")
    endif()
endforeach()
set_property(TARGET liberofs PROPERTY COMPILE_OPTIONS ${_erofs_new})
target_compile_options(liberofs PRIVATE
    "SHELL:-include ${CMAKE_BINARY_DIR}/erofs_headers/erofs-utils-version.h")
