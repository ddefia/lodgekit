#!/usr/bin/env python3
"""Lodge shelf server: one local address for everything, no internet needed.

  http://127.0.0.1:8090/            the shelf pages, maps (with byte ranges) and books
  http://127.0.0.1:8090/library/... the library (proxied to kiwix-serve on :8081)
  POST /api/ask                     asks the local model, after looking the question up in the library
  GET  /api/status                  which parts are running

Standard library only. Binds to 127.0.0.1, so nothing on the network can reach it.
"""
import html
import http.client
import json
import os
import math
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("RC_PORT", "8090"))
LIB = ("127.0.0.1", int(os.environ.get("RC_LIB_PORT", "8081")))
AI = ("127.0.0.1", int(os.environ.get("RC_AI_PORT", "8080")))

SPECIAL = re.compile(r"<\|[a-z_]+\|>")  # model control tokens never belong in an answer
SYSTEM = (
    "You are Lodge, a calm, practical assistant on an offline computer, possibly during an "
    "internet or power outage. Answer in the language of the question, in plain words, in at most "
    "about 150 words, with short numbered steps when the answer is a procedure. "
    "When library extracts are provided, use ONLY what the extracts say: do not add numbers, doses, "
    "times or steps that are not in them, and end every sentence that states a fact with its extract number in brackets, like [1] or [2]. "
    "If the question asks how to do something, the extracts must contain the steps. If they only discuss the topic "
    "(which one is best, comparisons, history) without the steps, reply only: The library pages I found don't give the steps. Open the pages listed below. "
    "If the extracts do not answer the question, say that in one sentence and stop. "
    "For medical emergencies, tell people to call 911 if any phone works."
)
# Library collections searched first for an answer: practical guides, then medicine, then encyclopedias.
PRIORITY = ["post-disaster", "water", "medicine", "food", "knots", "mdwiki", "wikipedia_en_medicine",
            "wikipedia_fr_medicine", "appropedia", "ifixit", "wikivoyage", "outdoors", "cooking",
            "ham", "diy", "wikipedia", "wikibooks"]


def upstream(addr, method, path, body=None, headers=None, timeout=20):
    conn = http.client.HTTPConnection(*addr, timeout=timeout)
    conn.request(method, path, body=body, headers=headers or {})
    return conn, conn.getresponse()


def get_text(addr, path, timeout=8):
    conn, r = upstream(addr, "GET", path, timeout=timeout)
    try:
        return r.status, r.read().decode("utf-8", "replace")
    finally:
        conn.close()


def get_page(path, timeout=6):
    """A library page, following the redirects some titles use (CPR -> Cardiopulmonary resuscitation)."""
    for _ in range(4):
        conn, r = upstream(LIB, "GET", path, timeout=timeout)
        try:
            if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                path = urllib.parse.urlsplit(r.getheader("Location")).path
                r.read()
                continue
            return path, r.status, r.read().decode("utf-8", "replace")
        finally:
            conn.close()
    return path, 0, ""


def alive(addr, path):
    try:
        status, _ = get_text(addr, path, timeout=2)
        return status < 500
    except OSError:
        return False


_books = None
_titles = {}
def books():
    """Names of the library's collections, most useful first."""
    global _books
    if _books is None:
        try:
            _, feed = get_text(LIB, "/library/catalog/v2/entries?count=-1")
            # The content path (e.g. wikipedia_en_top_mini_2026-11) is the name search accepts; <name> alone is rejected.
            names = re.findall(r'<link type="text/html" href="/library/content/([^"/]+)"', feed)
        except OSError:
            return []
        for entry in re.findall(r"(?s)<entry>(.*?)</entry>", feed):
            t = re.search(r"<title>(.*?)</title>", entry, re.S); c = re.search(r'/library/content/([^"/]+)"', entry)
            if t and c:
                _titles[c.group(1)] = html.unescape(t.group(1)).strip()
        rank = lambda n: next((i for i, k in enumerate(PRIORITY) if k in n), len(PRIORITY))
        _books = sorted(set(names), key=rank)
    return _books


