#!/usr/bin/env bash
# Download a2a-cli v0.5.0 (the A2A project's command-line client) into .tools/, checking its SHA-256.
# Linux and macOS. On Windows, download a2a_0.5.0_windows_amd64.zip from the same release page, check it with
# Get-FileHash, and run a2a.exe from PowerShell.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
VER=0.5.0
OS=$(uname -s | tr 'A-Z' 'a-z'); ARCH=$(uname -m)
case "$ARCH" in x86_64|amd64) ARCH=amd64 ;; arm64|aarch64) ARCH=arm64 ;; *) echo "unsupported CPU $ARCH" >&2; exit 1 ;; esac
case "$OS-$ARCH" in
  linux-amd64) SUM=2f2a3f93d477b2f84f72c6df798f8e226d360953fd28602426436e6acfc0cbfe ;;
  linux-arm64) SUM=22a2aee1aa4712688772eb0f42bf48bf3dc3c17ccc71f34a1e89c6e3841ea5bb ;;
  darwin-amd64) SUM=991dbbeaf96373c5e20f01169a8bc151ce22284ffc7b801218f037b797fcb420 ;;
  darwin-arm64) SUM=7ea14b45db10ae8f2f3499949b260c33d96aea882289ac2a4e4ea7279158cb62 ;;
  *) echo "no a2a-cli build for $OS-$ARCH here: see the README (Windows: the zip)" >&2; exit 1 ;;
esac
F="a2a_${VER}_${OS}_${ARCH}.tar.gz"
mkdir -p "$REPO/.tools"
cd "$REPO/.tools"
if [ ! -x a2a ]; then
  curl -fsSLo "$F" "https://github.com/a2aproject/a2a-cli/releases/download/v${VER}/$F"
  GOT=$( (sha256sum "$F" 2>/dev/null || shasum -a 256 "$F") | awk '{print $1}')
  [ "$GOT" = "$SUM" ] || { echo "checksum mismatch for $F" >&2; rm -f "$F"; exit 1; }
  tar xzf "$F" a2a && rm -f "$F"
fi
echo "a2a-cli $VER ready: $REPO/.tools/a2a (checksum verified)"
