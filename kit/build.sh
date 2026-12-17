#!/usr/bin/env bash
# Lodge kit builder — downloads an offline copy of the useful internet, and checks every file.
#
# Usage: ./build.sh [--tier sample|pocket|shelf|cellar] [--lang en|fr|both]
#                   [--region canada,ottawa,...|cities|none] [--bbox minLon,minLat,maxLon,maxLat]
#                   [--dest DIR] [--yes]
# Regions: canada (whole country, overview detail) plus street-level cities:
#   ottawa toronto montreal quebec vancouver victoria calgary edmonton regina saskatoon
#   winnipeg halifax fredericton charlottetown stjohns whitehorse yellowknife iqaluit
#   "cities" = all 18. Default: canada,ottawa
# macOS (Apple Silicon / Intel) and Linux (x86_64 / arm64). Resumable: re-run to continue.
set -euo pipefail

TIER="pocket"
REGION="canada,ottawa"
BBOX=""
LANG_KIT="en"
DEST="$HOME/Lodge"
ASSUME_YES=0
HERE="$(cd "$(dirname "$0")" && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tier) TIER="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    --lang) LANG_KIT="$2"; shift 2 ;;
    --bbox) BBOX="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

c_b=$'\033[1m'; c_d=$'\033[2m'; c_r=$'\033[31m'; c_g=$'\033[32m'; c_0=$'\033[0m'
say()  { printf '%s\n' "${c_b}==>${c_0} $*"; }
note() { printf '%s\n' "    ${c_d}$*${c_0}"; }
ok()   { printf '%s\n' "    ${c_g}✓${c_0} $*"; }
die()  { printf '%s\n' "${c_r}error:${c_0} $*" >&2; exit 1; }

for t in curl unzip; do command -v "$t" >/dev/null || die "$t is required. On Ubuntu or Windows (WSL), run: sudo apt update && sudo apt install -y $t"; done
# On a Mac without the developer tools, python3 exists but only opens an installer, so run it to be sure.
python3 -c 'pass' >/dev/null 2>&1 || die "python3 isn't ready. On a Mac, click Install in the window that asks for the command line developer tools, wait for it to finish, then run build.sh again. On Ubuntu or WSL: sudo apt install -y python3"
if command -v shasum >/dev/null; then sha256() { shasum -a 256 "$1" | awk '{print $1}'; }
else sha256() { sha256sum "$1" | awk '{print $1}'; }; fi
if command -v md5 >/dev/null; then md5of() { md5 -q "$1"; } else md5of() { md5sum "$1" | awk '{print $1}'; }; fi

# ---------- platform ----------
OS="$(uname -s)"; ARCH="$(uname -m)"
case "$OS-$ARCH" in
  Darwin-arm64)   KIWIX_PLAT="macos-arm64";    PMT_PLAT="Darwin_arm64";  PMT_EXT="zip" ;;
  Darwin-x86_64)  KIWIX_PLAT="macos-x86_64";   PMT_PLAT="Darwin_x86_64"; PMT_EXT="zip" ;;
  Linux-x86_64)   KIWIX_PLAT="linux-x86_64";   PMT_PLAT="Linux_x86_64";  PMT_EXT="tar.gz" ;;
  Linux-aarch64)  KIWIX_PLAT="linux-aarch64";  PMT_PLAT="Linux_arm64";   PMT_EXT="tar.gz" ;;
  *) die "Unsupported platform $OS-$ARCH. Windows: use WSL for now." ;;
esac

# ---------- what goes in each tier ----------
# Kiwix ZIM prefixes "<dir>/<prefix>"; the newest dated file is resolved at build time.
GUIDES=(  # practical, small, in every full tier
  "other/zimgit-post-disaster_en" "other/zimgit-water_en" "other/zimgit-medicine_en"
  "other/zimgit-food-preparation_en" "other/zimgit-knots_en"
  "stack_exchange/ham.stackexchange.com_en_all"          # radio when phones are down
  "stack_exchange/cooking.stackexchange.com_en_all"
  "stack_exchange/outdoors.stackexchange.com_en_all"
  "stack_exchange/lifehacks.stackexchange.com_en_all"
  "stack_exchange/sustainability.stackexchange.com_en_all"
)
ZIM_SAMPLE=( "other/zimgit-knots_en" "other/zimgit-water_en" "stack_exchange/ham.stackexchange.com_en_all" )
ZIM_POCKET=( "wikipedia/wikipedia_en_top_mini" "wikipedia/wikipedia_en_medicine_nopic" "wikivoyage/wikivoyage_en_all_nopic" "${GUIDES[@]}" )
ZIM_SHELF=( "wikipedia/wikipedia_en_top_maxi" "other/mdwiki_en_all_maxi" "wikivoyage/wikivoyage_en_all_maxi"
  "other/appropedia_en_all_maxi" "ifixit/ifixit_en_all" "${GUIDES[@]}"
  "stack_exchange/diy.stackexchange.com_en_all" "stack_exchange/gardening.stackexchange.com_en_all"
  "stack_exchange/mechanics.stackexchange.com_en_all" )