def strip_html(page):
    page = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", page)
    page = re.sub(r"(?is)<(br|p|li|h[1-6]|tr|div)\b[^>]*>", "\n", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", text)).strip()


ACTION = ("apply", "pressure", "should", "treat", "treatment", "first aid", "remove", "cool ", "wash", "call ", "seek",
          "avoid", "do not", "don't", "keep ", "steps", "immediately", "management", "prevent", "elevat", "bandage",
          "recommended", "emergency", "rescue", "boil", "filter", "purif", "disinfect", "warm ", "dry ")


def intent_words(question):
    """What kind of passage answers this: steps, signs, a duration, a cause."""
    q = (question or "").lower()
    if re.search(r"\b(sign|signs|symptom|symptoms|recogni[sz]e|tell if)\b", q):
        return ("sign", "symptom", "include", "characteri", "present", "feel", "confus", "shiver", "pain", "pale", "numb")
    if re.search(r"\bhow long\b|\bhow many\b|\bhow much\b", q):
        return ("hours", "minutes", "days", "weeks", "up to", "at least", "about", "for ", "safe", "last")
    if re.search(r"\b(cause|causes|why)\b", q):
        return ("cause", "due to", "result", "because", "occurs", "risk")
    if re.search(r"\b(how (do|can|to|should)|what (should|do) i|treat|stop|fix|make|keep|tie|perform)\b", q):
        return ACTION
    return ()


def best_window(text, words, size=1400, howto=True, intent=ACTION):
    """The stretch of an article most worth reading: it mentions the question's words and, for a how-to
    question, says what to do (apply, remove, call, avoid) rather than why it happens."""
    paras = [p.strip() for p in text.split("\n") if len(p.strip()) > 40]
    if not paras:
        return text[:size]
    stems = [w[:5] for w in words]

    def score(p):
        low = p.lower()
        s = sum(min(low.count(w), 1) for w in stems)       # a word repeated 20 times is the page's topic, not an answer
        if re.search(r"retrieved \d{4}|doi:|isbn|bibcode|\bpmid\b|archived from the original", low):
            return 0                         # a reference list, not an answer
        s += (1.5 if intent is ACTION else 4.0) * sum(1 for a in intent if a in low)
        return s

    pscores = [score(p) for p in paras]
    best, best_i = -1, 0
    for i in range(len(paras)):          # the window that starts here and fits in `size`
        total, used = 0, 0
        for j in range(i, len(paras)):
            if used + len(paras[j]) > size and used:
                break
            used += len(paras[j])
            total += pscores[j]
        if total > best:
            best, best_i = total, i
    out = ""
    for p in paras[best_i:]:
        if len(out) + len(p) > size:
            break
        out += p + "\n"
    return out.strip() or paras[best_i][:size]


def clean(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def search_book(name, pattern, n=2):
    q = urllib.parse.urlencode({"pattern": pattern, "books.name": name, "format": "xml", "pageLength": n})
    try:
        status, xml = get_text(LIB, "/library/search?" + q, timeout=6)
    except OSError:
        return []
    if status != 200:
        return []
    hits = []
    for item in re.findall(r"(?s)<item>(.*?)</item>", xml):
        title = re.search(r"<title>(.*?)</title>", item, re.S)
        link = re.search(r"<link>(.*?)</link>", item, re.S)
        book = re.search(r"<book>\s*<title>(.*?)</title>", item, re.S)
        desc = re.search(r"<description>(.*?)</description>", item, re.S)
        if title and link:
            url = html.unescape(link.group(1)).strip()
            if re.search(r"/(users|tags|tagged)(/|$)", url):   # member and tag listings are never an answer
                continue
            hits.append({"title": html.unescape(title.group(1)).strip(),
                         "url": url,
                         "book": html.unescape(book.group(1)).strip() if book else name,
                         "snippet": clean(desc.group(1))[:260] if desc else ""})
    return hits


STOP = {"what", "when", "where", "which", "should", "would", "could", "there", "with", "keep", "going", "take", "best",
        "good", "long", "many", "much", "more", "most", "very", "only", "over", "after", "before", "while", "being",
        "perform", "doing", "using", "gets", "getting", "happen", "happens", "someone", "anyone", "something",
        "have", "from", "that", "this", "your", "does", "make", "need", "into", "about", "some", "they", "them",
        "their", "than", "then", "also", "just", "like", "know", "quoi", "comment", "est-ce", "pour"}


SHORT_STOP = {"how", "the", "and", "for", "are", "was", "can", "you", "why", "who", "not", "but", "any", "has", "had",
              "its", "our", "out", "too", "did", "off", "own", "let", "get", "got", "use", "may", "say", "see", "new",
              "now", "yes", "his", "her", "him", "she", "they", "with", "this", "that", "from", "have", "will", "your"}


CANON = {"fridge": "refrigerator", "fridges": "refrigerator", "bike": "bicycle", "tyre": "tire", "tyres": "tire",
         "tires": "tire", "kid": "child", "kids": "children", "doctor": "physician"}


def key_words(question):
    # Three-letter words are kept (CPR, ice, gas) unless they are plain filler.
    return [CANON.get(w, w) for w in re.findall(r"\w{3,}", question.lower()) if w not in STOP and w not in SHORT_STOP]


def find_pages(question, per_book=4, limit=12):
    """Pages across every collection that match the question's key words, for the Find pages view."""
    words = key_words(question)
    pattern = " ".join(words) or question
    names = books()[:16]
    if not names:
        return []
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda n: search_book(n, pattern, per_book), names))
    out, seen = [], set()
    for hits in results:
        for h in hits:
            if h["url"] not in seen:
                seen.add(h["url"])
                h["named"] = any(w[:5] in h["title"].lower() for w in words)  # title names a key word
                out.append(h)
    out.sort(key=lambda h: not h["named"])
    return out[:limit]


