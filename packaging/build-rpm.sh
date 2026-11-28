#!/bin/sh
# Builds a noarch RPM from the committed sources into packaging/dist.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
version=$(sed -n 's/^Version: *//p' "$here/realink.spec")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/SOURCES" "$here/dist"
git -C "$here/.." archive --prefix="realink-$version/" -o "$work/SOURCES/realink-$version.tar.gz" HEAD realink data LICENSE
rpmbuild --define "_topdir $work" -bb "$here/realink.spec" >/dev/null
cp "$work"/RPMS/noarch/*.rpm "$here/dist/"
ls "$here/dist"
