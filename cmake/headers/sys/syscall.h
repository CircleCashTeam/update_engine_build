/* Cygwin stub for <sys/syscall.h>.
 *
 * Cygwin's newlib libc does not expose the glibc raw-syscall interface
 * (no __NR_* constants, and no raw syscall() wrapper). Code that includes
 * this header for the raw syscall interface is excluded on Cygwin via
 * `#if !defined(__CYGWIN__)` guards at the call sites; this stub only
 * provides a declaration so the include itself does not fail.
 */
#ifndef _CYGWIN_STUB_SYS_SYSCALL_H_
#define _CYGWIN_STUB_SYS_SYSCALL_H_

#ifdef __cplusplus
extern "C" {
#endif

/* Declare the historical libc syscall entry point (implemented by Cygwin
 * for a handful of legacy syscall numbers). Unused on Cygwin builds. */
long syscall(long number, ...);

#ifdef __cplusplus
}
#endif

#endif /* _CYGWIN_STUB_SYS_SYSCALL_H_ */
