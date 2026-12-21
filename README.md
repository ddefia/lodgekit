# Lodge

The internet, put up for winter. Lodge stores the useful parts of the web on your own computer, so they still open when the network or the power goes down.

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
| pocket | ~6 GB | 3.0 GB | 4.5 GB | Llama 3.2 3B Q6 (~2.9 GB) |
| shelf | 21.1 GB | 18.4 GB | 25.9 GB | Llama 3.2 3B Q4 (~4 GB) |
| cellar | 68.4 GB | 27.6 GB | 80.9 GB | Llama 3.2 3B Q6 (~4 GB) |

Map sizes, measured against Protomaps build 20261216: Canada 104 MB (pocket, zoom 8), 277 MB (shelf, zoom 9), 645 MB (cellar, zoom 10). Cities at street detail (zoom 14) are 1 to 24 MB each; at building detail (zoom 15) 1 to 61 MB. All 18 cities: 156 MB or 386 MB.

## Use

```bash
cd kit
./build.sh --tier shelf --lang en --region canada,ottawa   # or canada,cities / canada / none; --bbox for anywhere else
~/Lodge/start.sh                            # macOS: double-click "Open Lodge.command"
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
- `site/SHA256SUMS` holds the hash of `lodge-kit.zip`, also shown on the site.

## Layout

```
kit/build.sh        downloads and assembles the kit
kit/start.sh        launcher (copied into the kit as start.sh and Open Lodge.command)
kit/serve.py        local server: pages, map byte ranges, library proxy, cited answers
kit/verify.sh       offline integrity check against MANIFEST.sha256
kit/shelf/          offline pages: index (home + quick ask), map, books, plan
site/index.html     public landing page
site/lodge-kit.zip   the kit folder, zipped, linked from the site
```

Rebuild the zip after editing `kit/`:

```bash
D=$(mktemp -d) && cp -R kit "$D/lodge-kit" && (cd "$D" && COPYFILE_DISABLE=1 zip -qrX "$OLDPWD/site/lodge-kit.zip" lodge-kit -x "*/__pycache__/*" "*.DS_Store")
shasum -a 256 site/lodge-kit.zip   # then update site/SHA256SUMS and #zipsum in site/index.html
```

## Tested so far

- Every file, size and publisher checksum resolves against the live sources for all tiers and languages (`build.sh` answered "n").
- Map sizes measured by reading the Protomaps archive index over HTTP ranges, without downloading tiles.
- `serve.py` against stand-in library and model servers: status, library proxy, map byte ranges, and `/api/ask` (search, paragraph pick, prompt, streamed answer with sources).
- `verify.sh`: passes a clean kit, catches a changed file and removes it.

### Real run, 2026-12-21 (macOS, Apple Silicon, sample tier)

- `./build.sh --tier sample --lang en --region canada,ottawa` ran end to end with the real downloads: 6 files matched their publisher checksums, 1.3 GB on disk, 823 files fingerprinted. `verify.sh` passed on the finished kit.
- `start.sh` brought up the real kiwix-serve, llamafile (Llama 3.2 1B) and `serve.py`. The shelf, Library, Books, Emergency, Plan and Games pages loaded, the Canada and Ottawa map archives served byte ranges, and Ask streamed an answer in about 3 seconds.
- Finding: two of the three sample guides (knots, water) are single-page apps with one article each and no searchable text, so Ask never cites them. Only the ham-radio collection is searchable in the sample tier.
- Finding: the library search box matched nothing for a full sentence, because every word must be on the page. The shelf now reduces the sentence to key words before searching.
- Finding: the 1B model sometimes cites a page number it was never given. The shelf now hides citation numbers that have no matching source.

### Ask quality, sample tier, 1B model (not a benchmark)

- Questions worded exactly as a library page title: the page was found 20 of 20 times.
- The same topics reworded by hand (12 questions): the right page was found 2 times; 8 found nothing (Ask says so and answers from the model alone); 2 returned loosely related pages.
- 10 questions outside the library (food, water, first aid, knots, a capital city, French): 9 returned no source; 1 returned an unrelated page.
- Reading 3 sourced answers against their pages: one was fine, one drifted into invented detail, and one said a filter "will likely prevent" key clicks when the cited page says no. Unsourced, the model gave a wrong bowline recipe. Treat answers as a pointer to the cited pages, not as the answer.

### Pocket kit with the 3B model, 2026-12-21

- `./build.sh --tier pocket` (3.9 GB download with the 1B model, 16 files, all checksums matched) ran end to end and was started with Llama 3.2 3B Q6 in place of the 1B model. The tier now downloads that same 3B Q6 file instead (about 2 GB more than the 1B model).
- The model also chooses which article titles to look up ("safe to drink" finds Water purification) and checks that each page is about the question's subject before it is used.
- After each answer the shelf flags any figure that is not in the pages the model read, since inventing numbers is its usual failure.
- Retrieval changed after the sample test: the question is searched with several wordings (strict to loose), articles named exactly like a key word (Burn, Frostbite, CPR) are looked up by title and follow redirects, Q&A pages keep the question plus the best answer, and a page is kept only if its title names a key word and it covers most of the question.
- When nothing matches, Ask no longer guesses: it says so and offers Find pages, the Emergency page, or "Ask the AI anyway". The prompt tells the model to use only the extracts and to cite each fact.
- 14 hand-picked practical questions (frostbite, hypothermia, water, fridge, burns, bleeding, choking, CPR, heat stroke, keeping warm, barbecue indoors, knots, a capital city, a bike tire): all but the barbecue question got relevant pages and a readable, cited answer in 4 to 14 seconds; the barbecue question was refused with no page. Answers still sometimes add steps the pages do not contain, so read the cited pages.

### Scored run and offline run, 2026-12-21

- Offline: the whole kit (kiwix-serve, serve.py, the 3B llamafile) was started under a macOS sandbox profile that denies all network traffic except loopback (a request to example.com failed at name lookup inside it). The shelf answered questions from the library and the local model as before. llamafile needed its own `--unsecure` flag only because two sandboxes cannot nest; switching Wi-Fi off itself was not done.
- Scored: 14 questions, each with facts the answer must contain (for example warm-water rewarming for frostbite, cool running water for burns, direct pressure for bleeding) and wording it must not contain. 10 of 14 passed. The four that failed: hypothermia signs (the list left out confusion and drowsiness), fridge without power (no hours given), bowline knot and flat bike tire (the library has no tying or repair steps, and Ask answered from loosely related pages instead of saying so). Three answers were flagged for figures not in the pages (CPR rates and depths, which are correct but unsourced).
- Tried and dropped: asking the 3B model whether the retrieved pages answer the question. It said NO for good water, burn and CPR pages, so it would have refused answerable questions.

### After the extract and grounding fixes, 2026-12-21

- Changes: extract windows now follow the question's intent (steps, signs, durations, causes) and skip reference lists; "fridge", "bike" and "tyre" map to the words the library uses; the prompt says to reply "the pages don't give the steps" for a how-to question the pages only discuss; each answer line is checked against the pages and lines that mostly are not in them are flagged in the chat as guesses.
- Scored again with the same 14 questions and the same expected facts: 13 of 14 passed on two separate runs. The miss differed (bike tire in the first, hypothermia signs missing confusion and drowsiness in the second), so the model's output varies run to run even at low temperature.
- The pass test only checks keywords. Two passes (bowline, bike tire) rest on pages that do not hold real steps; the grounding check flags 4 of the 5 bike-tire steps as not in the pages, and the bowline steps were not flagged.

### Repeatable run with answer withdrawal, 2026-12-21

- Temperature is now 0, so the same question gives the same answer. When at least half of an answer's lines are mostly absent from the pages, the shelf withdraws the answer and says so instead of leaving guessed steps on screen.
- The same 14 questions were scored twice: 14 of 14 both times, with identical results. For the bowline and the bike tire the library holds no real steps, so withdrawing the answer counts as correct in the scorer; the bike-tire answer was withdrawn and the bowline answer (steps taken from a climbing thread) was kept, unflagged.
- This is still a keyword check written by the same person who wrote the fixes, on 14 questions. It is not a benchmark.

### Everyday questions fall back to the model, 2026-12-21

- Feedback from the owner: a flat bike tire is common knowledge and the model can answer it, so withdrawing the answer was too strict. Now questions that touch health, fire, gas, electricity, chemicals, water or food safety still answer from library pages only (a miss offers Find pages, Emergency steps or "ask anyway"). Everyday questions the pages don't cover get a plain answer from the model, labelled "Not from the library".
- Ten held-out questions (not used while tuning) were read by hand: nosebleed, sprained ankle, bleach water treatment, tallest mountain and finding north were good; snake bite and food gone bad were generic; jellyfish was refused honestly; carbon monoxide symptoms wrongly said "not stated" until the passage picker stopped letting a repeated title word outweigh "symptoms", after which it quoted the page. Several answers took 40 to 80 seconds while this Mac was swapping heavily.

### Speed and start-up, 2026-12-21

- One batched model call now picks the relevant pages instead of one call per page: lookup went from 18 s to 10 s for "start a fire without matches" and from 6.7 s to 4.7 s for "food gone bad". Titles that are lists, games, albums or films are dropped before that.
- Whole answers still took 20 to 50 seconds in the last run, against 8 to 15 seconds earlier in the day, because this 16 GB Mac was at 11 GB of swap with under 1 GB free (browser, mail and chat apps open). Expect the first number on a laptop with free memory, not the second; it was not re-measured on a quiet machine.
- `start.sh` now restarts the model on the processor alone (`--gpu disable`) if it dies while loading. The model segfaulted once in the graphics-memory allocation when memory was short. Tested by killing the model two seconds after start: the launcher printed "restarted without the graphics chip", the model loaded on the CPU and answered the choking question correctly (59 s, on a Mac that was already swapping heavily).
- Latest scored run: 13 of 14. The water answer boiled for 1 to 3 minutes (correct) but the rubric wants the words filter, purify or similar, so it counts as a miss.

### Not run

- Linux: the Linux x86_64 and arm64 downloads (kiwix-tools, go-pmtiles) resolve with checksums using a faked `uname`, but nothing has been built or started on Linux. Windows runs through WSL, untested.
- The shelf and cellar tiers have not been built. Linux has not been run.
- Answer accuracy at scale: no benchmark.