def title_pages(name, word, prefix=False):
    """The article named exactly like the word (Burn, Frostbite, Bleeding), found by title, not full text."""
    q = urllib.parse.urlencode({"content": name, "term": word, "count": 4})
    try:
        status, body = get_text(LIB, "/library/suggest?" + q, timeout=4)
        items = json.loads(body) if status == 200 else []
    except (OSError, ValueError):
        return []
    out = []
    for it in items:
        label = re.sub(r"<[^>]+>", "", html.unescape(it.get("label", ""))).strip()
        path = it.get("path")
        same = label.lower() == word.lower() or (prefix and label.lower().startswith(word.lower()) and len(label.split()) <= len(word.split()) + 1)
        if path and same:
            out.append({"title": label, "url": f"/library/content/{name}/{path}", "book": _titles.get(name, name), "exact": True})
    return out


def extract_for(title, text, words, question=""):
    """Question-and-answer pages: keep the start of the question plus the best stretch of the answers."""
    m = re.search(r"\n\s*\d+ Answers?\b", text)
    if m and m.start() > 40:
        return (text[:m.start()].strip()[:420] + "\n" + best_window(text[m.start():], words, 1250, intent=intent_words(question))).strip()
    return best_window(text, words, 1700, intent=intent_words(question))


def model_topics(question):
    """Ask the local model which encyclopedia articles would answer this. It knows that 'safe to drink'
    means 'Water purification' and 'stay warm' means 'Hypothermia', which word matching cannot see."""
    payload = json.dumps({"model": "local", "stream": False, "temperature": 0, "max_tokens": 40,
                          "stop": ["<|eot_id|>", "<|end_of_text|>"],
                          "messages": [{"role": "system", "content": "You name Wikipedia article titles."},
                                       {"role": "user", "content": f"Question: {question}\nGive the 3 Wikipedia article titles that best answer it, one per line, no numbers, no commentary. Use plain, common titles (for example Hypothermia, Water purification, Nosebleed, Flood, Carbon monoxide poisoning)."}]})
    try:
        conn, r = upstream(AI, "POST", "/v1/chat/completions", payload, {"Content-Type": "application/json"}, timeout=25)
        data = json.loads(r.read())
        conn.close()
        text = data["choices"][0]["message"]["content"]
    except (OSError, ValueError, KeyError, IndexError):
        return []
    out = []
    for line in text.splitlines():
        t = re.sub(r"^[\s\-*\d.)]+|[\"'*]", "", line).replace("_", " ").strip()
        if 0 < len(t.split()) <= 4 and t.lower() not in [x.lower() for x in out]:
            out.append(t)
    return out[:3]


