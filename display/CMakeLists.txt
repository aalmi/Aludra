# Builds the start program of the display and the program that runs its tests.
# The QML files are not compiled in: they are installed next to the program (tools/build.sh).
cmake_minimum_required(VERSION 3.25)
project(aludra_display VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 6.8 REQUIRED COMPONENTS Gui Quick Network QuickTest Test)
# Modules of QML lie below :/qt/qml/ (the default since Qt 6.5, named so that Qt does not warn).
qt_policy(SET QTP0001 NEW)

add_compile_options(-Wall -Wextra -Wpedantic)
# The checks build with this on (tools/lib.sh): the code has no warning with the compiler of the
# device. Off by default, so that a newer compiler with new warnings does not stop a build.
option(ALUDRA_WARNINGS_AS_ERRORS "Treat compiler warnings as errors" OFF)
if(ALUDRA_WARNINGS_AS_ERRORS)
    add_compile_options(-Werror)
endif()
add_compile_definitions(QT_NO_CAST_FROM_ASCII QT_NO_CAST_TO_ASCII QT_NO_FOREACH)

# Everything the start program and the test program share.
add_library(frame_host STATIC
    src/display_token.cpp
    src/event_parser.cpp
    src/file_guard.cpp
    src/fonts.cpp
    src/frame_stats.cpp
    src/host.cpp
    src/network_guard.cpp
    src/options.cpp
    src/screenshots.cpp
    src/stop_signals.cpp
)
target_include_directories(frame_host PUBLIC src)
target_link_libraries(frame_host PUBLIC Qt6::Quick Qt6::Network)
# QPlatformScreen, to switch the panel off (src/screen_power.h). Headers only: the call goes through
# the platform plugin. Private API of Qt, so tied to the Qt of the pinned Debian snapshot
# (build/pins.env), which the image of the device is built from too.
target_link_libraries(frame_host PRIVATE Qt6::GuiPrivate)

# What the start program offers the QML side as module `Frame.Host` (the types marked QML_ELEMENT).
# The description of the types for qmllint is generated into <build>/qmltypes/Frame/Host: a
# directory of its own, because Qt looks for modules next to the program, and at run time there is
# nothing to find on disk (the types are registered by the program itself).
qt_add_qml_module(frame_host
    URI Frame.Host
    VERSION 1.0
    NO_PLUGIN
    OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/qmltypes/Frame/Host
    SOURCES src/event_stream.cpp src/event_stream.h src/monotonic_clock.cpp src/monotonic_clock.h
        src/abort_record.cpp src/abort_record.h src/screen_power.cpp src/screen_power.h
        src/script_watchdog.cpp src/script_watchdog.h
        src/word_file.cpp src/word_file.h
)

add_executable(aludra-display src/main.cpp)
target_link_libraries(aludra-display PRIVATE frame_host)

add_executable(aludra-display-tests tests/main.cpp)
target_link_libraries(aludra-display-tests PRIVATE frame_host Qt6::QuickTest)

# Tests of the C++ parts that need no window (tests/units).
add_executable(aludra-display-units tests/units/main.cpp tests/units/tst_frame_stats.cpp
    tests/units/tst_event_parser.cpp tests/units/tst_event_stream.cpp tests/units/tst_file_guard.cpp
    tests/units/tst_monotonic_clock.cpp tests/units/tst_network_guard.cpp tests/units/tst_http.cpp
    tests/units/tst_screen_power.cpp)
target_link_libraries(aludra-display-units PRIVATE frame_host Qt6::Test)
# tst_http.cpp loads qml/app/Http.js from the sources.
target_compile_definitions(aludra-display-units PRIVATE
    ALUDRA_QML_DIR="${CMAKE_CURRENT_SOURCE_DIR}/qml")
add_executable(aludra-display-watchdog tests/units/tst_script_watchdog.cpp)
target_link_libraries(aludra-display-watchdog PRIVATE frame_host Qt6::Test)

# Check tool: puts a picture of the display next to its reference picture (tools/compare.sh).
add_executable(aludra-display-compare tools/compare.cpp)
target_link_libraries(aludra-display-compare PRIVATE Qt6::Gui)
