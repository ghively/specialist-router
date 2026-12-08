"""Run the chain in use on one made-up project, offline: no GPU, weights or network. A stand-in server answers in place of the 9B
with canned rules, so this shows the wiring and the hand-offs and says nothing about quality.
Usage: uv run python examples/demo.py [work folder]"""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from specialist_router import catalog, engine  # noqa: E402


def answer(prompt):
    """What the stand-in says: pick sentences by keyword; say yes to every sentence except a thank-you."""
    if "Reply with JSON only" in prompt:
        numbered = re.findall(r"^\[(\d+)\] (.*)$", prompt, re.M)
        having = lambda words: [int(n) for n, s in numbered if re.search(words, s)]
        got = {"how_it_works": having("turns|We thank"), "when_to_use": having("^Use "), "when_not_to_use": having("does not")}
        return {"message": {"content": json.dumps(got)}, "finish_reason": "stop"}
    yes = 'Sentence copied from its README: "We thank' not in prompt
    top = [{"token": "yes" if yes else "no", "logprob": 0}, {"token": "no" if yes else "yes", "logprob": -10}]
    return {"logprobs": {"content": [{"top_logprobs": top}]}}


class Stand(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps({"choices": [answer(request["messages"][0]["content"])]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    work = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "out" / "demo-work").resolve()
    os.environ.update(MLWIKI=str(HERE / "catalog"), no_proxy="127.0.0.1")
    (work / "out" / "pages").mkdir(parents=True, exist_ok=True)
    (work / "out" / "demo" / "results.jsonl").unlink(missing_ok=True)
    # put the saved pages where the fetch stage caches them, so nothing is downloaded
    for key, entry in catalog.entries().items():
        page = (HERE / "pages" / f"{entry['name'].lower()}.md").read_text()
        (work / "out" / "pages" / f"{hashlib.sha1(key.encode()).hexdigest()[:20]}.md").write_text(page)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    os.chdir(work)
    spec = tomllib.loads((ROOT / "pipelines" / "extractive.toml").read_text())
    engine.run(engine.build(spec, {"writer": url, "judge": url}), "out/demo", say=lambda text: print(text, flush=True))
    server.shutdown()
    subprocess.run([sys.executable, str(ROOT / "ops" / "release.py"), "--results", "out/demo"], check=True,
                   env={**os.environ, "PYTHONPATH": str(ROOT)})
    print((work / "out" / "demo" / "released.jsonl").read_text(), end="")


if __name__ == "__main__":
    main()
