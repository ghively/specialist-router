"""Fine-tune a small entailment model on rule-made pairs, so that checking needs only this machine. Reports ranking power on
labelled claims from sources never trained on, before and after. The model is saved either way: read the report.
Usage: python ops/train_checker.py <pairs.jsonl> <claims.jsonl> <labels.jsonl> <out-dir> [--base repo] [--epochs 2]"""
import argparse
import json
import random
import sys

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

sys.path.insert(0, ".")
from specialist_router import fit  # noqa: E402

BASES = {"MoritzLaurer/ModernBERT-base-zeroshot-v2.0": "d421c4545a438fd006fb43f8b981c5d908faa1e1",
         "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli": "6f5cf0a2b59cabb106aca4c287eed12e357e90eb"}

ap = argparse.ArgumentParser()
ap.add_argument("pairs"), ap.add_argument("claims"), ap.add_argument("labels"), ap.add_argument("out")
ap.add_argument("--base", default="MoritzLaurer/ModernBERT-base-zeroshot-v2.0")
ap.add_argument("--epochs", type=int, default=1)
ap.add_argument("--rate", type=float, default=2e-5)
args = ap.parse_args()
torch.manual_seed(0)
device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
tok = AutoTokenizer.from_pretrained(args.base, revision=BASES[args.base])
model = AutoModelForSequenceClassification.from_pretrained(args.base, revision=BASES[args.base], use_safetensors=True,
                                                           attn_implementation="eager" if "DeBERTa" in args.base else "sdpa").float().to(device)
yes = {v.lower(): k for k, v in model.config.id2label.items()}["entailment"]
no = next(i for i in range(model.config.num_labels) if i != yes)


def encode(rows):
    return tok([r["premise"] for r in rows], [r["claim"] for r in rows], truncation="only_first", max_length=384, padding=True, pad_to_multiple_of=64,
               return_tensors="pt").to(device)


@torch.no_grad()
def score(rows):
    model.eval()
    return [p for i in range(0, len(rows), 16) for p in torch.softmax(model(**encode(rows[i:i + 16])).logits, -1)[:, yes].tolist()]


def auc(scores, labels):
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    return sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1)


labels = {r["key"]: r for r in map(json.loads, open(args.labels))}
real = [{"key": r["key"], "group": r["id"], "premise": r["quote"] or r["excerpt"], "claim": r["sentence"], "label": labels[r["key"]]["supported"]}
        for r in map(json.loads, open(args.claims)) if r["key"] in labels]
pairs = [json.loads(x) for x in open(args.pairs)]
random.Random(0).shuffle(pairs)
check = [p for p in pairs if fit.bucket("v" + p["group"], 20) == 0]
train = [p for p in pairs if fit.bucket("v" + p["group"], 20) != 0]
held = [r for r in real if fit.bucket(r["group"], 10) < 3]


def report(when):
    s = {"rule_pairs": round(auc(score(check), [p["label"] for p in check]), 3),
         "real_claims_held_out": round(auc(score(held), [r["label"] for r in held]), 3),
         "real_claims_all": round(auc(score(real), [r["label"] for r in real]), 3)}
    print(when, s, flush=True)
    return s


print(len(train), "training pairs on", device, "|", len(real), "labelled claims,", len(held), "held out", flush=True)
before = report("before")
size, steps = 16, args.epochs * (len(train) // 16)
optimizer = torch.optim.AdamW(model.parameters(), lr=args.rate, weight_decay=0.01)
schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)
for epoch in range(args.epochs):
    model.train()
    random.Random(epoch).shuffle(train)
    for i in range(0, len(train) // size * size, size):
        batch = train[i:i + size]
        target = torch.tensor([yes if r["label"] else no for r in batch], device=device)
        loss = torch.nn.functional.cross_entropy(model(**encode(batch)).logits, target)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step(), schedule.step(), optimizer.zero_grad()
        if device == "mps" and i // size % 50 == 49:
            torch.mps.empty_cache()  # batches of different lengths otherwise pile up in the cache
        if i // size % 100 == 0:
            print(f"epoch {epoch} step {i // size}/{len(train) // size} loss {loss.item():.3f}", flush=True)
    after = report(f"after epoch {epoch + 1}")
model.save_pretrained(args.out)
tok.save_pretrained(args.out)
json.dump({"base": args.base, "pairs": len(train), "before": before, "after": after}, open(args.out + "/report.json", "w"), indent=1)
with open(args.out + "/scores.jsonl", "w") as f:
    f.write("".join(json.dumps({"key": r["key"], "score": s}) + "\n" for r, s in zip(real, score(real))))
