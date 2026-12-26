#!/bin/bash
# 手动安装 Android SDK / NDK, 绕过 buildozer 1.5 在 py3.12 下的下载 bug
set -e
SDK=/root/.buildozer/android/platform/android-sdk
NDK=/root/.buildozer/android/platform/android-ndk-r25b
mkdir -p /root/.buildozer/android/platform

echo "===== 1. 下载 commandline-tools ====="
curl -L --retry 3 --max-time 900 -o /tmp/clt.zip \
  https://dl.google.com/android/repository/commandlinetools-linux-6514223_latest.zip
ls -lh /tmp/clt.zip

echo "===== 2. 解压并整理目录 ====="
rm -rf "$SDK"
mkdir -p "$SDK"
unzip -q /tmp/clt.zip -d "$SDK"
rm -rf "$SDK/cmdline-tools/latest"
mkdir -p "$SDK/cmdline-tools"
mv "$SDK/cmdline-tools/bin" "$SDK/cmdline-tools/latest_tmp" 2>/dev/null || true
# 官方 zip 解压出来是 cmdline-tools/{bin,lib,...}, 需要包一层 latest
if [ ! -d "$SDK/cmdline-tools/latest" ]; then
  mkdir -p "$SDK/cmdline-tools/latest"
  for f in "$SDK"/cmdline-tools/*; do
    b=$(basename "$f")
    [ "$b" = "latest" ] && continue
    mv "$f" "$SDK/cmdline-tools/latest/$b"
  done
fi
ln -sfn "$SDK/cmdline-tools/latest" "$SDK/tools"
ls "$SDK/tools/bin/sdkmanager" && echo "sdkmanager OK"

echo "===== 3. 下载 NDK r25b ====="
curl -L --retry 3 --max-time 1800 -o /tmp/ndk.zip \
  https://dl.google.com/android/repository/android-ndk-r25b-linux.zip
ls -lh /tmp/ndk.zip
rm -rf /tmp/ndkex "$NDK"
mkdir -p /tmp/ndkex
unzip -q /tmp/ndk.zip -d /tmp/ndkex
mv /tmp/ndkex/android-ndk-r25b "$NDK"
ls "$NDK/source.properties" && echo "NDK OK"
echo "===== 全部完成 ====="
