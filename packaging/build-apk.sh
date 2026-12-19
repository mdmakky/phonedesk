#!/bin/sh
# Builds the signed release APK into packaging/dist/.
# The key password is typed in this terminal and only handed to Gradle through the environment.
# The first run creates the release key: keep a backup of it, every future update must use the same key.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
key="${PHONEDESK_KEYSTORE:-$HOME/.local/share/phonedesk/release.jks}"
export JAVA_HOME="${JAVA_HOME:-$HOME/Android/jdk}"

if [ ! -f "$key" ]; then
    mkdir -p "$(dirname "$key")" && chmod 700 "$(dirname "$key")"
    echo "No release key yet. Creating $key"
    echo "Choose a password and keep it safe. Without this key and password you cannot update the app."
    "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$key" -storetype PKCS12 -alias phonedesk \
        -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=PhoneDesk"
    chmod 600 "$key"
fi

printf "Release key password: "
stty -echo
trap 'stty echo' EXIT
read -r password
stty echo
echo

cd "$root/android"
PHONEDESK_KEYSTORE="$key" PHONEDESK_KEY_PASSWORD="$password" ./gradlew -q clean assembleRelease
version=$(sed -n 's/.*versionName = "\(.*\)".*/\1/p' app/build.gradle.kts)
mkdir -p "$here/dist"
out="$here/dist/PhoneDesk-$version.apk"
cp app/build/outputs/apk/release/app-release.apk "$out"
echo "Built $out"
"$JAVA_HOME/bin/keytool" -printcert -jarfile "$out" | sed -n 's/^.*SHA256: /Signed, certificate SHA-256: /p'
