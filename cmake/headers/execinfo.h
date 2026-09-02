/* Cygwin stub for <execinfo.h>.
 *
 * Cygwin 3.0+ provides backtrace()/backtrace_symbols()/backtrace_symbols_fd()
 * in cygwin1.dll, but ships no <execinfo.h>. Declare them here so
 * libchrome's stack_trace_posix.cc can compile; the symbols resolve at link
 * time against cygwin1.dll.
 */
#ifndef _CYGWIN_STUB_EXECINFO_H_
#define _CYGWIN_STUB_EXECINFO_H_

#ifdef __cplusplus
extern "C" {
#endif

int backtrace(void** buffer, int size);
char** backtrace_symbols(void* const* buffer, int size);
void backtrace_symbols_fd(void* const* buffer, int size, int fd);

#ifdef __cplusplus
}
#endif

#endif /* _CYGWIN_STUB_EXECINFO_H_ */
