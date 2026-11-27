#!/bin/sh
# Builds icons.jar from Icons.java. Needs javac and an Android SDK (ANDROID_HOME).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
sdk=${ANDROID_HOME:-$HOME/Android/Sdk}
platform=$(ls -d "$sdk"/platforms/android-* | sort -V | tail -1)
tools=$(ls -d "$sdk"/build-tools/* | sort -V | tail -1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
javac --release 11 -cp "$platform/android.jar" -d "$work" "$here/Icons.java"
"$tools/d8" --min-api 26 --lib "$platform/android.jar" --output "$here/icons.jar" "$work"/*.class
echo "Built $here/icons.jar"
