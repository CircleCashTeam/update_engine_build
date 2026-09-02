/* Cygwin compatibility: glibc macros missing from Cygwin's newlib libc. */
#ifndef _CYGWIN_GLIBC_COMPAT_H_
#define _CYGWIN_GLIBC_COMPAT_H_

#include <errno.h>

/* glibc <unistd.h> defines TEMP_FAILURE_RETRY under _GNU_SOURCE; Cygwin does
 * not. Provide the same semantics: retry the expression on EINTR. */
#ifndef TEMP_FAILURE_RETRY
#define TEMP_FAILURE_RETRY(expression) \
    (__extension__ \
     ({ long int __result; \
        do __result = (long int)(expression); \
        while (__result == -1L && errno == EINTR); \
        __result; }))
#endif

/* Linux mount(2) flags from <sys/mount.h>; Cygwin's mount() is the 3-arg
 * POSIX interface and its header does not define these. */
#ifndef MS_RDONLY
#define MS_RDONLY      1
#define MS_NOSUID      2
#define MS_NODEV       4
#define MS_NOEXEC      8
#define MS_SYNCHRONOUS 16
#define MS_REMOUNT     32
#define MS_BIND        4096
#endif

#endif /* _CYGWIN_GLIBC_COMPAT_H_ */