ZIM_CELLAR=( "wikipedia/wikipedia_en_all_nopic" "${ZIM_SHELF[@]:1}"
  "stack_exchange/bicycles.stackexchange.com_en_all" "wikibooks/wikibooks_en_all_nopic" )

HF_REPO_1B="Mozilla/Llama-3.2-1B-Instruct-llamafile"
HF_REPO_3B="Mozilla/Llama-3.2-3B-Instruct-llamafile"
case "$TIER" in
  sample) ZIMS=("${ZIM_SAMPLE[@]}"); HF_REPO="$HF_REPO_1B"; MODEL_FILE="Llama-3.2-1B-Instruct-Q4_K_M.llamafile"; MAXZOOM=13; CANADA_Z=6 ;;
  pocket) ZIMS=("${ZIM_POCKET[@]}"); HF_REPO="$HF_REPO_1B"; MODEL_FILE="Llama-3.2-1B-Instruct-Q4_K_M.llamafile"; MAXZOOM=14; CANADA_Z=8 ;;
  shelf)  ZIMS=("${ZIM_SHELF[@]}");  HF_REPO="$HF_REPO_3B"; MODEL_FILE="Llama-3.2-3B-Instruct-Q4_K_M.llamafile"; MAXZOOM=15; CANADA_Z=9 ;;
  cellar) ZIMS=("${ZIM_CELLAR[@]}"); HF_REPO="$HF_REPO_3B"; MODEL_FILE="Llama-3.2-3B-Instruct-Q6_K.llamafile"; MAXZOOM=15; CANADA_Z=10 ;;
  *) die "Tier must be sample, pocket, shelf or cellar." ;;
esac
MODEL_URL="https://huggingface.co/$HF_REPO/resolve/main/$MODEL_FILE"

# Language: en (default), fr (French Wikipedia/Wikivoyage in place of English), both.
case "$LANG_KIT" in
  en) ;;
  fr|both)
    FR=(); KEEP=()
    for z in "${ZIMS[@]}"; do
      case "$z" in
        wikipedia/wikipedia_en_*|wikivoyage/wikivoyage_en_*|wikibooks/wikibooks_en_*) FR+=("${z/_en_/_fr_}") ;;
        *) KEEP+=("$z") ;;
      esac
    done
    if [[ "$LANG_KIT" == fr ]]; then ZIMS=("${FR[@]+"${FR[@]}"}" "${KEEP[@]}"); else ZIMS=("${ZIMS[@]}" "${FR[@]+"${FR[@]}"}"); fi ;;
  *) die "Language must be en, fr or both." ;;
esac

