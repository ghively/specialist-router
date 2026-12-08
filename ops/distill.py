"""Train a small usefulness judge on the large judge's own scores, then compare both against labelled sentences that were never
trained on. Usage: python ops/distill.py <train.jsonl> <test.jsonl> <out-dir> [--base repo] [--epochs 2]
Rows: {"name", "field", "sentence", "nine": the large judge's score}; test rows also have "useful" and "set"."""
import argparse
import json
import random
import time

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

ap = argparse.ArgumentParser()
ap.add_argument("train"), ap.add_argument("test"), ap.add_argument("out")
ap.add_argument("--base", default="answerdotai/ModernBERT-base")
ap.add_argument("--epochs", type=int, default=2)
ap.add_argument("--rate", type=float, default=5e-5)
args = ap.parse_args()
torch.manual_seed(0)
device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
tok = AutoTokenizer.from_pretrained(args.base)
model = AutoModelForSequenceClassification.from_pretrained(args.base, num_labels=1).float().to(device)


def encode(rows):
    return tok([f"{r['field'].replace('_', ' ')} | {r['name']}" for r in rows], [r["sentence"] for r in rows], truncation=True,
               max_length=128, padding=True, pad_to_multiple_of=32, return_tensors="pt").to(device)


@torch.no_grad()
def score(rows):
    model.eval()
    return [p for i in range(0, len(rows), 32) for p in torch.sigmoid(model(**encode(rows[i:i + 32])).logits[:, 0]).tolist()]


def auc(scores, labels):
    pos, neg = [s for s, y in zip(scores, labels) if y], [s for s, y in zip(scores, labels) if not y]
    return round(sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1), 3)


train, test = ([json.loads(x) for x in open(f)] for f in (args.train, args.test))
size, steps = 32, args.epochs * (len(train) // 32)
optimizer = torch.optim.AdamW(model.parameters(), lr=args.rate, weight_decay=0.01)
schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)
print(len(train), "training sentences on", device, flush=True)
for epoch in range(args.epochs):
    model.train()
    random.Random(epoch).shuffle(train)
    for i in range(0, len(train) // size * size, size):
        batch = train[i:i + size]
        target = torch.tensor([r["nine"] for r in batch], dtype=torch.float32, device=device)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(model(**encode(batch)).logits[:, 0], target)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step(), schedule.step(), optimizer.zero_grad()
        if i // size % 100 == 0:
            torch.mps.empty_cache() if device == "mps" else None
            print(f"epoch {epoch} step {i // size}/{len(train) // size} loss {loss.item():.3f}", flush=True)
    mine, report = score(test), {}
    for name in sorted({r["set"] for r in test}):
        rows = [(s, r) for s, r in zip(mine, test) if r["set"] == name]
        useful = [r["useful"] for _, r in rows]
        keep = sum(r["nine"] >= 0.95 for _, r in rows)  # release as many as the large judge would, then compare how many are right
        top = lambda key: sum(r["useful"] for _, r in sorted(rows, key=key, reverse=True)[:keep])
        report[name] = {"sentences": len(rows), "useful_share": round(sum(useful) / len(rows), 3),
                        "auc_small": auc([s for s, _ in rows], useful), "auc_large": auc([r["nine"] for _, r in rows], useful),
                        "released": keep, "right_small": top(lambda x: x[0]), "right_large": top(lambda x: x[1]["nine"])}
    print("after epoch", epoch + 1, json.dumps(report), flush=True)
model.save_pretrained(args.out), tok.save_pretrained(args.out)
for where in (device, "cpu"):
    device = where
    model.to(where)
    start = time.time()
    score(test)
    print(f"speed on {where}: {len(test) / (time.time() - start):.0f} sentences a second", flush=True)
with open(args.out + "/scores.jsonl", "w") as f:
    model.to("cpu")
    f.write("".join(json.dumps({**r, "small": s}) + "\n" for r, s in zip(test, score(test))))
