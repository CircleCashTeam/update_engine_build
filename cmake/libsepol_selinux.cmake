# libsepol / libselinux 的 host 编译补丁。
# libsepol: glibc 已有 reallocarray，直接定义 HAVE_REALLOCARRAY
target_compile_options(libsepol PRIVATE "-DHAVE_REALLOCARRAY")
# libselinux: 固定 PCRE2 码位宽度，并链接 libsepol/libpcre2
target_compile_options(libselinux PRIVATE "-DPCRE2_CODE_UNIT_WIDTH=8")
target_link_libraries(libselinux PRIVATE libsepol)
target_link_libraries(libselinux PRIVATE libpcre2)
