#!/bin/sh
# Install a pinned bws-kit release and the bws CLI it was tested with, for the
# current user (no root). Safe to rerun: an installed version is left alone.
#
#   sh install.sh 0.1.0                      # bws-kit 0.1.0 + its pinned bws
#   sh install.sh 0.1.0 --sha256 <sum>       # also check the release archive
#   sh install.sh 0.1.0 --no-bws             # you install bws yourself
#
# Puts bws-kit (and bws) in $BWS_KIT_BIN (default ~/.local/bin); releases are
# kept under $BWS_KIT_HOME (default ~/.local/share/bws-kit). Needs curl, tar,
# unzip, python3 (3.9+) and sha256sum or shasum.
set -eu

BWS_VERSION=2.0.0
# From Bitwarden's bws-sha256-checksums-2.0.0.txt (musl builds: no glibc needed).
bws_sum() {
  case $1 in
    x86_64-unknown-linux-musl) echo ea6eb18f1270388f12d15a35f919ccb3488d32a777433baefe883d561f46fc73 ;;
    aarch64-unknown-linux-musl) echo de61bfbacbcf6e3648ddc8dbd6ca8bb2245438ccf5f94d54129997528f5a752d ;;
    macos-universal) echo 67ab9bc345e2ec3b5dfddd116f938fdab79538042623a6bcca5ca0c1b0c42d95 ;;
    *) return 1 ;;
  esac
}

die() { echo "install.sh: $*" >&2; exit 1; }
version=${1:-}
[ -n "$version" ] || die "usage: sh install.sh <version> [--sha256 <sum>] [--no-bws]"
version=${version#v}
shift
want_sum="" with_bws=1
while [ $# -gt 0 ]; do
  case $1 in
    --sha256) want_sum=${2:?--sha256 needs a value}; shift ;;
    --no-bws) with_bws=0 ;;
    *) die "unknown option: $1" ;;
  esac
  shift
done

bin=${BWS_KIT_BIN:-$HOME/.local/bin}
home=${BWS_KIT_HOME:-$HOME/.local/share/bws-kit}
mkdir -p "$bin" "$home"
for t in curl tar unzip python3; do command -v "$t" >/dev/null || die "$t not found"; done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || die "python3 3.9 or newer needed"

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
check() { # file expected-sum
  got=$(sha256 "$1")
  [ "$got" = "$2" ] || die "checksum mismatch for $(basename "$1"): got $got, want $2"
}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# --- bws-kit ---
dest="$home/$version"
if [ -x "$dest/bws-kit" ]; then
  echo "bws-kit $version: already installed"
else
  url="https://github.com/philng/bws-kit/releases/download/v$version/bws-kit-$version.tar.gz"
  if [ -n "${BWS_KIT_ARCHIVE:-}" ]; then # tests: a local archive instead of the release
    cp "$BWS_KIT_ARCHIVE" "$tmp/kit.tar.gz"
  else
    curl -fsSL -o "$tmp/kit.tar.gz" "$url" || die "download failed: $url"
  fi
  [ -z "$want_sum" ] || check "$tmp/kit.tar.gz" "$want_sum"
  mkdir -p "$tmp/kit" && tar -xzf "$tmp/kit.tar.gz" -C "$tmp/kit"
  [ -x "$tmp/kit/bws-kit-$version/bws-kit" ] || die "unexpected archive layout"
  rm -rf "$dest" && mv "$tmp/kit/bws-kit-$version" "$dest"
  echo "bws-kit $version: installed"
fi
ln -sf "$dest/bws-kit" "$bin/bws-kit"

# --- bws ---
if [ "$with_bws" = 1 ]; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) target=x86_64-unknown-linux-musl ;;
    Linux-aarch64 | Linux-arm64) target=aarch64-unknown-linux-musl ;;
    Darwin-*) target=macos-universal ;;
    *) die "no pinned bws build for $(uname -s) $(uname -m): rerun with --no-bws and install bws yourself" ;;
  esac
  bdest="$home/bws-$BWS_VERSION"
  if [ -x "$bdest/bws" ]; then
    echo "bws $BWS_VERSION: already installed"
  else
    zip="bws-$target-$BWS_VERSION.zip"
    curl -fsSL -o "$tmp/$zip" "https://github.com/bitwarden/sdk-sm/releases/download/bws-v$BWS_VERSION/$zip" \
      || die "bws download failed"
    check "$tmp/$zip" "$(bws_sum "$target")"
    mkdir -p "$bdest" && unzip -oq "$tmp/$zip" bws -d "$bdest" && chmod 755 "$bdest/bws"
    echo "bws $BWS_VERSION: installed"
  fi
  ln -sf "$bdest/bws" "$bin/bws"
fi

case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo "Add $bin to your PATH (e.g. in ~/.profile): export PATH=\"$bin:\$PATH\"" ;;
esac
"$bin/bws-kit" --version
