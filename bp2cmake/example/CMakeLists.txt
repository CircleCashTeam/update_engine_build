# Auto-generated CMakeLists.txt from android.bp
# Do not edit by hand; regenerate with bp2cmake.

cmake_minimum_required(VERSION 3.14)
project(android_bp_project LANGUAGES CXX)

# ---- enable testing if any cc_test modules exist ----
if(NOT CMAKE_TEST_ENABLED)
enable_testing()
set(CMAKE_TEST_ENABLED TRUE)
endif()

add_library(lib_defaults INTERFACE)
target_compile_options(lib_defaults INTERFACE -fvisibility=hidden)
target_compile_options(lib_defaults INTERFACE -std=c++17)
target_include_directories(lib_defaults INTERFACE include)

add_library(libfoo_static STATIC
    src/foo.cpp
    src/foo_util.c
)
target_compile_options(libfoo_static PRIVATE -Wall -Werror -Wextra -DBUILD_STATIC)
target_include_directories(libfoo_static PUBLIC external/bar/include)
target_include_directories(libfoo_static PRIVATE src)
target_link_libraries(libfoo_static PRIVATE libbar_static liblog)
target_link_libraries(libfoo_static PRIVATE lib_defaults)

add_library(libfoo SHARED
    src/foo.cpp
    src/foo_util.c
)
target_compile_options(libfoo PRIVATE -Wall -Werror -Wextra)
target_include_directories(libfoo PUBLIC include)
target_link_libraries(libfoo PRIVATE -Wl,--whole-archive libbaz -Wl,--no-whole-archive liblog libcutils)
target_link_options(libfoo PRIVATE -Wl,--no-undefined)
target_link_libraries(libfoo PRIVATE lib_defaults)

add_executable(foo_tool
    src/main.cpp
)
target_compile_options(foo_tool PRIVATE -Wall -Werror -Wextra)
target_include_directories(foo_tool PUBLIC include)
target_link_libraries(foo_tool PRIVATE libfoo_static)

add_executable(foo_test
    test/foo_test.cpp
)
target_compile_options(foo_test PRIVATE -DUNIT_TEST)
target_link_libraries(foo_test PRIVATE libfoo_static)
add_test(NAME foo_test COMMAND foo_test)

set(foo_headers_SOURCES include/foo.h include/foo_util.h)
add_custom_target(foo_headers SOURCES include/foo.h include/foo_util.h)

add_library(libfoo_headers INTERFACE)
target_include_directories(libfoo_headers INTERFACE include)

