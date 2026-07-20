"""CLI chat with the Cigar Time expert.

  .venv/bin/python -m agent.chat "full-bodied under $12 that smokes like a Flathead"
  .venv/bin/python -m agent.chat            # interactive REPL

Ensures the 4090 is in chat mode (swap service :8098) before the first call.
"""
import json
import sys
import urllib.request


def ensure_chat():
    req = urllib.request.Request(
        "http://127.0.0.1:8098/ensure", data=json.dumps({"mode": "chat"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        res = json.loads(r.read())
    if not res.get("ok"):
        raise SystemExit(f"could not put GPU in chat mode: {res}")
    if res.get("swapped"):
        print("[chat] swapped GPU to chat mode")


def main():
    ensure_chat()
    from . import graph
    history = None
    if len(sys.argv) > 1:
        answer, _ = graph.ask(" ".join(sys.argv[1:]))
        print(answer)
        return
    print("Cigar Time — expert chat (blank line to exit)")
    while True:
        try:
            q = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        answer, history = graph.ask(q, history)
        print(f"\nexpert> {answer}")


if __name__ == "__main__":
    main()
