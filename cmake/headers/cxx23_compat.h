// C++23 兼容头：部分 AOSP 旧代码依赖 C++17 的标准库传递包含。
// 在 C++23 模式下，<cstring>/<cmath> 等头文件不再保证被其他头文件间接包含。
// 强制包含这些头文件以修复 std::memcpy、log2、std::memmove 等未声明错误。
// 同时处理 libchrome 头文件缺少 <stdint.h> 的问题（uintptr_t 未定义）。
#include <stdint.h>
#ifdef __cplusplus
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <cstdint>
#include <climits>
#include <cstdio>
#include <algorithm>
#include <utility>
#include <iterator>
#include <memory>
#include <new>
#endif