# Map regions: "name|Label|minLon,minLat,maxLon,maxLat|maxzoom" (maxzoom "" = tier default)
region_def() {
  case "$1" in
    canada)        echo "canada|Canada|-141.01,41.67,-52.62,83.11|$CANADA_Z" ;;
    ottawa)        echo "ottawa|Ottawa|-76.36,45.10,-75.25,45.56|" ;;
    toronto)       echo "toronto|Toronto|-79.70,43.55,-79.10,43.88|" ;;
    montreal)      echo "montreal|Montréal|-74.05,45.38,-73.40,45.72|" ;;
    quebec)        echo "quebec|Québec|-71.45,46.70,-71.10,46.92|" ;;
    vancouver)     echo "vancouver|Vancouver|-123.30,49.00,-122.50,49.40|" ;;
    victoria)      echo "victoria|Victoria|-123.55,48.38,-123.30,48.52|" ;;
    calgary)       echo "calgary|Calgary|-114.35,50.85,-113.85,51.22|" ;;
    edmonton)      echo "edmonton|Edmonton|-113.75,53.38,-113.25,53.68|" ;;
    regina)        echo "regina|Regina|-104.75,50.38,-104.50,50.52|" ;;
    saskatoon)     echo "saskatoon|Saskatoon|-106.80,52.05,-106.50,52.22|" ;;
    winnipeg)      echo "winnipeg|Winnipeg|-97.35,49.75,-96.95,50.00|" ;;
    halifax)       echo "halifax|Halifax|-63.80,44.55,-63.45,44.80|" ;;
    fredericton)   echo "fredericton|Fredericton|-66.75,45.90,-66.55,46.02|" ;;
    charlottetown) echo "charlottetown|Charlottetown|-63.20,46.20,-63.05,46.30|" ;;
    stjohns)       echo "stjohns|St. John's|-52.85,47.48,-52.60,47.65|" ;;
    whitehorse)    echo "whitehorse|Whitehorse|-135.20,60.65,-134.95,60.80|" ;;
    yellowknife)   echo "yellowknife|Yellowknife|-114.50,62.42,-114.30,62.50|" ;;
    iqaluit)       echo "iqaluit|Iqaluit|-68.60,63.72,-68.45,63.78|" ;;
    *) return 1 ;;
  esac
}
# Map sizes in MB, measured from Protomaps build 20261216: "name z14 z15"; Canada by zoom 6/8/9/10.
MAP_MB="ottawa 20 51|toronto 22 58|montreal 22 61|quebec 6 14|vancouver 24 58|victoria 4 9|calgary 15 39|edmonton 14 32|regina 3 7|saskatoon 3 8|winnipeg 8 18|halifax 5 12|fredericton 2 4|charlottetown 2 3|stjohns 3 5|whitehorse 2 3|yellowknife 1 2|iqaluit 1 1"
map_mb() { # name zoom
  case "$1:$2" in canada:6) echo 15 ;; canada:8) echo 104 ;; canada:9) echo 277 ;; canada:10) echo 645 ;;
    *) tr '|' '\n' <<<"$MAP_MB" | awk -v n="$1" -v z="$2" '$1==n{print (z>=15?$3:$2)}' ;; esac; }
ALL_CITIES="ottawa,toronto,montreal,quebec,vancouver,victoria,calgary,edmonton,regina,saskatoon,winnipeg,halifax,fredericton,charlottetown,stjohns,whitehorse,yellowknife,iqaluit"
REGION="${REGION//cities/$ALL_CITIES}"
REGION_DEFS=()
if [[ "$REGION" != "none" ]]; then
  IFS=',' read -ra RLIST <<<"$REGION"
  for r in "${RLIST[@]}"; do d="$(region_def "$r")" || die "Unknown region '$r'. Use --bbox for anywhere else."; REGION_DEFS+=("$d"); done
fi
[[ -n "$BBOX" ]] && REGION_DEFS+=("custom|My area|$BBOX|")

# Public-domain books from Project Gutenberg: "id|Title|Author"
BOOKS=(
  "45|Anne of Green Gables|L. M. Montgomery" "4389|Roughing It in the Bush|Susanna Moodie"
  "13559|The Backwoods of Canada|Catharine Parr Traill" "207|The Spell of the Yukon|Robert W. Service"
  "34607|Woodcraft and Camping|George Washington Sears"
  "1342|Pride and Prejudice|Jane Austen" "84|Frankenstein|Mary Shelley" "2701|Moby-Dick|Herman Melville"
  "11|Alice's Adventures in Wonderland|Lewis Carroll" "1661|The Adventures of Sherlock Holmes|Arthur Conan Doyle"
  "98|A Tale of Two Cities|Charles Dickens" "46|A Christmas Carol|Charles Dickens" "1400|Great Expectations|Charles Dickens"
  "74|The Adventures of Tom Sawyer|Mark Twain" "76|Adventures of Huckleberry Finn|Mark Twain"
  "1260|Jane Eyre|Charlotte Brontë" "768|Wuthering Heights|Emily Brontë" "345|Dracula|Bram Stoker"
  "174|The Picture of Dorian Gray|Oscar Wilde" "120|Treasure Island|Robert Louis Stevenson" "16|Peter Pan|J. M. Barrie"
  "35|The Time Machine|H. G. Wells" "36|The War of the Worlds|H. G. Wells" "215|The Call of the Wild|Jack London"
  "103|Around the World in Eighty Days|Jules Verne" "164|Twenty Thousand Leagues under the Sea|Jules Verne"
  "5200|Metamorphosis|Franz Kafka" "2680|Meditations|Marcus Aurelius" "132|The Art of War|Sun Tzu"
  "1232|The Prince|Niccolò Machiavelli" "1497|The Republic|Plato" "205|Walden|Henry David Thoreau"
  "3300|The Wealth of Nations|Adam Smith"
)
[[ "$TIER" == sample ]] && BOOKS=("${BOOKS[@]:0:3}")

