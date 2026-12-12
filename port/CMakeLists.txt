# toohuman - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake.

cmake_minimum_required(VERSION 3.25)
project(toohuman LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

include(generated/rexglue.cmake)

# Sources
set(TOOHUMAN_SOURCES
    src/main.cpp
    src/guest_hooks.cpp
    src/playtest_state.cpp
)

if(WIN32)
    add_executable(toohuman WIN32 ${TOOHUMAN_SOURCES})
else()
    add_executable(toohuman ${TOOHUMAN_SOURCES})
endif()

rexglue_setup_target(toohuman GPU_PLUGINS xenos)

if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_custom_command(TARGET toohuman POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            $<TARGET_FILE:rex::runtime>
            $<TARGET_FILE_DIR:toohuman>
        VERBATIM
    )
endif()

# Standalone tools are never part of a normal game build.
find_package(OpenSSL QUIET COMPONENTS Crypto)
if(TARGET OpenSSL::Crypto)
    add_executable(check_save EXCLUDE_FROM_ALL src/check_save.cpp)
    target_link_libraries(check_save PRIVATE rex::runtime OpenSSL::Crypto)
    rexglue_apply_target_settings(check_save)
endif()

if(TARGET toohuman_recomp AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_executable(check_guest EXCLUDE_FROM_ALL
        tests/check_guest.cpp src/guest_hooks.cpp src/playtest_state.cpp)
    target_include_directories(check_guest PRIVATE src ${REXGLUE_ENTRYPOINT_INCLUDE_DIR})
    target_link_libraries(check_guest PRIVATE toohuman_recomp rex::runtime)
    rexglue_apply_target_settings(check_guest)
endif()
