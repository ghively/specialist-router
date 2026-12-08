"""A worker process: loads some members and answers POST /<member> with JSON. One process per member runs them side by side.
Usage: python -m specialist_router.serve --members hhem --port 8402     (listens on this machine only; no authentication)"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

MAX_BODY = 4_000_000
BUSY_WAIT = 30


def handler(members):
    lock = Lock()  # the models are not thread safe

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, payload):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(200, {"members": sorted(members)})

        def do_POST(self):
            name, size = self.path.strip("/"), int(self.headers.get("Content-Length") or 0)
            if name not in members or not 0 < size <= MAX_BODY:
                return self.reply(400, {"error": "bad request"})
            body = json.loads(self.rfile.read(size))
            if not lock.acquire(timeout=BUSY_WAIT):  # one stuck request must not hold up everything behind it: the caller tries another copy
                return self.reply(503, {"error": "busy"})
            try:
                result = members[name](body)
            except Exception as e:  # the caller treats a failed member as missing
                return self.reply(500, {"error": f"{type(e).__name__}: {e}"[:300]})
            finally:
                lock.release()
            self.reply(200, {"result": result})

        def log_message(self, *args):
            pass

    return Handler


def main():
    from specialist_router import members
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--members", required=True, help="comma separated: " + ",".join(members.BUILDERS))
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    loaded = {n: members.BUILDERS[n]() for n in args.members.split(",")}
    print("ready", ",".join(loaded), flush=True)
    ThreadingHTTPServer((args.host, args.port), handler(loaded)).serve_forever()


if __name__ == "__main__":
    main()
