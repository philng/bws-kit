#!/bin/sh
# Build the release archive: dist/bws-kit-<version>.tar.gz and its .sha256.
# The version is the one in bws-kit itself; a tag must match it (release.yml).
set -eu
cd "$(dirname "$0")/.."
version=$(python3 -I bws-kit --version | cut -d' ' -f2)
name="bws-kit-$version"
rm -rf dist && mkdir -p "dist/$name"
cp bws-kit install.sh README.md "dist/$name/"
cp -R wordlists "dist/$name/"
# Same bytes for the same inputs: fixed order, owner and times.
tar -C dist --sort=name --owner=0 --group=0 --numeric-owner --mtime='2000-01-01 00:00Z' -cf - "$name" | gzip -n > "dist/$name.tar.gz"
rm -rf "dist/$name"
(cd dist && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256")
echo "dist/$name.tar.gz"
