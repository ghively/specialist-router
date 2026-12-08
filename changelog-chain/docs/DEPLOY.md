# Spreading the chain across modest machines

Each model in `config/chain.yaml` has its own `base_url`. Any server that speaks the OpenAI chat API works: Ollama, llama.cpp's `llama-server`, vLLM, LM Studio.

Before using real data, set `SMCHAIN_MASK_SALT` to a private value on the machine that runs `smchain run`, and keep it the same between runs.

The reader named below, `qwen2.5:3b`, is under the Qwen Research License, which restricts commercial use. For a work job, check it or choose a model whose licence allows your use. Llama 3.2 has its own licence terms.

## A typical small setup

| Machine | Runs | Why there |
|---|---|---|
| Mini PC A (16 GB RAM, CPU) | Ollama with `qwen2.5:3b` (reader) | Ticket reading is bursty but cached, so a slow box is fine |
| Mini PC B (16 GB RAM, CPU or a small GPU) | Ollama with `llama3.2:3b` (writer) | Writing happens once per change; this is the box to make fast |
| Anything with Python | `smchain run` on a timer, the classic models, the change log | The classic models need no accelerator |

```yaml
models:
  reader: {backend: openai_compat, base_url: http://mini-a.lan:11434/v1, model: qwen2.5:3b, tier: small}
  writer: {backend: openai_compat, base_url: http://mini-b.lan:11434/v1, model: llama3.2:3b, tier: small}
  large:  {backend: anthropic, model: claude-opus-5-5, effort: low, tier: large}
```

On each Ollama box, let it listen beyond localhost (`OLLAMA_HOST=0.0.0.0`) and keep that port on your private network only.

Set `local_compute.watts` to what your boxes draw under load so the cost figures are yours.

## One machine with Docker Compose

`docker-compose.yml` starts two Ollama containers and a runner. It was written for this repository but not run where it was written, so treat it as a starting point.

```bash
docker compose up -d reader writer
docker compose exec reader ollama pull qwen2.5:3b
docker compose exec writer ollama pull llama3.2:3b
docker compose run --rm -e ANTHROPIC_API_KEY runner smchain bench --mode real --config config/compose.yaml --limit 50
```

## Running it every day

```bash
# every 15 minutes
smchain run --repo /path/to/your/config-repo --tickets /path/to/tickets.jsonl
```

`--tickets` expects one JSON object per line with `id`, `title`, `body`, `opened` and `closed`. Export from your ticket system into that shape. For a real config repo, `gitsource.py` expects files under `services/<service>/<file>.yaml`; change `read_events` if your layout differs, and add your services to `catalog.py`.

People fill in `your_ticket` in the CSV; `smchain learn` runs after them.
