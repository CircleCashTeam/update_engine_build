# libsepol / libselinux 的 host 编译补丁。
# libsepol: glibc 已有 reallocarray，直接定义 HAVE_REALLOCARRAY
target_compile_options(libsepol PRIVATE "-DHAVE_REALLOCARRAY")
# Cygwin 下 in6_addr 为 union，IN6ADDR_ANY_INIT 初始化触发 -Wmissing-braces（被 -Werror 提升）；
# 且 char 用作数组下标触发 -Wchar-subscripts（Cygwin 默认 char 有符号）
if(CMAKE_SYSTEM_NAME STREQUAL "Cygwin")
    target_compile_options(libsepol PRIVATE "-Wno-missing-braces" "-Wno-char-subscripts")
endif()
# libselinux: 固定 PCRE2 码位宽度，并链接 libsepol/libpcre2
target_compile_options(libselinux PRIVATE "-DPCRE2_CODE_UNIT_WIDTH=8")
target_link_libraries(libselinux PRIVATE libsepol)
target_link_libraries(libselinux PRIVATE libpcre2)