# Pinned map viewer libraries
MAPLIBRE="maplibre-gl@5.24.2"; PMTILES_JS="pmtiles@4.5.0"; BASEMAPS="@protomaps/basemaps@5.7.2"

# ---------- helpers ----------
UA="Lodge/1.1 (+https://lodgekit.ca)"
fetch_text() { curl -fsSL -A "$UA" "$1"; }
remote_size() { curl -fsSIL -A "$UA" "$1" | tr -d '\r' | awk 'tolower($1)=="content-length:"{s=$2} END{print s+0}'; }
human() { awk -v b="$1" 'BEGIN{ split("B KB MB GB TB",u); i=1; while (b>=1024 && i<5){b/=1024;i++} printf (i>3?"%.1f %s":"%.0f %s"), b, u[i] }'; }
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1"; }  # expression over d

PROV_TMP="$(mktemp)"
record() { # file  how  source
  printf '%s\t%s\t%s\t%s\n' "$(sha256 "$1")" "${1#"$DEST"/}" "$2" "$3" >> "$PROV_TMP"
}
# get URL OUT [sha256:HEX | md5:HEX | ""] — resumable download, then verified against the publisher's checksum
get() {
  local url="$1" out="$2" want="${3:-}"
  mkdir -p "$(dirname "$out")"
  if [[ ! -f "$out.done" ]]; then
    curl -fL -A "$UA" --retry 5 --retry-delay 3 -C - --progress-bar -o "$out" "$url" || return 1
    if [[ -n "$want" ]]; then
      local algo="${want%%:*}" hex="${want#*:}" have
      if [[ "$algo" == md5 ]]; then have="$(md5of "$out")"; else have="$(sha256 "$out")"; fi
      if [[ "$have" != "$hex" ]]; then
        rm -f "$out"
        die "$(basename "$out") does not match the publisher's $algo checksum. The file was deleted. Re-run to download it again."
      fi
      ok "$(basename "$out") matches the publisher's $algo checksum"
    fi
    touch "$out.done"
  else
    note "have $(basename "$out")"
  fi
  if [[ -n "$want" ]]; then record "$out" "verified-${want%%:*}" "$url"; else record "$out" "recorded" "$url"; fi
}
latest_zim() { # "dir/prefix" -> full URL of newest file
  local dir="${1%%/*}" prefix="${1#*/}" name
  name="$(fetch_text "https://download.kiwix.org/zim/$dir/" \
    | grep -oE "href=\"${prefix//./\\.}_[0-9]{4}-[0-9]{2}\.zim\"" \
    | sed -E 's/^href="|"$//g' | sort -u | tail -1)"
  [[ -n "$name" ]] || return 1
  echo "https://download.kiwix.org/zim/$dir/$name"
}

# ---------- resolve everything first, so we can show the bill ----------
say "Lodge — tier ${c_b}$TIER${c_0}, language ${c_b}$LANG_KIT${c_0}, maps ${c_b}$REGION${c_0}, into ${c_b}$DEST${c_0}"
say "Checking what's newest and fetching publisher checksums…"

declare -a P_URL P_OUT P_SUM
TOTAL=0
add() { P_URL+=("$1"); P_OUT+=("$2"); P_SUM+=("${3:-}"); local s; s="$(remote_size "$1" || echo 0)"; TOTAL=$((TOTAL + s))
        note "$(printf '%-52s %9s  %s' "$(basename "$2")" "$(human "$s")" "${3:+checksum ✓}")"; }

MODEL_SHA="$(fetch_text "https://huggingface.co/api/models/$HF_REPO?blobs=true" \
  | json "[s['lfs']['sha256'] for s in d['siblings'] if s['rfilename']=='$MODEL_FILE'][0]")" || die "Couldn't read the model checksum from Hugging Face."
