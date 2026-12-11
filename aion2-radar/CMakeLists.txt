cmake_minimum_required(VERSION 3.16)
project(AION2-Radar LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT WIN32)
    message(FATAL_ERROR "AION2-Radar targets Windows (Win32 API + ReadProcessMemory). Build on Windows or cross-compile with x86_64-w64-mingw32-gcc-posix.")
endif()

add_executable(radar WIN32
    src/main.cpp
    src/config.cpp
    src/process.cpp
    src/memory.cpp
    src/ue5.cpp
    src/names.cpp
    src/radar.cpp
)

target_link_libraries(radar PRIVATE user32 gdi32 shell32 ole32)

# Release: 静态链接 CRT，减小部署面
if(MSVC)
    target_compile_options(radar PRIVATE /W4 /O2)
    set_property(TARGET radar PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded")
else()
    target_compile_options(radar PRIVATE -Wall -Wextra -O2 -municode -mwindows)
    target_link_options(radar PRIVATE -static -static-libgcc -static-libstdc++)
endif()
