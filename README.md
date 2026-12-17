# Rootcellar

The internet, put up for winter. Rootcellar stores the useful parts of the web on your own computer, so they still open when the network or the power goes down.

## What's in the kit

| Part | What it is | Source |
|---|---|---|
| Ask | Private AI that searches the Library first and cites the pages it used | Llama 3.2 (1B or 3B) via Mozilla llamafile |
| Library | Wikipedia, medical articles, survival, water, food, knots, repair guides, Wikivoyage, Stack Exchange Q&A (ham radio, cooking, outdoors, DIY, gardening, mechanics) | Kiwix ZIM files |
| Map | All of Canada (highways and towns) plus street-level cities | OpenStreetMap via a Protomaps daily build, cut with `pmtiles extract` |
| Books | 28 public-domain classics (EPUB + text) | Project Gutenberg |
| Outage plan | Fill-in, printable household plan and checklists | Saved in the browser only |

## Sizes (measured 2026-12-16, with the Canada map and one city)

| Tier | English | French | Both | Model (memory) |
|---|---|---|---|---|
| sample | 1.2 GB | | | 1B Q4, 3 small guides; for testing |
| pocket | 4.0 GB | 3.0 GB | 4.5 GB | Llama 3.2 1B Q4 (~2 GB) |
| shelf | 21.1 GB | 18.4 GB | 25.9 GB | Llama 3.2 3B Q4 (~4 GB) |
| cellar | 68.4 GB | 27.6 GB | 80.9 GB | Llama 3.2 3B Q6 (~4 GB) |

Map sizes, measured against Protomaps build 20261216: Canada 104 MB (pocket, zoom 8), 277 MB (shelf, zoom 9), 645 MB (cellar, zoom 10). Cities at street detail (zoom 14) are 1 to 24 MB each; at building detail (zoom 15) 1 to 61 MB. All 18 cities: 156 MB or 386 MB.

## Use

```bash
cd kit
./build.sh --tier shelf --lang en --region canada,ottawa   # or canada,cities / canada / none; --bbox for anywhere else
~/Rootcellar/start.sh                            # macOS: double-click "Open Rootcellar.command"
```

The builder resolves the newest file of everything at run time, prints the total, asks before downloading, and resumes after a dropped connection. `start.sh` runs three local programs on 127.0.0.1: the model (8080), kiwix-serve (8081) and `serve.py` (8090), which serves the pages, maps and books, proxies the library under `/library/`, and answers `/api/ask` by searching the library, passing the best paragraphs to the model and streaming the answer with sources.

Needs: `curl`, `unzip`, and `python3` for the shelf server (the map needs it; everything else degrades gracefully). macOS and Linux; Windows through WSL.

## Regions and languages

`--region` takes a comma list: `canada` (whole country, detail set by tier), any of ottawa toronto montreal quebec vancouver victoria calgary edmonton regina saskatoon winnipeg halifax fredericton charlottetown stjohns whitehorse yellowknife iqaluit, or `cities` for all 18. Default `canada,ottawa`.

`--lang fr` swaps English Wikipedia, Wikivoyage and Wikibooks for French; `--lang both` carries both. Medical, survival, Q&A and repair collections are English-only upstream.

The website (`site/index.html`) is bilingual EN/FR with a toggle that remembers the choice.

## Integrity

- Every Kiwix file is matched against the `.sha256` Kiwix posts beside it; the model against the SHA-256 Hugging Face lists for it; kiwix-tools against its `.md5`; go-pmtiles against the digest in its GitHub release. A mismatch deletes the file and stops the build.
- Books, map fonts and viewer libraries have no published checksum. Their hashes are recorded at download.
- The builder writes `PROVENANCE.tsv` (hash, file, how it was checked, source URL) and `MANIFEST.sha256` (every file). `verify.sh` re-checks the manifest offline and removes altered files so the next build replaces them.
- `site/SHA256SUMS` holds the hash of `rootcellar-kit.zip`, also shown on the site.

## Layout

```
kit/build.sh        downloads and assembles the kit
kit/start.sh        launcher (copied into the kit as start.sh and Open Rootcellar.command)
kit/serve.py        local server: pages, map byte ranges, library proxy, cited answers
kit/verify.sh       offline integrity check against MANIFEST.sha256
kit/shelf/          offline pages: index (home + quick ask), map, books, plan
site/index.html     public landing page
site/rootcellar-kit.zip   the kit folder, zipped, linked from the site
```

Rebuild the zip after editing `kit/`:

```bash
D=$(mktemp -d) && cp -R kit "$D/rootcellar-kit" && (cd "$D" && COPYFILE_DISABLE=1 zip -qrX "$OLDPWD/site/rootcellar-kit.zip" rootcellar-kit -x "*/__pycache__/*" "*.DS_Store")
shasum -a 256 site/rootcellar-kit.zip   # then update site/SHA256SUMS and #zipsum in site/index.html
```

## Tested so far

- Every file, size and publisher checksum resolves against the live sources for all tiers and languages (`build.sh` answered "n").
- Map sizes measured by reading the Protomaps archive index over HTTP ranges, without downloading tiles.
- `serve.py` against stand-in library and model servers: status, library proxy, map byte ranges, and `/api/ask` (search, paragraph pick, prompt, streamed answer with sources).
- `verify.sh`: passes a clean kit, catches a changed file and removes it.

Not yet run: a full build end to end with the real kiwix-serve and llamafile binaries, and Linux. Quickest real test: `./build.sh --tier sample` (about 1.2 GB), then `start.sh`.
