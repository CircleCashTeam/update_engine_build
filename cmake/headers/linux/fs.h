/* Cygwin stub for <linux/fs.h>.
 *
 * Cygwin has no Linux kernel headers. Only the ioctl constants actually used
 * by the ported code (libsnapshot_cow) are provided.
 */
#ifndef _CYGWIN_STUB_LINUX_FS_H_
#define _CYGWIN_STUB_LINUX_FS_H_

/* BLKGETSIZE64: _IOR(0x12, 114, size_t) -> 0x80081272 (Linux block ioctl). */
#define BLKGETSIZE64 0x80081272
#define BLKGETSIZE   0x1260
#define BLKSSZGET    0x1268
#define BLKFLSBUF    0x1261
#define BLKRRPART    0x125f
#define BLKROSET     0x125d
#define BLKROGET     0x125e
#define BLKDISCARD   0x1277
#define BLKSECDISCARD 0x1278
#define BLKDISCARDZEROES 0x127c
#define BLKZEROOUT   0x127f

#endif /* _CYGWIN_STUB_LINUX_FS_H_ */
