/* Cygwin stub for <sys/sendfile.h>.
 *
 * Cygwin has no sendfile(). Declare it here; the implementation lives in
 * cmake/cygwin_compat.c and is linked into the payload libraries.
 */
#ifndef _CYGWIN_STUB_SYS_SENDFILE_H_
#define _CYGWIN_STUB_SYS_SENDFILE_H_

#include <sys/types.h>

#ifdef __cplusplus
extern "C" {
#endif

ssize_t sendfile(int out_fd, int in_fd, off_t* offset, size_t count);

#ifdef __cplusplus
}
#endif

#endif /* _CYGWIN_STUB_SYS_SENDFILE_H_ */
