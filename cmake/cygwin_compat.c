/* Cygwin compatibility shims.
 *
 * Cygwin's newlib libc lacks a few POSIX-2008 scatter/gather interfaces and
 * the glibc backtrace() family that the ported Android code uses. Provide
 * them here.
 */

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <unistd.h>

#include <unwind.h>

/* pwritev(fd, iov, iovcnt, offset): write iov buffers sequentially at offset. */
ssize_t pwritev(int fd, const struct iovec* iov, int iovcnt, off_t offset) {
    ssize_t total = 0;
    int i;
    for (i = 0; i < iovcnt; i++) {
        ssize_t n = pwrite(fd, iov[i].iov_base, iov[i].iov_len, offset + total);
        if (n < 0) {
            return (total > 0) ? total : -1;
        }
        total += n;
        if ((size_t)n < iov[i].iov_len) {
            break; /* short write */
        }
    }
    return total;
}

/* sendfile(out_fd, in_fd, *offset, count): copy up to count bytes from in_fd
 * at *offset to out_fd, advancing *offset. Cygwin lacks the Linux sendfile()
 * syscall; emulate with pread/write. */
ssize_t sendfile(int out_fd, int in_fd, off_t* offset, size_t count) {
    char buf[4096];
    off_t pos = *offset;
    ssize_t total = 0;
    while (count > 0) {
        size_t chunk = (count > sizeof(buf)) ? sizeof(buf) : count;
        ssize_t n = pread(in_fd, buf, chunk, pos);
        if (n <= 0) {
            break;
        }
        ssize_t w = write(out_fd, buf, n);
        if (w < 0) {
            return (total > 0) ? total : -1;
        }
        pos += w;
        total += w;
        count -= (size_t)w;
        if ((size_t)w < (size_t)n) {
            break; /* short write */
        }
    }
    *offset = pos;
    return total;
}

/* ---------------------------------------------------------------------------
 * backtrace() family.
 *
 * glibc provides these in libc; Cygwin's libc does not. Emulate with the
 * compiler's unwind machinery (_Unwind_Backtrace), which is available on
 * Cygwin through libgcc.
 */

struct cygwin_trace_arg {
    void** array;
    int count;
    int size;
};

static _Unwind_Reason_Code cygwin_trace_cb(struct _Unwind_Context* ctx,
                                           void* arg) {
    struct cygwin_trace_arg* t = (struct cygwin_trace_arg*)arg;
    if (t->count < t->size) {
        t->array[t->count] = (void*)_Unwind_GetIP(ctx);
    }
    t->count++;
    return _URC_NO_REASON;
}

int backtrace(void** buffer, int size) {
    struct cygwin_trace_arg t = {buffer, 0, size};
    _Unwind_Backtrace(cygwin_trace_cb, &t);
    return (t.count < size) ? t.count : size;
}

char** backtrace_symbols(void* const* buffer, int size) {
    /* Simplest portable representation: one "0x<addr>" string per frame.
     * Callers (e.g. libchrome stack_trace_posix.cc) handle NULL return, but
     * providing strings makes crash dumps far more useful. */
    char** syms = (char**)malloc((size_t)size * sizeof(char*));
    if (syms == NULL) {
        return NULL;
    }
    int i;
    for (i = 0; i < size; i++) {
        char buf[32];
        snprintf(buf, sizeof(buf), "0x%p", buffer[i]);
        syms[i] = strdup(buf);
        if (syms[i] == NULL) {
            int j;
            for (j = 0; j < i; j++) {
                free(syms[j]);
            }
            free(syms);
            return NULL;
        }
    }
    return syms;
}

void backtrace_symbols_fd(void* const* buffer, int size, int fd) {
    int i;
    for (i = 0; i < size; i++) {
        char buf[32];
        int n = snprintf(buf, sizeof(buf), "0x%p\n", buffer[i]);
        if (n > 0) {
            write(fd, buf, (size_t)n);
        }
    }
}

/* glibc exposes malloc as __libc_malloc; libchrome's memory_linux.cc calls it
 * directly. Cygwin's libc has no such alias — provide one. */
extern void* malloc(size_t size);
void* __libc_malloc(size_t size) {
    return malloc(size);
}
