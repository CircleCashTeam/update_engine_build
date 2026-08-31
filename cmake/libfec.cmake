# libfec 的头文件依赖（ext4_utils / libcrypto_utils / libutils 的头文件目录）。
target_include_directories(libfec PRIVATE
    "platform/system/extras/ext4_utils/include"
    "platform/system/core/libcrypto_utils/include"
    "platform/system/core/libutils/include")
