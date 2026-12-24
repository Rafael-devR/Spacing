#!/usr/bin/env bash
# Compila o Spacing nativo e gera o APK (docs/design/PORTE_RUST.md). Precisa de: Rust com o alvo aarch64-linux-android,
# cargo-ndk, Android SDK e NDK (ANDROID_HOME, ANDROID_NDK_HOME) e Java 21. No dia a dia, o GitHub faz isso (native-apk.yml).
set -euo pipefail
cd "$(dirname "$0")"
# na sessão da nuvem o SDK fica aqui (script de preparo do ambiente)
if [ -z "${ANDROID_HOME:-}" ] && [ -d /opt/android-sdk ]; then
  export ANDROID_HOME=/opt/android-sdk
fi
if [ -z "${ANDROID_NDK_HOME:-}" ] && [ -d "${ANDROID_HOME:-}/ndk" ]; then
  ANDROID_NDK_HOME=$(ls -d "$ANDROID_HOME"/ndk/* | sort -V | tail -1)
  export ANDROID_NDK_HOME
fi
cargo ndk -t arm64-v8a -P 26 -o android/app/src/main/jniLibs build --release -p spacing-app --lib
cd android
./gradlew assembleDebug --no-daemon "$@"
echo "APK: $(pwd)/app/build/outputs/apk/debug/app-debug.apk"
