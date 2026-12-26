[app]

# 应用显示名
title = 免费节点

# 包名 (com.xxx.yyy)
package.name = freenode
package.domain = org.freenode

# 源码目录
source.dir = .
source.include_exts = py,png,jpg,ttc,otf,json,yaml,txt,atlas
source.exclude_dirs = output,bin,.buildozer,.git,.github,__pycache__

version = 1.0

# 依赖: Kivy UI + 抓取/解析/二维码所需库
requirements = python3,kivy==2.3.1,requests,urllib3,charset-normalizer,idna,certifi,pyyaml,qrcode,pillow

orientation = portrait
fullscreen = 0

# 网络权限 (抓取节点 + 局域网访问 WIFI 状态)
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,WAKE_LOCK

# Android API / NDK
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

# 日志: 只看 python 输出
android.logcat_filters = *:S python:D

# 使用系统已安装的 ant, 避免 buildozer 下载失败
android.ant_path = /usr

[buildozer]
log_level = 2
warn_on_root = 0
