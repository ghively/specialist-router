"""The processor specialists. Heavy imports happen only when a worker builds one. Each takes a dict and returns plain data."""
import math
import os
import re
from functools import lru_cache

from specialist_router import parse, text

# model revisions pinned to the ones whose documentation was read
REVISIONS = {
    "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    "Alibaba-NLP/gte-reranker-modernbert-base": "f7481e6055501a30fb19d090657df9ec1f79ab2c",
    "MoritzLaurer/ModernBERT-base-zeroshot-v2.0": "d421c4545a438fd006fb43f8b981c5d908faa1e1",
    "chentong00/propositionizer-wiki-flan-t5-large": "aaa3ddeef7ac710cdbfa3ae306fa2c6fec21884a",
    "KRLabsOrg/lettucedect-base-modernbert-en-v1": "bbd77832f52f9bd87546a3924c032467921f5c34",
    "vectara/hallucination_evaluation_model": "de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8",
    "Tamarillo/groundedness-guard-base": "e3df8d43b4c071de8cb69b9628f1087c83bad5c3",
    "fastino/gliner2.5-base-v1": "07d99c0ba5d15cb3b24e0a236fa99bdd4ef87a5c",
    "ibm-granite/granite-guardian-hap-38m": "faf9291163c7363d4a7ba7fc1dc72243214af931",
}


@lru_cache(maxsize=1)
def embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu", revision=REVISIONS["BAAI/bge-small-en-v1.5"])


def embed():
    m = embedder()
    return lambda x: m.encode(x["texts"], normalize_embeddings=True, batch_size=32).tolist()


def rerank():
    from sentence_transformers import CrossEncoder
    m = CrossEncoder("Alibaba-NLP/gte-reranker-modernbert-base", device="cpu", revision=REVISIONS["Alibaba-NLP/gte-reranker-modernbert-base"])
    return lambda x: [float(s) for s in m.predict([(x["query"], t[:4000]) for t in x["texts"]], batch_size=8)] if x["texts"] else []


def tag():
    from transformers import pipeline
    m = pipeline("zero-shot-classification", model="MoritzLaurer/ModernBERT-base-zeroshot-v2.0", revision=REVISIONS["MoritzLaurer/ModernBERT-base-zeroshot-v2.0"], device="cpu")

    def run(x):
        if not x["texts"]:
            return []
        out = m([t[:1500] for t in x["texts"]], x["labels"], multi_label=False, hypothesis_template="This comment is a {}.", batch_size=8)
        return [[o["labels"][0], float(o["scores"][0])] for o in (out if isinstance(out, list) else [out])]
    return run


@lru_cache(maxsize=256)
def indexed(source):
    parts = text.chunks(source, 1200)
    return parts, embedder().encode(parts, normalize_embeddings=True)


def statement(claim):
    return f"About {claim['name']}: {claim['sentence']}"


def retrieve(claim):
    parts, vectors = indexed(claim["source"])
    similarity = vectors @ embedder().encode([statement(claim)], normalize_embeddings=True)[0]
    return [parts[i] for i in similarity.argsort()[::-1][:4]], float(similarity.max())


def context(claim):
    return f"Project: {claim['name']}\n" + "\n".join(retrieve(claim)[0])


def bge_small():
    embedder()
    return lambda claim: retrieve(claim)[1]


def hhem():
    from transformers import AutoModelForSequenceClassification
    # This repository ships its own model code. Read it before changing the model or its revision.
    model = AutoModelForSequenceClassification.from_pretrained(
        "vectara/hallucination_evaluation_model", revision=REVISIONS["vectara/hallucination_evaluation_model"], trust_remote_code=True).eval()
    return lambda c: max(float(v) for v in model.predict([(f"Project: {c['name']}\n{p}", statement(c)) for p in retrieve(c)[0]]))


def lettuce():
    from lettucedetect.models.inference import HallucinationDetector
    detector = HallucinationDetector(method="transformer", model_path="KRLabsOrg/lettucedect-base-modernbert-en-v1", device="cpu")

    def run(c):
        spans = detector.predict(context=[context(c)], question=None, answer=statement(c), output_format="spans")
        return 1 - max((s.get("confidence", 1) for s in spans), default=0)
    return run


