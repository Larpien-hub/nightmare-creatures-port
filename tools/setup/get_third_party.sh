#!/usr/bin/env bash
# get_third_party.sh - download the third-party tools used in Phase 1 and later.
#
# Everything comes from the projects' official GitHub releases. Each file is
# checked against the SHA-256 checksum GitHub publishes for it before it is
# unpacked, and nothing is installed system-wide: every tool lands in
# tools/third_party/<name>/ (git-ignored). Deleting that folder undoes it all.
#
# Run from the project root in Git Bash:   bash tools/setup/get_third_party.sh [name ...]
# With names (e.g. "jdk ghidra") only those tools are fetched.
set -euo pipefail

SEVENZIP="/c/Program Files/7-Zip/7z.exe"
DL=tools/third_party/_downloads
mkdir -p "$DL"

# name | url | sha256 | unpack-to (relative to tools/third_party)
TOOLS=(
"jdk|https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jdk_x64_windows_hotspot_25.0.5.1_2.zip|849d380ab0a64d9098e7d3a2de28beb73841c3b255c8284f019ccd8748c5eb5b|jdk"
"ghidra|https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip|2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67|."
"psx_ldr|https://github.com/lab313ru/ghidra_psx_ldr/releases/download/2026.11.29/ghidra_12.2_PUBLIC_20261129_ghidra_psx_ldr.zip|64ddc1ade29a398e2001ae81e465bf271d55ab3e8fa456c4a9419f1f28951466|ghidra_12.2_PUBLIC/Ghidra/Extensions"
"n64ldr|https://github.com/zeroKilo/N64LoaderWV/releases/download/12.2/ghidra_12.2_PUBLIC_20261115_N64LoaderWV.zip|2e168e6dee707b2e72ee8ed2e407f2fa9cde2c95809e7a860ce35f1d86543ad4|ghidra_12.2_PUBLIC/Ghidra/Extensions"
"duckstation|https://github.com/stenzek/duckstation/releases/download/latest/duckstation-windows-x64-release.zip|b8cdcdd1dda67dd16e1d040b42a99a48e23b67aff46e791be7805b3bdcb0fb07|duckstation"
"ares|https://github.com/ares-emulator/ares/releases/download/v148/ares-windows-x64.zip|fa97958e1d359e3fe254353f87b6508f2762a959d7eb264c69965ad002037298|ares"
"imhex|https://github.com/WerWolv/ImHex/releases/download/v1.38.1/imhex-1.38.1-Windows-Portable-x86_64.zip|32520e57712894bc8304c4b01553223e7dda25852326184f99dfd72a09a80187|imhex"
"dgvoodoo2|https://github.com/dege-diosg/dgVoodoo2/releases/download/2.87.6/dgVoodoo2_87_6.zip|9afa493396feec7108f42a2d97661eef96bbaac5addf0dfb5cfbc3001cd76a0a|dgvoodoo2"
)

for entry in "${TOOLS[@]}"; do
  IFS='|' read -r name url sha dest <<< "$entry"
  if [ $# -gt 0 ] && [[ " $* " != *" $name "* ]]; then
    continue
  fi
  file="$DL/$(basename "$url")"
  if [ ! -f "$file" ] || [ "$(sha256sum "$file" | cut -d' ' -f1)" != "$sha" ]; then
    echo "[$name] downloading $(basename "$url")"
    curl --fail --location --retry 3 --silent --show-error -o "$file" "$url"
  fi
  got=$(sha256sum "$file" | cut -d' ' -f1)
  if [ "$got" != "$sha" ]; then
    echo "[$name] CHECKSUM MISMATCH: expected $sha, got $got - not unpacking" >&2
    exit 1
  fi
  echo "[$name] checksum OK"
  mkdir -p "tools/third_party/$dest"
  "$SEVENZIP" x -y -bso0 -bsp0 "-otools/third_party/$dest" "$file"
  echo "[$name] unpacked to tools/third_party/$dest"
done
echo "all tools ready"