add "$MODEL_URL" "$DEST/model/$MODEL_FILE" "sha256:$MODEL_SHA"

for z in "${ZIMS[@]}"; do
  url="$(latest_zim "$z")" || { note "skip $z (not on Kiwix today)"; continue; }
  sum="$(fetch_text "$url.sha256" | awk '{print $1}')" || sum=""
  [[ "$sum" =~ ^[0-9a-f]{64}$ ]] || die "No published checksum for $(basename "$url")."
  add "$url" "$DEST/library/$(basename "$url")" "sha256:$sum"
done

KIWIX_FILE="$(fetch_text "https://download.kiwix.org/release/kiwix-tools/" \
  | grep -oE "kiwix-tools_${KIWIX_PLAT}-[0-9][0-9.]*(-[0-9]+)?\.tar\.gz\"" | tr -d '"' | sort -V | tail -1)"
[[ -n "$KIWIX_FILE" ]] || die "Couldn't find kiwix-tools for $KIWIX_PLAT."
KIWIX_URL="https://download.kiwix.org/release/kiwix-tools/$KIWIX_FILE"
KIWIX_MD5="$(fetch_text "$KIWIX_URL.md5" | awk '{print $1}')"
add "$KIWIX_URL" "$DEST/.cache/$KIWIX_FILE" "md5:$KIWIX_MD5"

