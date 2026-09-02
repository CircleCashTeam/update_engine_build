/* Cygwin stub for <linux/capability.h>: Linux capability constants used by
 * the ported code (libcutils fs_config.cpp, erofs xattr.c). Values match Linux. */
#ifndef _CYGWIN_STUB_LINUX_CAPABILITY_H_
#define _CYGWIN_STUB_LINUX_CAPABILITY_H_

#include <linux/types.h>

#define CAP_CHOWN            0
#define CAP_DAC_OVERRIDE     1
#define CAP_DAC_READ_SEARCH  2
#define CAP_FOWNER           3
#define CAP_FSETID           4
#define CAP_KILL             5
#define CAP_SETGID           6
#define CAP_SETUID           7
#define CAP_SETPCAP          8
#define CAP_NET_BIND_SERVICE 10
#define CAP_NET_ADMIN        12
#define CAP_SYS_ADMIN        21
#define CAP_MKNOD            27
#define CAP_BLOCK_SUSPEND    36

/* vfs_cap_data and VFS_CAP_* macros from Linux <linux/capability.h> */
#define VFS_CAP_REVISION_MASK   0xFF000000
#define VFS_CAP_REVISION_SHIFT  24
#define VFS_CAP_REVISION_1      0x01000000
#define VFS_CAP_REVISION_2      0x02000000
#define VFS_CAP_FLAGS_EFFECTIVE 0x000001

struct vfs_cap_data {
    __le32 magic_etc;
    struct {
        __le32 permitted;
        __le32 inheritable;
    } data[2];
};

#endif /* _CYGWIN_STUB_LINUX_CAPABILITY_H_ */
