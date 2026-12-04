[app]
title = YABRE
package.name = yabre
package.domain = bf.yabre.app
version = 0.1

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,json

requirements = python3,kivy,pillow,urllib3,certifi,idna,charset-normalizer

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE,RECORD_AUDIO,CAMERA,READ_EXTERNAL_STORAGE,READ_MEDIA_IMAGES

android.api = 33
android.minapi = 24
android.sdk = 33
android.build_tools_version = 33.0.2
android.archs = arm64-v8a
