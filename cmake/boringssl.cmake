# boringssl 的 asm 文件 bp2cmake 无法正确处理（target_sources 行超长被截断），
# 使用 C 软件 fallback。
target_compile_options(libcrypto PRIVATE -DOPENSSL_NO_ASM)
target_compile_options(bcm_object PRIVATE -DOPENSSL_NO_ASM)