def tamarillo():
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer
    repo = "Tamarillo/groundedness-guard-base"
    tokenizer = AutoTokenizer.from_pretrained(repo, revision=REVISIONS[repo])
    model = AutoModelForTokenClassification.from_pretrained(repo, revision=REVISIONS[repo]).float().eval()

    def run(c):
        enc = tokenizer(context(c), statement(c), truncation="only_first", max_length=3584, return_token_type_ids=False,
                        return_offsets_mapping=True, return_tensors="pt")
        offsets, ids = enc.pop("offset_mapping")[0].tolist(), enc.sequence_ids(0)
        with torch.no_grad():
            logits = model(**enc).logits[0].float()
        margin = logits[:, 1] - logits[:, 0]
        answer = [i for i, s in enumerate(ids) if s == 1 and offsets[i][1] > offsets[i][0]]
        worst = torch.topk(margin[answer], k=min(6, len(answer))).values
        return float(1 - torch.sigmoid((torch.logsumexp(2 * worst, 0) - math.log(len(worst))) / 2))
    return run


def split():
    import json
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    repo = "chentong00/propositionizer-wiki-flan-t5-large"
    tokenizer = AutoTokenizer.from_pretrained(repo, revision=REVISIONS[repo])
    model = AutoModelForSeq2SeqLM.from_pretrained(repo, revision=REVISIONS[repo]).eval()

    def run(x):
        text = f"Title: {x['title']}. Section: . Content: {x['text']}"
        out = model.generate(tokenizer(text, return_tensors="pt", truncation=True, max_length=512).input_ids, max_new_tokens=512)
        try:
            got = json.loads(tokenizer.decode(out[0], skip_special_tokens=True))
        except ValueError:
            got = []
        return [s for s in got if isinstance(s, str) and len(s) > 8] or [x["text"]]
    return run


def extractor():
    """GLiNER2.5 needs a newer loader than the checkers: run this one from its own environment.
    As its card says: AutoExtractor, described labels, the long-document call, confidences kept."""
    from gliner2 import AutoExtractor
    model = AutoExtractor.from_pretrained("fastino/gliner2.5-base-v1", revision=REVISIONS["fastino/gliner2.5-base-v1"])
    labels = {"software license": "The licence name that applies to this project's code or model weights",
              "parameter count": "The number of parameters of this model, such as 1.5B or 340M",
              "release date": "When this model or version was released",
              "hardware requirement": "Memory or processor needed to run it",
              "supported language": "A human language the model handles",
              "input modality": "The kind of input accepted, such as text, image or audio"}

    def run(x):
        body = parse.front_matter(x["text"])[1]
        return model.extract_entities_long(body, labels, chunk_size=384, chunk_overlap=64, include_confidence=True, include_spans=True)
    return run


def screen():
    """True for text that may be published: no abuse (Granite Guardian HAP, sentence by sentence, worst one counts) and no
    contact details (Presidio)."""
    import torch
    from presidio_analyzer import AnalyzerEngine
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    repo = "ibm-granite/granite-guardian-hap-38m"
    tokenizer = AutoTokenizer.from_pretrained(repo, revision=REVISIONS[repo])
    model = AutoModelForSequenceClassification.from_pretrained(repo, revision=REVISIONS[repo], use_safetensors=True).eval()
    analyzer = AnalyzerEngine()
    private = ["EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS", "US_SSN"]

    def ok(comment, threshold):
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", comment) if s.strip()] or [comment]
        with torch.no_grad():
            enc = tokenizer(sentences, padding=True, truncation=True, return_tensors="pt")
            toxic = torch.softmax(model(**enc).logits, dim=1)[:, 1].max().item()
        return toxic < threshold and not analyzer.analyze(text=comment, entities=private, language="en")
    return lambda x: [ok(t, x.get("threshold", 0.5)) for t in x["texts"]]


def verifier():
    """The checker trained on this machine by ops/train_checker.py: probability that the source supports the sentence."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    path = os.environ.get("CHECKER", "models/checker")
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForSequenceClassification.from_pretrained(path).float().eval()
    yes = {v.lower(): k for k, v in model.config.id2label.items()}["entailment"]

    def run(c):
        enc = tokenizer(c["source"], c["sentence"], truncation="only_first", max_length=1024, return_tensors="pt")
        with torch.no_grad():
            return float(torch.softmax(model(**enc).logits[0], -1)[yes])
    return run


def useful():
    """The small judge trained by ops/distill.py on the large judge's scores: is this sentence a good line for its field?"""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    path = os.environ.get("USEFUL", "models/useful")
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForSequenceClassification.from_pretrained(path).float().eval()

    def run(c):
        enc = tokenizer(f"{c['field'].replace('_', ' ')} | {c['name']}", c["sentence"], truncation=True, max_length=128, return_tensors="pt")
        with torch.no_grad():
            return float(torch.sigmoid(model(**enc).logits[0, 0]))
    return run


BUILDERS = {f.__name__: f for f in (embed, rerank, tag, bge_small, hhem, lettuce, tamarillo, split, extractor, screen, verifier, useful)}
