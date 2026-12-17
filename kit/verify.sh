#!/usr/bin/env bash
# Rootcellar — check that nothing in this kit has changed since it was built.
# Every file's SHA-256 fingerprint was written to MANIFEST.sha256 at build time,
# after each download was matched against the checksum its publisher posts.
# Works offline. Takes a minute or two for big kits.
cd "$(dirname "$0")"
[[ -f MANIFEST.sha256 ]] || { echo "No MANIFEST.sha256 here. Was this kit built with build.sh?"; exit 1; }
if command -v shasum >/dev/null; then CHECK=(shasum -a 256 -c); else CHECK=(sha256sum -c); fi
n=$(wc -l < MANIFEST.sha256 | tr -d ' ')
echo "Checking $n files against MANIFEST.sha256…"
bad="$("${CHECK[@]}" MANIFEST.sha256 2>/dev/null | grep -v ': OK$')"
if [[ -z "$bad" ]]; then
  printf '\033[32m✓ All %s files match. Nothing has been altered since this kit was built.\033[0m\n' "$n"
  echo "  Where each file came from, and how it was checked: PROVENANCE.tsv"
else
  printf '\033[31m✗ These files do not match:\033[0m\n%s\n' "$bad"
  # Remove the altered copies (and their "finished" markers) so the builder fetches clean ones.
  while IFS= read -r line; do f="${line%: FAILED*}"; rm -f "$f" "$f.done"; done <<<"$bad"
  echo "  Run build.sh again with the same options: it downloads fresh copies of just these files and checks them."
  exit 1
fi