def helps(question, title, extract):
    """The local model reads the start of a page and says whether it helps with this question."""
    payload = json.dumps({"model": "local", "stream": False, "temperature": 0, "max_tokens": 3,
                          "stop": ["<|eot_id|>", "<|end_of_text|>"],
                          "messages": [{"role": "system", "content": "You check whether a library page is about the subject of a question. Reply with one word: YES or NO."},
                                       {"role": "user", "content": f"Question: {question}\nPage title: {title}\nPage start: {extract[:350]}\n\nIs this page about the same subject the question asks about (the same injury, illness, object, task or situation)? A page about a song, album, film, band, place or any other subject is NO. Reply YES or NO."}]})
    try:
        conn, r = upstream(AI, "POST", "/v1/chat/completions", payload, {"Content-Type": "application/json"}, timeout=25)
        data = json.loads(r.read())
        conn.close()
        return data["choices"][0]["message"]["content"].strip().upper().startswith("YES")
    except (OSError, ValueError, KeyError, IndexError):
        return True      # if the model can't judge, keep the page rather than lose it


OFF_GENRE = re.compile(r"^list of\b|\b(game|games|deaths|incidents|accidents|album|film|song|band|novel|tv series|television series|episode|discography|filmography|controversy|in popular culture)\b|\((album|film|song|band|novel|tv series|video game)\)", re.I)


def helps_many(question, pages):
    """One model call that picks which pages are about the question's subject (much cheaper than one call per page)."""
    if not pages:
        return []
    listing = "\n".join(f"{i + 1}. {h['title']}: {h['extract'][:160].replace(chr(10), ' ')}" for i, h in enumerate(pages))
    payload = json.dumps({"model": "local", "stream": False, "temperature": 0, "max_tokens": 16,
                          "stop": ["<|eot_id|>", "<|end_of_text|>"],
                          "messages": [{"role": "system", "content": "You pick library pages that are about the subject of a question. Reply with the page numbers only, separated by commas, or the word none."},
                                       {"role": "user", "content": f"Question: {question}\n\nPages:\n{listing}\n\nWhich pages are about the same subject the question asks about (the same injury, illness, object, task or situation)? A page about a song, album, film, band or an unrelated place or topic does not count. Reply with numbers like 1,3 or none."}]})
    try:
        conn, r = upstream(AI, "POST", "/v1/chat/completions", payload, {"Content-Type": "application/json"}, timeout=40)
        data = json.loads(r.read())
        conn.close()
        reply = data["choices"][0]["message"]["content"].strip().lower()
    except (OSError, ValueError, KeyError, IndexError):
        return list(pages)                        # the model can't judge: keep everything
    if "none" in reply:
        return []
    keep = {int(n) - 1 for n in re.findall(r"\d+", reply)}
    chosen = [h for i, h in enumerate(pages) if i in keep]
    return chosen or list(pages)                  # an unreadable reply must not empty the list


def _queries(words):
    """Search wordings from strictest to loosest. Full-text search needs every word on the page, so a
    reworded question often needs a word or two dropped before it finds the page that answers it."""
    qs = [words]
    if len(words) > 2:
        qs += [words[:i] + words[i + 1:] for i in range(len(words))]
    if len(words) > 1:
        qs.append(sorted(words, key=len, reverse=True)[:2])
    qs.append([max(words, key=len)])
    seen, out = set(), []
    for q in qs:
        k = " ".join(q)
        if k not in seen:
            seen.add(k); out.append(q)
    return out[:7]


