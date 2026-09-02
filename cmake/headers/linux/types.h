/* Cygwin 兼容 stub：linux/types.h（内核基本类型）。
 * Cygwin sysroot 没有 <linux/types.h>，selinux 的 avc_internal.c 需要这些类型。
 * 仅供 Cygwin 交叉编译使用，不影响本机（Linux）构建。
 */
#ifndef _CYGWIN_LINUX_TYPES_H
#define _CYGWIN_LINUX_TYPES_H

#include <stdint.h>

typedef uint8_t  __u8;
typedef uint16_t __u16;
typedef uint32_t __u32;
typedef uint64_t __u64;
typedef int8_t   __s8;
typedef int16_t  __s16;
typedef int32_t  __s32;
typedef int64_t  __s64;

/* little/big-endian access types used by erofs_fs.h and friends */
typedef uint16_t __le16;
typedef uint32_t __le32;
typedef uint64_t __le64;
typedef uint16_t __be16;
typedef uint32_t __be32;
typedef uint64_t __be64;

#endif /* _CYGWIN_LINUX_TYPES_H */