if [[ ${#REGION_DEFS[@]} -gt 0 ]]; then
  REL="$(fetch_text https://api.github.com/repos/protomaps/go-pmtiles/releases/latest)"
  PMT_TAG="$(printf '%s' "$REL" | json "d['tag_name'].lstrip('v')")"
  if [[ "$PMT_EXT" == "zip" ]]; then PMT_FILE="go-pmtiles-${PMT_TAG}_${PMT_PLAT}.zip"; else PMT_FILE="go-pmtiles_${PMT_TAG}_${PMT_PLAT}.tar.gz"; fi
  PMT_SHA="$(printf '%s' "$REL" | json "next((a.get('digest') or '').replace('sha256:','') for a in d['assets'] if a['name']=='$PMT_FILE')")"
  add "https://github.com/protomaps/go-pmtiles/releases/download/v${PMT_TAG}/${PMT_FILE}" "$DEST/.cache/$PMT_FILE" "${PMT_SHA:+sha256:$PMT_SHA}"
  add "https://codeload.github.com/protomaps/basemaps-assets/zip/refs/heads/main" "$DEST/.cache/basemaps-assets.zip"
  for d in "${REGION_DEFS[@]}"; do
    IFS='|' read -r rn rl rb rz <<<"$d"
    mmb="$(map_mb "$rn" "${rz:-$MAXZOOM}")"; [[ -n "$mmb" ]] && TOTAL=$((TOTAL + mmb*1048576))
    note "$(printf '%-52s %9s' "map: $rl (zoom 0–${rz:-$MAXZOOM})" "${mmb:+~$mmb MB}")"
  done
fi
note "$(printf '%-52s %9s' "${#BOOKS[@]} books (EPUB + text)" "~$(( ${#BOOKS[@]} * 1 )) MB")"

echo
say "Total download: ${c_b}$(human "$TOTAL")${c_0} (maps estimated), plus books."
if [[ $ASSUME_YES -eq 0 ]]; then
  read -r -p "    Go ahead? [Y/n] " yn; [[ "${yn:-y}" =~ ^[Yy]$ ]] || exit 0
fi

# ---------- download + verify ----------
mkdir -p "$DEST"/{model,library,books,maps,bin,.cache}
for i in "${!P_URL[@]}"; do
  say "Downloading $(basename "${P_OUT[$i]}")"
  get "${P_URL[$i]}" "${P_OUT[$i]}" "${P_SUM[$i]}"
done

# A rebuild fetches newer dated copies. Drop the copies they replace, and any other AI model,
# so the library doesn't hold two Wikipedias and start.sh runs the model this tier chose.
kept() { local o; for o in "${P_OUT[@]}"; do [[ "$o" == "$1" ]] && return 0; done; return 1; }
for f in "$DEST"/library/*.zim; do
  if [[ ! -e "$f" ]] || kept "$f"; then continue; fi
  stem="${f%_[0-9][0-9][0-9][0-9]-[0-9][0-9].zim}"
  for o in "${P_OUT[@]}"; do
    if [[ "$o" != "$f" && "${o%_[0-9][0-9][0-9][0-9]-[0-9][0-9].zim}" == "$stem" ]]; then
      rm -f "$f" "$f.done"; note "replaced $(basename "$f")"; break
    fi
  done
done
for f in "$DEST"/model/*.llamafile; do
  if [[ -e "$f" ]] && ! kept "$f"; then rm -f "$f" "$f.done"; note "removed old model $(basename "$f")"; fi
done
chmod +x "$DEST"/model/*.llamafile

say "Unpacking kiwix-serve"
tar -xzf "$DEST/.cache/$KIWIX_FILE" -C "$DEST/.cache"
cp "$(find "$DEST/.cache" -type f -name kiwix-serve | head -1)" "$DEST/bin/kiwix-serve"
chmod +x "$DEST/bin/kiwix-serve"; record "$DEST/bin/kiwix-serve" "from-verified-archive" "$KIWIX_URL"

if [[ ${#REGION_DEFS[@]} -gt 0 ]]; then
  say "Unpacking pmtiles"
  if [[ "$PMT_EXT" == "zip" ]]; then unzip -oq "$DEST/.cache/$PMT_FILE" pmtiles -d "$DEST/bin"; else tar -xzf "$DEST/.cache/$PMT_FILE" -C "$DEST/bin" pmtiles; fi
  chmod +x "$DEST/bin/pmtiles"

  say "Unpacking map fonts + icons"
  unzip -oq "$DEST/.cache/basemaps-assets.zip" \
    "basemaps-assets-main/fonts/Noto Sans Regular/*" "basemaps-assets-main/fonts/Noto Sans Medium/*" \
    "basemaps-assets-main/fonts/Noto Sans Italic/*" "basemaps-assets-main/sprites/v4/*" -d "$DEST/.cache"
  rm -rf "$DEST/maps/assets"; mkdir -p "$DEST/maps/assets"
  mv "$DEST/.cache/basemaps-assets-main/fonts" "$DEST/.cache/basemaps-assets-main/sprites" "$DEST/maps/assets/"

  say "Map viewer libraries (pinned versions)"
  get "https://unpkg.com/$MAPLIBRE/dist/maplibre-gl.js"  "$DEST/maps/lib/maplibre-gl.js"
  get "https://unpkg.com/$MAPLIBRE/dist/maplibre-gl.css" "$DEST/maps/lib/maplibre-gl.css"
  get "https://unpkg.com/$PMTILES_JS/dist/pmtiles.js"    "$DEST/maps/lib/pmtiles.js"
  get "https://unpkg.com/$BASEMAPS/dist/basemaps.js"     "$DEST/maps/lib/basemaps.js"

  BUILD="$(fetch_text https://build-metadata.protomaps.dev/builds.json | grep -oE '[0-9]{8}\.pmtiles' | sort -u | tail -1)"
  [[ -n "$BUILD" ]] || die "Couldn't find a Protomaps build."
  RJSON="["
  for d in "${REGION_DEFS[@]}"; do
    IFS='|' read -r rn rl rb rz <<<"$d"
    out="$DEST/maps/$rn.pmtiles"
    if [[ ! -f "$out.done" ]]; then
      say "Cutting $rl out of today's OpenStreetMap ($BUILD, zoom 0–${rz:-$MAXZOOM})"
      "$DEST/bin/pmtiles" extract "https://build.protomaps.com/$BUILD" "$out" --bbox="$rb" --maxzoom="${rz:-$MAXZOOM}"
      touch "$out.done"
    else note "have $rn.pmtiles"; fi
    record "$out" "extracted" "https://build.protomaps.com/$BUILD"
    RJSON+="{\"name\":\"$rn\",\"label\":\"$rl\",\"bbox\":[$rb],\"maxzoom\":${rz:-$MAXZOOM}},"
  done
  printf '%s\n' "${RJSON%,}]" > "$DEST/maps/regions.json"
fi

say "Shelving books"
BOOK_INDEX="$DEST/books/books.js"
echo "window.LODGE_BOOKS = [" > "$BOOK_INDEX"
for b in "${BOOKS[@]}"; do
  IFS='|' read -r id title author <<<"$b"
  slug="$(printf '%s' "$title" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/-$//')"
  get "https://www.gutenberg.org/ebooks/${id}.epub3.images" "$DEST/books/${slug}.epub" || { note "skip $title"; continue; }
  get "https://www.gutenberg.org/ebooks/${id}.txt.utf-8"    "$DEST/books/${slug}.txt"  || true
  printf '  {"id":%s,"title":"%s","author":"%s","file":"%s"},\n' "$id" "$title" "$author" "$slug" >> "$BOOK_INDEX"
  sleep 1   # be polite to Gutenberg
done
echo "];" >> "$BOOK_INDEX"

# Public Safety Canada's emergency kit checklist (two pages, about 140 KB each).
say "Filing the emergency kit checklist"
CHECKLIST="https://www.canada.ca/content/dam/ps-sp/documents/services/policing/emergencies/preparedness/get-prepared/emergency-kits/get-kit/checklist"
case "$LANG_KIT" in en) CL=(en) ;; fr) CL=(fr) ;; *) CL=(en fr) ;; esac
for l in "${CL[@]}"; do
  get "$CHECKLIST-$l.pdf" "$DEST/guides/emergency-kit-checklist-$l.pdf" || note "skip checklist ($l)"
done

say "Laying out the shelf"
cp -R "$HERE/shelf/." "$DEST/"
# cat, not cp: a fresh file does not inherit the browser download flag, so macOS lets you double-click it.
cat "$HERE/start.sh" > "$DEST/start.sh"; chmod +x "$DEST/start.sh"
cp "$HERE/serve.py" "$DEST/serve.py"
cat "$HERE/verify.sh" > "$DEST/verify.sh"; chmod +x "$DEST/verify.sh"
cp "$HERE/START-HERE.txt" "$DEST/START-HERE.txt"
[[ "$OS" == "Darwin" ]] && { cat "$HERE/start.sh" > "$DEST/Open Lodge.command"; chmod +x "$DEST/Open Lodge.command"; }
printf '{"tier":"%s","lang":"%s","built":"%s","model":"%s","regions":"%s"}\n' \
  "$TIER" "$LANG_KIT" "$(date +%Y-%m-%d)" "$MODEL_FILE" "$REGION" > "$DEST/kit.json"
rm -rf "$DEST/.cache"/*/ 2>/dev/null || true

say "Writing the manifest"
{ echo "# Lodge provenance — built $(date +%Y-%m-%d). sha256 <TAB> file <TAB> how checked <TAB> source"
  echo "# verified-sha256 / verified-md5 = matched the checksum the publisher posts next to the file."
  echo "# recorded = no published checksum upstream; hash taken at download so later tampering is caught."
  sort -k2 "$PROV_TMP"; } > "$DEST/PROVENANCE.tsv"
rm -f "$PROV_TMP"
( cd "$DEST" && find . -type f ! -name MANIFEST.sha256 ! -name '*.done' ! -path './.cache/*' ! -path './.logs/*' -print0 \
    | sort -z | xargs -0 shasum -a 256 2>/dev/null || find . -type f ! -name MANIFEST.sha256 ! -name '*.done' ! -path './.cache/*' ! -path './.logs/*' -print0 | sort -z | xargs -0 sha256sum ) > "$DEST/MANIFEST.sha256"
VERIFIED="$(grep -c $'\tverified-' "$DEST/PROVENANCE.tsv" || true)"

echo
say "${c_g}Done.${c_0} Your lodge is stocked: $(du -sh "$DEST" | cut -f1) in $DEST"
note "$VERIFIED downloads matched their publisher's checksum. Every file is fingerprinted in MANIFEST.sha256."
note "Check it again any time:   $DEST/verify.sh"
echo
if [[ "$OS" == "Darwin" ]]; then
  say "To open Lodge any time, even offline: double-click ${c_g}Open Lodge${c_0} in the $DEST folder."
  open -R "$DEST/Open Lodge.command" 2>/dev/null || true
else
  say "To open Lodge any time, even offline, run:   ${c_g}bash $DEST/start.sh${c_0}"
fi
if [[ $ASSUME_YES -eq 0 && -t 0 ]]; then
  read -r -p "    Open it now? [Y/n] " yn
  [[ "${yn:-y}" =~ ^[Yy]$ ]] && exec bash "$DEST/start.sh"
fi