def look_up(question, limit=4):
    words = key_words(question)
    names = books()[:16]
    if not names:
        return []
    if not words:
        words = re.findall(r"\w{3,}", question.lower())[:4]
    if not words:
        return []
    cands, seen = [], set()
    for q in _queries(words):
        with ThreadPoolExecutor(8) as ex:
            results = list(ex.map(lambda n: search_book(n, " ".join(q), 3), names))
        for rank, hits in enumerate(results):        # collections are in priority order
            for h in hits:
                if h["url"] not in seen:
                    seen.add(h["url"]); h["rank"] = rank; cands.append(h)
        if len(cands) >= 6:
            break
    topics = model_topics(question) if alive(AI, "/health") else []
    terms = [(t, True) for t in topics] + [(w, False) for w in sorted(words, key=len, reverse=True)[:3]]
    for w, is_topic in terms:
        with ThreadPoolExecutor(8) as ex:
            exact = [h for hits in ex.map(lambda n: title_pages(n, w, is_topic), names) for h in hits]
        for rank, h in enumerate(exact):
            if h["url"] not in seen:
                seen.add(h["url"]); h["rank"] = rank; h["topic"] = is_topic; cands.append(h)
    # A page counts only if its title names a key word. Then it is scored by how much of the question
    # the page covers, so "safe drinking water" is not answered by a radio page about water in a cable.
    titled = [h for h in cands if h.get("topic") or any(w[:5] in h["title"].lower() for w in words)]
    titled.sort(key=lambda h: (not h.get("topic"), not h.get("exact"), -sum(1 for w in words if w[:5] in h["title"].lower()), h["rank"]))
    need = max(1, math.ceil(len(words) * 0.5))
    scored = []
    for h in titled[:12]:
        try:
            final, status, page = get_page(h["url"])
        except OSError:
            continue
        if status != 200:
            continue
        if final != h["url"]:                     # a redirect: show the article it leads to
            h["url"] = final
            t = re.search(r"<title>(.*?)</title>", page, re.S)
            if t:
                h["title"] = html.unescape(t.group(1)).strip()
        text = strip_html(page)
        low = (h["title"] + " " + text).lower()
        covered = sum(1 for w in words if w[:5] in low)
        if covered < (1 if h.get("topic") else math.ceil(len(words) * 0.6) if h.get("exact") else need):   # a title that is only one common word must cover most of the question
            continue
        h["extract"] = extract_for(h["title"], text, words, question)
        h["qa"] = bool(re.search(r"\n\s*\d+ Answers?\b", text))
        h["score"] = covered / len(words) + 1.0 * sum(1 for w in words if w[:5] in h["title"].lower()) / len(words) + (0.8 if h.get("exact") else 0) + (0.1 if h.get("topic") else 0)
        scored.append(h)
    scored.sort(key=lambda h: (-h["score"], h["rank"]))
    out, titles = [], set()
    for h in scored:                      # one page per title, even when two collections carry it
        if h.get("extract") and h["title"].lower() not in titles:
            titles.add(h["title"].lower()); out.append(h)
    # Keep one worked question-and-answer page in the mix: people have asked many of these for real.
    def is_qa(h):
        return bool(re.search(r"\n\s*\d+ Answers?\b", h.get("extract", "") + "\n")) or "Q&A" in h.get("book", "") or h.get("qa")
    top = out[:limit]
    for qa in [h for h in out[limit:] if is_qa(h)][:2 - sum(1 for h in top if is_qa(h))]:
        top = top + [qa]                  # up to two worked examples, in addition to the encyclopedia pages
    out = top
    if alive(AI, "/health"):
        # Pages found by exact title or by the model's own topic list were already matched on subject; judge only the rest.
        q_low = question.lower()
        out = [h for h in out if not (OFF_GENRE.search(h["title"]) and not OFF_GENRE.search(q_low))]   # a list of deaths or a game is not first aid
        unsure = [h for h in out if not (h.get("exact") or h.get("topic"))]
        ok = set(id(h) for h in helps_many(question, unsure))
        out = [h for h in out if h.get("exact") or h.get("topic") or id(h) in ok]
    return out[:limit + 2]


NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?:\s?(?:°\s?[CF]|%|hours?|hrs?|minutes?|mins?|days?|seconds?|cm|mm|inches|in|ml|mg|g|kg|lb|oz|mph|km))?", re.I)


