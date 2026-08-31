# libevent - manual build (bp2cmake does not handle this repo well).
# See https://github.com/libevent/libevent
set(libevent_dir "${CMAKE_SOURCE_DIR}/platform/external/libevent")

set(libevent_cflags
    "-Wno-strict-aliasing"
    "-Wno-unused-parameter"
    "-Wno-tautological-compare"
    "-Werror"
)

set(libevent_srcs
    # core
    "${libevent_dir}/buffer.c"
    "${libevent_dir}/bufferevent.c"
    "${libevent_dir}/bufferevent_filter.c"
    "${libevent_dir}/bufferevent_pair.c"
    "${libevent_dir}/bufferevent_ratelim.c"
    "${libevent_dir}/bufferevent_sock.c"
    "${libevent_dir}/event.c"
    "${libevent_dir}/evmap.c"
    "${libevent_dir}/evthread.c"
    "${libevent_dir}/evthread_pthread.c"
    "${libevent_dir}/evutil.c"
    "${libevent_dir}/evutil_rand.c"
    "${libevent_dir}/evutil_time.c"
    "${libevent_dir}/listener.c"
    "${libevent_dir}/log.c"
    "${libevent_dir}/signal.c"
    "${libevent_dir}/strlcpy.c"

    # extra
    "${libevent_dir}/evdns.c"
    "${libevent_dir}/event_tagging.c"
    "${libevent_dir}/evrpc.c"
    "${libevent_dir}/http.c"

    "${libevent_dir}/poll.c"
    "${libevent_dir}/select.c"
)

set(libevent_includes
    "${libevent_dir}/include"
)

if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    list(APPEND libevent_srcs "${libevent_dir}/epoll.c")
    list(APPEND libevent_cflags "-D_GNU_SOURCE=1"
        "-DANDROID_HOST_MUSL" # dirty impl
        "-DEVENT__HAVE_ARC4RANDOM=1" # newer glibc already have this
    )
elseif(CMAKE_SYSTEM_NAME STREQUAL "Darwin")
    list(APPEND libevent_srcs "${libevent_dir}/kqueue.c")
elseif(CMAKE_SYSTEM_NAME STREQUAL "Android")
    list(APPEND libevent_srcs "${libevent_dir}/epoll.c")
    list(APPEND libevent_cflags "-D_GNU_SOURCE=1")
endif()

add_library(libevent ${libevent_srcs})
target_compile_options(libevent PRIVATE ${libevent_cflags})
target_include_directories(libevent
    PUBLIC ${libevent_includes}
    PRIVATE "${libevent_dir}/compat"
)
