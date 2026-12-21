#!/usr/bin/env bash
# Lodge — open the lodge. Works with no internet at all.
# Starts three small local programs, all bound to 127.0.0.1 (this computer only), and opens your browser:
#   8080  the AI model (llamafile)
#   8081  the library: Wikipedia, medical, repair and survival guides (kiwix-serve)
#   8090  the shelf: one address for all of it, plus maps and books (serve.py)
# Ctrl-C (or close this window) to shut everything down.
cd "$(dirname "$0")"
ROOT="$(pwd)"
LOG="$ROOT/.logs"; mkdir -p "$LOG"
PIDS=()
cleanup() { echo; echo "Closing the lodge…"; for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; exit 0; }
trap cleanup INT TERM HUP

ok()   { printf '  \033[32m●\033[0m %s\n' "$*"; }
miss() { printf '  \033[2m○ %s\033[0m\n' "$*"; }

echo
echo "  LODGE — when the network goes down, your answers don't"
echo

MODEL="$(ls "$ROOT"/model/*.llamafile 2>/dev/null | head -1)"
if [[ -n "$MODEL" ]]; then
  chmod +x "$MODEL"
  # "sh file" runs llamafile's portable launcher as a script. On Windows (WSL) this matters: started directly,
  # WSL hands the file to Windows, which refuses it.
  sh "$MODEL" --server --nobrowser --host 127.0.0.1 --port 8080 -c 8192 >"$LOG/ask.log" 2>&1 &
  MPID=$!; PIDS+=($MPID); ok "AI         loading (10–30 seconds)"
  # The model asks the graphics chip for memory, and a computer that is short of memory can refuse and crash it
  # while loading. If it is gone after a few seconds, start it again on the processor alone: slower, but it runs.
  for _ in 1 2 3 4 5 6 7 8; do sleep 1; kill -0 "$MPID" 2>/dev/null || break; done
  if ! kill -0 "$MPID" 2>/dev/null; then
    sh "$MODEL" --server --nobrowser --host 127.0.0.1 --port 8080 -c 8192 --gpu disable >>"$LOG/ask.log" 2>&1 &
    PIDS+=($!); ok "AI         restarted without the graphics chip"
  fi
else miss "AI         no model in this kit"; fi

ZIMS=("$ROOT"/library/*.zim)
if [[ -e "${ZIMS[0]}" ]]; then
  "$ROOT/bin/kiwix-serve" --address 127.0.0.1 --port 8081 --urlRootLocation /library "${ZIMS[@]}" >"$LOG/library.log" 2>&1 &
  KPID=$!; sleep 1
  if ! kill -0 "$KPID" 2>/dev/null && grep -q "not available on this system" "$LOG/library.log"; then
    # Windows (WSL): kiwix-serve doesn't recognise 127.0.0.1 there, so listen on the computer's IPv4 addresses.
    "$ROOT/bin/kiwix-serve" --address ipv4 --port 8081 --urlRootLocation /library "${ZIMS[@]}" >"$LOG/library.log" 2>&1 &
    KPID=$!
  fi
  PIDS+=($KPID); ok "Library    ${#ZIMS[@]} collections"
else miss "Library    no collections in this kit"; fi

PY="$(command -v python3 || true)"
if [[ -n "$PY" ]]; then
  "$PY" "$ROOT/serve.py" >"$LOG/shelf.log" 2>&1 &
  PIDS+=($!); SHELF="http://127.0.0.1:8090/"
  ok "Shelf      $SHELF"
else
  SHELF="file://$ROOT/index.html"
  miss "Shelf      python3 not found: opening from disk (AI, library search and maps need python3)"
fi

sleep 1.5
OPENED=1
if [[ "$(uname -s)" == Darwin ]]; then open "$SHELF"
elif grep -qi microsoft /proc/version 2>/dev/null && command -v cmd.exe >/dev/null; then cmd.exe /c start "" "$SHELF" >/dev/null 2>&1   # Windows (WSL)
elif command -v xdg-open >/dev/null; then (xdg-open "$SHELF" >/dev/null 2>&1 &)
else OPENED=0; fi
echo
if [[ $OPENED == 1 ]]; then echo "  Lodge is open in your browser at $SHELF"
else echo "  Open $SHELF in your web browser."; fi
echo "  Leave this window running; press Ctrl-C or close it to stop Lodge."
wait