def unsupported_numbers(answer, sources):
    """Figures the small model wrote that appear in none of the pages it was given: the usual way it goes wrong."""
    body = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", answer)
    body = re.sub(r"(?m)^\s*\d+[.)]\s", " ", body)               # list numbering
    have = " ".join(s["extract"] for s in sources).lower()
    have_nums = set(re.findall(r"\d+(?:[.,]\d+)?", have))
    out = []
    for m in NUM.finditer(body):
        raw = m.group(0).strip()
        n = re.match(r"\d+(?:[.,]\d+)?", raw).group(0)
        if n in have_nums or n == "911":          # 911 comes from Lodge's own prompt, not the model
            continue
        if False:
            continue
        if raw not in out:
            out.append(raw)
    return out[:6]


FILLER = set("which would should could there their about these those other after before while where being under again always keeps keep taking using using make makes making sure first then also".split())


def ungrounded(answer, sources):
    """Sentences or steps whose content words mostly do not appear in the pages: the model wrote them from memory."""
    have = " ".join(s["title"] + " " + s["extract"] for s in sources).lower()
    stems = set(re.findall(r"[a-z]{4,}", have))
    stems = stems | {w[:5] for w in stems}
    out, total = [], 0
    for line in re.split(r"\n+|(?<=[.!?])\s+", answer):
        t = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]|^\s*(?:\d+[.)]|[-*•])\s*|\*\*", "", line).strip()
        t = re.sub(r"\s+([.,;:])", r"\1", t)
        words = [w for w in re.findall(r"[a-z]{5,}", t.lower()) if w not in FILLER]
        if len(words) < 4 or t.lower().startswith(("note", "it's always", "if you are not", "if you're not", "call ")):
            continue
        total += 1
        hit = sum(1 for w in words if w in stems or w[:5] in stems)
        if hit / len(words) < 0.55:
            out.append(t if len(t) <= 130 else t[:130].rsplit(" ", 1)[0] + "…")
    return out, total


RISKY = re.compile(r"\b(bleed|blood|burn|scald|poison|overdose|dose|medic|drug|pill|infect|wound|fracture|broken bone|sprain|bite|sting|snake|spider|choke|choking|cpr|heart|stroke|seizure|faint|unconscious|breath|asthma|allerg|pregnan|baby|infant|child|fever|vomit|diarrh|dehydrat|hypotherm|frostbite|heat ?stroke|carbon monoxide|\bco\b|gas leak|propane|natural gas|fire|smoke|electri|shock|wire|drown|flood|chemical|bleach|ammonia|toxic|mushroom|berr(y|ies)|food safe|spoil|expired|botulism|boil water|purif|drink(ing)? water|safe to (eat|drink|use))", re.I)


