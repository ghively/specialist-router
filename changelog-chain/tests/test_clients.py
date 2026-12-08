"""The two real clients, tested offline: a fake OpenAI-compatible server and a fake Anthropic client."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

from smchain.llm import AnthropicLLM, OpenAICompatLLM


class _Handler(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Handler.seen.append((self.path, body))
        out = {"choices": [{"message": {"content": "<think>hmm</think>{\"ok\": true}"}}],
               "usage": {"prompt_tokens": 12, "completion_tokens": 5}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def test_openai_compatible_client(monkeypatch):
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(v, raising=False)
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        llm = OpenAICompatLLM("qwen2.5:3b", base_url=f"http://127.0.0.1:{srv.server_port}/v1")
        r = llm.complete("sys", "user", json_mode=True)
        assert r.error is None and r.text == '{"ok": true}'
        assert (r.in_tokens, r.out_tokens) == (12, 5)
        path, body = _Handler.seen[-1]
        assert path == "/v1/chat/completions" and body["response_format"] == {"type": "json_object"}
    finally:
        srv.shutdown()


def test_openai_compatible_client_fails_softly():
    r = OpenAICompatLLM("x", base_url="http://127.0.0.1:9/v1", timeout=1).complete("s", "u")
    assert r.error and r.text == ""


class _FakeMessages:
    def __init__(self, stop="end_turn"):
        self.kwargs, self.stop = None, stop

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(stop_reason=self.stop, usage=SimpleNamespace(input_tokens=40, output_tokens=9),
                               content=[SimpleNamespace(type="text", text='{"kind": "scaling"}')])


def test_anthropic_client_sends_schema_and_effort():
    fake = SimpleNamespace(messages=_FakeMessages())
    llm = AnthropicLLM("claude-opus-5-5", client=fake)
    schema = {"type": "object", "properties": {"kind": {"type": "string"}}, "required": ["kind"], "additionalProperties": False}
    r = llm.complete("sys", "user", schema=schema)
    assert r.text == '{"kind": "scaling"}' and r.error is None
    k = fake.messages.kwargs
    assert k["model"] == "claude-opus-5-5"
    assert k["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": schema}}


def test_anthropic_refusal_is_an_error():
    llm = AnthropicLLM(client=SimpleNamespace(messages=_FakeMessages(stop="refusal")))
    assert llm.complete("s", "u").error == "refusal"


def test_queue_llm_records_pending_then_replays_answers(tmp_path):
    import json
    from smchain.llm import QueueLLM
    pend, ans = tmp_path / "pending.jsonl", tmp_path / "answers-x.jsonl"
    q = QueueLLM("big", ans, pend)
    r = q.complete("sys", "user prompt", task="decide")
    assert r.error == "pending" and r.text == ""
    key = json.loads(pend.read_text().splitlines()[0])["key"]
    ans.write_text(json.dumps({"key": key, "text": {"kind": "scaling", "ticket": "none"}}) + "\n")
    r2 = QueueLLM("big", ans, pend).complete("sys", "user prompt")
    assert r2.error is None and json.loads(r2.text)["kind"] == "scaling" and r2.extra["estimated"]


def test_cached_llm_reuses_answers(tmp_path):
    from smchain.llm import CachedLLM, LLMResult

    class Inner:
        model, tier, calls = "m", "small", 0
        def complete(self, system, user, **kw):
            Inner.calls += 1
            return LLMResult("hi", 3, 1, 0.5, "m", "small")

    c = CachedLLM(Inner(), tmp_path / "c.jsonl")
    c.complete("s", "u")
    again = CachedLLM(Inner(), tmp_path / "c.jsonl").complete("s", "u")
    assert again.text == "hi" and Inner.calls == 1


def test_trace_llm_writes_every_call(tmp_path):
    import json
    from smchain.llm import LLMResult, TraceLLM

    class Inner:
        model, tier = "m", "small"
        def complete(self, system, user, **kw):
            return LLMResult("answer", 5, 2, 0.25, "m", "small")

    t = TraceLLM(Inner(), tmp_path / "trace.jsonl", "chain", "reader")
    t.complete("sys", "usr", task="read", meta={"ticket_id": "CHG-1"})
    d = json.loads((tmp_path / "trace.jsonl").read_text())
    assert d["role"] == "reader" and d["user"] == "usr" and d["answer"] == "answer" and d["source"] == "live call"
