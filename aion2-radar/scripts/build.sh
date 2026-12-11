#!/usr/bin/env bash
# AION2-Radar 一键构建（Windows 本地 VS2022 或 MinGW 交叉）
set -e
cd "$(dirname "$0")"

if command -v cmake >/dev/null 2>&1; then
  if [[ "$OSTYPE" == msys || "$OSTYPE" == cygwin || "$OSTYPE" == win32 ]] || command -v cl.exe >/dev/null 2>&1; then
    echo "[*] MSVC toolchain detected"
    cmake -B build -G "Visual Studio 17 2022" -A x64
    cmake --build build --config Release
  elif command -v x86_64-w64-mingw32-gcc-posix >/dev/null 2>&1; then
    echo "[*] MinGW cross toolchain detected"
    x86_64-w64-mingw32-cmake -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build
  else
    echo "[!] no MSVC / MinGW toolchain found; install VS2022 or mingw-w64" >&2
    exit 1
  fi
else
  echo "[!] cmake not found" >&2
  exit 1
fi

echo "[+] binary: $(find build -name 'radar.exe' | head -1)"
