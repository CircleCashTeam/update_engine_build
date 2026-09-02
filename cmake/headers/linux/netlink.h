/* Cygwin 兼容 stub：linux/netlink.h（最小 netlink 定义）。
 * Cygwin sysroot 没有 <linux/netlink.h>，selinux 的 avc_internal.c 依赖
 * 这些结构/宏来编译 SELinux netlink 通知代码（运行时在 Cygwin 下不会生效）。
 * 仅供 Cygwin 交叉编译使用，不影响本机（Linux）构建。
 */
#ifndef _CYGWIN_LINUX_NETLINK_H
#define _CYGWIN_LINUX_NETLINK_H

#include <linux/types.h>
#include <stdint.h>
#include <sys/socket.h>

/* Netlink socket address (Linux <linux/netlink.h>) */
struct sockaddr_nl {
  sa_family_t nl_family;  /* AF_NETLINK */
  unsigned short nl_pad;
  __u32 nl_pid;           /* port ID (process ID) */
  __u32 nl_groups;        /* multicast groups mask */
};

struct nlmsghdr {
  __u32 nlmsg_len;        /* length of message including header */
  __u16 nlmsg_type;       /* message content */
  __u16 nlmsg_flags;      /* additional flags */
  __u32 nlmsg_seq;        /* sequence number */
  __u32 nlmsg_pid;        /* sending process port ID */
};

/* Flags values (minimal subset used by selinux) */
#define NLM_F_REQUEST 0x01
#define NLM_F_MULTI   0x02
#define NLM_F_ACK     0x04
#define NLM_F_ECHO    0x08
#define NLM_F_DUMP_INTR 0x10

/* Message types */
#define NLMSG_NOOP 0x1
#define NLMSG_ERROR 0x2
#define NLMSG_DONE 0x3
#define NLMSG_OVERRUN 0x4
#define NLMSG_MIN_TYPE 0x10

#define NLMSG_ALIGNTO 4U
#define NLMSG_ALIGN(len) (((len) + NLMSG_ALIGNTO - 1) & ~(NLMSG_ALIGNTO - 1))
#define NLMSG_HDRLEN ((int)NLMSG_ALIGN(sizeof(struct nlmsghdr)))
#define NLMSG_LENGTH(len) ((len) + NLMSG_HDRLEN)
#define NLMSG_SPACE(len) NLMSG_ALIGN(NLMSG_LENGTH(len))
#define NLMSG_DATA(nlh) ((void *)((char *)(nlh) + NLMSG_LENGTH(0)))
#define NLMSG_NEXT(nlh, len) ((len) -= NLMSG_ALIGN((nlh)->nlmsg_len), \
                              (struct nlmsghdr *)((char *)(nlh) + NLMSG_ALIGN((nlh)->nlmsg_len)))
#define NLMSG_OK(nlh, len) ((len) >= (int)sizeof(struct nlmsghdr) && \
                            (nlh)->nlmsg_len >= sizeof(struct nlmsghdr) && \
                            (nlh)->nlmsg_len <= (__u32)(len))
#define NLMSG_PAYLOAD(nlh, len) ((nlh)->nlmsg_len - NLMSG_SPACE((len)))

struct nlmsgerr {
  int error;
  struct nlmsghdr msg;
};

/* netlink socket protocols (subset) */
#define NETLINK_ROUTE 0
#define NETLINK_SELINUX 7

#ifndef PF_NETLINK
#define PF_NETLINK 16
#endif
#ifndef AF_NETLINK
#define AF_NETLINK PF_NETLINK
#endif

#endif /* _CYGWIN_LINUX_NETLINK_H */
