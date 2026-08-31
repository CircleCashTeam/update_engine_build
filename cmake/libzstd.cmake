# libzstd 的 srcs 使用了 glob 模式，bp2cmake 不展开，手动补齐源文件。
file(GLOB _zstd_srcs "platform/external/zstd/lib/**/*.c")
if(_zstd_srcs)
    target_sources(libzstd PRIVATE ${_zstd_srcs})
endif()
