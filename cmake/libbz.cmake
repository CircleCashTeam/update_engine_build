# libbz 的 srcs 使用了变量/filegroup，bp2cmake 生成 dummy，手动补齐源文件。
set(_bzip2_dir "${CMAKE_SOURCE_DIR}/platform/external/bzip2")
target_sources(libbz PRIVATE
    "${_bzip2_dir}/blocksort.c"
    "${_bzip2_dir}/bzlib.c"
    "${_bzip2_dir}/compress.c"
    "${_bzip2_dir}/crctable.c"
    "${_bzip2_dir}/decompress.c"
    "${_bzip2_dir}/huffman.c"
    "${_bzip2_dir}/randtable.c"
    "${_bzip2_dir}/spewG.c")
