#!/usr/bin/env bash
# Lodge Kit installer. Run it from lodgekit.ca with one line:
#
#   bash <(curl -fsSL https://lodgekit.ca/install.sh) --tier shelf --lang en --region canada,ottawa
#
# What it does, in order:
#   1. Downloads the 48 KB kit (lodge-kit.zip) and its published SHA-256 from lodgekit.ca.
#   2. Checks the zip against that fingerprint, and against the copy on GitHub releases when it can reach it.
#      Stops if either doesn't match.
#   3. Unpacks the kit into ~/.lodge-kit and runs its build.sh with the options you passed.
#      build.sh shows the total download size and asks before it fetches anything.
# Read build.sh in ~/.lodge-kit (or on github.com/ddefia/lodgekit) to see every source it downloads from.
set -euo pipefail

SITE="${LODGE_SITE:-https://lodgekit.ca}"
GH="${LODGE_GH-https://github.com/ddefia/lodgekit/releases/latest/download/SHA256SUMS}"
KIT="${LODGE_KIT_DIR:-$HOME/.lodge-kit}"

b=$'\033[1m'; g=$'\033[32m'; r=$'\033[31m'; d=$'\033[2m'; z=$'\033[0m'
say()  { printf '%s==>%s %s\n' "$b" "$z" "$*"; }
fail() { printf '%sStopped:%s %s\n' "$r" "$z" "$*" >&2; exit 1; }

command -v curl >/dev/null || fail "curl is missing. On Ubuntu or Windows (WSL), run: sudo apt update && sudo apt install -y curl"
if ! command -v unzip >/dev/null; then
  if command -v apt-get >/dev/null; then
    say "Installing unzip, which the builder needs (your password may be asked once)"
    sudo apt-get update -qq && sudo apt-get install -y -qq unzip || fail "Couldn't install unzip. Run: sudo apt update && sudo apt install -y unzip"
  else
    fail "unzip is missing. Install it with your system's package manager, then run this again."
  fi
fi
sha() { if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | awk '{print $1}'; }

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

say "Fetching the Lodge Kit (48 KB)"
curl -fsSL "$SITE/lodge-kit.zip" -o "$TMP/lodge-kit.zip" || fail "Couldn't download $SITE/lodge-kit.zip. Check your connection and try again."
curl -fsSL "$SITE/SHA256SUMS" -o "$TMP/SHA256SUMS" || fail "Couldn't download the fingerprint from $SITE/SHA256SUMS."

want=$(awk '$2=="lodge-kit.zip"{print $1}' "$TMP/SHA256SUMS")
got=$(sha "$TMP/lodge-kit.zip")
[[ -n "$want" && "$got" == "$want" ]] || fail "The kit doesn't match its published fingerprint. Nothing was installed."
if [[ -n "$GH" ]] && curl -fsSL -m 20 "$GH" -o "$TMP/GH256" 2>/dev/null; then
  ghw=$(awk '$2=="lodge-kit.zip"{print $1}' "$TMP/GH256")
  [[ "$ghw" == "$got" ]] || fail "The kit matches lodgekit.ca but not GitHub releases. Nothing was installed."
  printf '    %sFingerprint matches lodgekit.ca and GitHub: %s…%s\n' "$g" "${got:0:16}" "$z"
else
  printf '    %sFingerprint matches lodgekit.ca: %s… (GitHub not reachable, skipped)%s\n' "$g" "${got:0:16}" "$z"
fi

unzip -q "$TMP/lodge-kit.zip" -d "$TMP/x"
[[ -f "$TMP/x/lodge-kit/build.sh" ]] || fail "The kit is missing build.sh."
if [[ -e "$KIT" && ! -f "$KIT/build.sh" ]]; then fail "$KIT exists and isn't a Lodge Kit folder. Move it, or set LODGE_KIT_DIR to another folder."; fi
rm -rf "$KIT"; mkdir -p "$(dirname "$KIT")"; mv "$TMP/x/lodge-kit" "$KIT"
printf '    %sKit unpacked in %s%s\n\n' "$d" "$KIT" "$z"

cd "$KIT"
bash build.sh "$@"