class Shelf(SimpleHTTPRequestHandler):
    server_version = "Lodge"
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".pmtiles": "application/octet-stream",
                      ".pbf": "application/x-protobuf", ".epub": "application/epub+zip",
                      ".js": "text/javascript", ".json": "application/json"}

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    # ---- routing ----
    def do_GET(self):
        if self.path.startswith("/library"):
            return self.proxy(LIB)
        if self.path.startswith("/api/status"):
            return self.json({"ask": alive(AI, "/health"), "library": alive(LIB, "/library/"),
                              "books": len(books()) if alive(LIB, "/library/") else 0})
        if self.path.startswith("/api/search"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q", [""])[0].strip()[:300]
            found = find_pages(q) if q and alive(LIB, "/library/") else []
            return self.json({"q": q, "words": " ".join(key_words(q)), "results": found})
        if "Range" in self.headers:
            return self.ranged()
        return super().do_GET()

    def do_HEAD(self):
        if self.path.startswith("/library"):
            return self.proxy(LIB)
        return super().do_HEAD()

    def do_POST(self):
        if self.path.startswith("/api/ask"):
            return self.ask()
        self.send_error(404)

    # ---- helpers ----
    def json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def proxy(self, addr):
        try:
            conn, r = upstream(addr, self.command, self.path)
        except OSError:
            return self.send_error(502, "The library isn't running. Start Lodge with start.sh.")
        body = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        conn.close()

    def ranged(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return self.send_error(404)
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers["Range"].strip())
        size = os.path.getsize(path)
        if not m:
            return self.send_error(416)
        a, b = m.groups()
        start, end = (size - int(b), size - 1) if a == "" else (int(a), min(int(b) if b else size - 1, size - 1))
        if start > end or start >= size:
            self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left:
                chunk = f.read(min(left, 1 << 20))
                if not chunk:
                    break
                self.wfile.write(chunk); left -= len(chunk)

    def sse(self, obj):
        self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
        self.wfile.flush()

    def ask(self):
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except ValueError:
            return self.json({"error": "bad request"}, 400)
        question = str(req.get("q", "")).strip()[:2000]
        if not question:
            return self.json({"error": "empty question"}, 400)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        risky = bool(RISKY.search(question))
        anyway = bool(req.get("anyway"))
        sources = look_up(question) if not anyway and alive(LIB, "/library/") else []
        self.sse({"sources": [{"n": i + 1, "title": s["title"], "book": s["book"], "url": s["url"]}
                              for i, s in enumerate(sources)]})
        turns = []   # the last two exchanges, so a follow-up like "and for a child?" has something to follow
        for t in (req.get("history") or [])[-2:]:
            if isinstance(t, dict) and str(t.get("q", "")).strip() and str(t.get("a", "")).strip():
                turns += [{"role": "user", "content": str(t["q"])[:400]},
                          {"role": "assistant", "content": re.sub(r"\s*\[\d+\]", "", str(t["a"]))[:900]}]
        if not sources and not anyway:
            if risky:                       # health, fire, gas, water, food safety: pages or nothing, unless the person insists
                self.sse({"nomatch": True})
                return self.sse({"done": True})
            anyway = True                   # an everyday question the library lacks: a plain answer from the model, labelled as such
            self.sse({"general": True})
        context = "\n\n".join(f"[{i + 1}] {s['title']} ({s['book']}):\n{s['extract']}" for i, s in enumerate(sources))
        user = (f"Library extracts:\n{context}\n\nQuestion: {question}" if context else
                f"The library has no page on this. Answer simply and practically from general knowledge, in plain words, in under 120 words, with short numbered steps if it is a procedure. Do not use citation numbers. If it touches health, safety, fire, gas, electricity or chemicals, give only cautious basics and tell the person to check a trusted source.\n\nQuestion: {question}")
        payload = json.dumps({"model": "local", "stream": True, "temperature": 0, "max_tokens": 700,
                              "stop": ["<|eot_id|>", "<|end_of_text|>", "<|start_header_id|>"],
                              "messages": [{"role": "system", "content": SYSTEM}, *turns,
                                           {"role": "user", "content": user}]})
        answer = ""
        try:
            conn, r = upstream(AI, "POST", "/v1/chat/completions", payload,
                               {"Content-Type": "application/json"}, timeout=300)
            if r.status != 200:
                raise OSError(f"model answered {r.status}")
            for line in r:
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    tok = json.loads(data)["choices"][0]["delta"].get("content") or ""
                except (ValueError, KeyError, IndexError):
                    continue
                tok = SPECIAL.sub("", tok)
                if tok:
                    answer += tok
                    self.sse({"t": tok})
            conn.close()
            if sources and answer:
                bad = unsupported_numbers(answer, sources)
                if bad:
                    self.sse({"unsupported": bad})
                loose, total = ungrounded(answer, sources)
                if loose and len(loose) >= max(2, (total + 1) // 2):
                    self.sse({"retract": True, "risky": risky})          # most of it is not from the pages: take it back
                elif loose:
                    self.sse({"ungrounded": loose[:4]})
        except OSError:
            self.sse({"error": "The AI isn't answering yet. If Lodge just started, give it 30 seconds and ask again."})
        self.sse({"done": True})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Shelf)
    print(f"Lodge shelf on http://127.0.0.1:{PORT}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
