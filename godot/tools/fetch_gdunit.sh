#!/bin/sh
# Fetch gdUnit4 (MIT, github.com/godot-gdunit-labs/gdUnit4), the Godot test framework, into addons/ for local
# test runs. It is not kept in the repository; this pins the version the tests were written against.
set -e
VERSION=v6.2.3
cd "$(dirname "$0")/.."
[ -f addons/gdUnit4/plugin.cfg ] && grep -q "version=\"${VERSION#v}\"" addons/gdUnit4/plugin.cfg && exit 0
tmp=$(mktemp -d)
git -c advice.detachedHead=false clone -q --depth 1 --branch "$VERSION" https://github.com/godot-gdunit-labs/gdUnit4 "$tmp/gdUnit4"
rm -rf addons/gdUnit4
mkdir -p addons
cp -R "$tmp/gdUnit4/addons/gdUnit4" addons/gdUnit4
rm -rf "$tmp"
echo "gdUnit4 $VERSION in addons/gdUnit4"
