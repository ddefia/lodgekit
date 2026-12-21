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
    "internet or power outage. Answer in the language of the question. Give short, concrete, safe steps. "
    "When library extracts are provided, base the answer on them and cite them as [1], [2]. "
    "If the extracts do not cover the question, say so briefly, then answer from general knowledge. "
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


def alive(addr, path):
    try:
        status, _ = get_text(addr, path, timeout=2)
        return status < 500
    except OSError:
        return False


_books = None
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
        rank = lambda n: next((i for i, k in enumerate(PRIORITY) if k in n), len(PRIORITY))
        _books = sorted(set(names), key=rank)
    return _books


def strip_html(page):
    page = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", page)
    page = re.sub(r"(?is)<(br|p|li|h[1-6]|tr|div)\b[^>]*>", "\n", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", text)).strip()


def best_window(text, words, size=1400):
    """The stretch of an article that mentions the question's words most."""
    paras = [p.strip() for p in text.split("\n") if len(p.strip()) > 40]
    if not paras:
        return text[:size]
    scored = [(sum(p.lower().count(w) for w in words), i) for i, p in enumerate(paras)]
    _, start = max(scored)
    out = ""
    for p in paras[start:]:
        if len(out) + len(p) > size:
            break
        out += p + "\n"
    return out.strip() or paras[start][:size]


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


STOP = {"what", "when", "where", "which", "should", "would", "could", "there", "with",
        "have", "from", "that", "this", "your", "does", "make", "need", "into", "about", "some", "they", "them",
        "their", "than", "then", "also", "just", "like", "know", "quoi", "comment", "est-ce", "pour"}


def key_words(question):
    return [w for w in re.findall(r"\w{4,}", question.lower()) if w not in STOP]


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


def look_up(question, limit=3):
    words = key_words(question)
    pattern = " ".join(words) or question
    names = books()[:16]
    if not names:
        return []
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda n: search_book(n, pattern), names))
    picked, seen = [], set()
    for hits in results:          # already in priority order
        for h in hits[:1]:
            if h["title"].lower() not in seen:
                seen.add(h["title"].lower()); picked.append(h)
    picked = picked[:limit]
    # Full-text search matches any one word, so "safe drinking water" can surface a radio page about
    # water in a cable. Keep a page only if its title names one key word and the page mentions most of them.
    need = max(1, math.ceil(len(words) * 0.75))
    for h in picked:
        try:
            _, page = get_text(LIB, h["url"], timeout=6)
            text = strip_html(page)
            low = (h["title"] + " " + text).lower()
            covered = sum(1 for w in words if w[:5] in low)
            titled = any(w[:5] in h["title"].lower() for w in words)  # sidebars add stray words; the title doesn't
            h["extract"] = best_window(text, words) if covered >= need and titled else ""
        except OSError:
            h["extract"] = ""
    return [h for h in picked if h["extract"]]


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

        sources = look_up(question) if alive(LIB, "/library/") else []
        self.sse({"sources": [{"n": i + 1, "title": s["title"], "book": s["book"], "url": s["url"]}
                              for i, s in enumerate(sources)]})
        turns = []   # the last two exchanges, so a follow-up like "and for a child?" has something to follow
        for t in (req.get("history") or [])[-2:]:
            if isinstance(t, dict) and str(t.get("q", "")).strip() and str(t.get("a", "")).strip():
                turns += [{"role": "user", "content": str(t["q"])[:400]},
                          {"role": "assistant", "content": re.sub(r"\s*\[\d+\]", "", str(t["a"]))[:900]}]
        context = "\n\n".join(f"[{i + 1}] {s['title']} ({s['book']}):\n{s['extract']}" for i, s in enumerate(sources))
        user = (f"Library extracts:\n{context}\n\nQuestion: {question}" if context else
                f"No library pages matched this question. Answer from general knowledge and do not use citation numbers.\n\nQuestion: {question}")
        payload = json.dumps({"model": "local", "stream": True, "temperature": 0.3, "max_tokens": 700,
                              "stop": ["<|eot_id|>", "<|end_of_text|>", "<|start_header_id|>"],
                              "messages": [{"role": "system", "content": SYSTEM}, *turns,
                                           {"role": "user", "content": user}]})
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
                    self.sse({"t": tok})
            conn.close()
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
