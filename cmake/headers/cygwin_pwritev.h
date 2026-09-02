/* Cygwin compatibility: declare pwritev() (POSIX 2008, missing on Cygwin).
 * Implementation is provided by cmake/cygwin_compat.c, linked into targets
 * that use pwritev (e.g. libsnapshot_cow). */
#ifndef _CYGWIN_COMPAT_PWRITEV_H_
#define _CYGWIN_COMPAT_PWRITEV_H_

#include <sys/types.h>
#include <sys/uio.h>

#ifdef __cplusplus
extern "C" {
#endif

ssize_t pwritev(int fd, const struct iovec* iov, int iovcnt, off_t offset);

#ifdef __cplusplus
}
#endif

#endif /* _CYGWIN_COMPAT_PWRITEV_H_ */
