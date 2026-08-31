# libbrotli 的 srcs 使用了 glob 模式，bp2cmake 不展开，手动补齐源文件。
file(GLOB_RECURSE _brotli_srcs "platform/external/brotli/c/common/*.c"
    "platform/external/brotli/c/dec/*.c"
    "platform/external/brotli/c/enc/*.c")
if(_brotli_srcs)
    target_sources(libbrotli PRIVATE ${_brotli_srcs})
endif()
