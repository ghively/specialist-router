"""Stage 3: what a project page already states as structure. No model."""
import re

import yaml
from markdown_it import MarkdownIt

INSTALL = re.compile(r"^\s*(?:\$\s*)?(?:sudo\s+)?(pip3? install|python3? -m pip install|uv (?:add|pip install|tool install)|"
                     r"conda (?:install|create|env create)|mamba |npm (?:i|install)\b|pnpm add|yarn add|cargo (?:add|install)|"
                     r"go (?:get|install)|brew install|apt(?:-get)? install|docker (?:pull|run|compose)|git clone|poetry add|gem install|"
                     r"install\.packages|ollama (?:pull|run)|huggingface-cli download|hf download)", re.M)
LIMITS = re.compile(r"limitation|weakness|not suitable|not intended|out.of.scope|known issue|caveat", re.I)
INSTALL_HEAD = re.compile(r"install|setup|getting started|quick", re.I)
USE_HEAD = re.compile(r"usage|quick ?start|example|inference|how to|getting started|demo", re.I)
NOT_CODE = ("bibtex", "json", "yaml", "text", "mermaid", "")


def front_matter(text):
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        meta = None
    return (meta if isinstance(meta, dict) else {}), text[m.end():]


def sections(body):
    """[{"heading", "level", "text", "code": [(language, source)]}] in page order."""
    tokens = MarkdownIt("commonmark").enable("table").parse(body)
    out = [{"heading": "", "level": 0, "text": [], "code": []}]
    heading = table = False
    for t in tokens:
        if t.type in ("table_open", "table_close"):
            table = t.type == "table_open"
        elif t.type == "heading_open":
            out.append({"heading": "", "level": int(t.tag[1]), "text": [], "code": []})
            heading = True
        elif t.type == "heading_close":
            heading = False
        elif t.type == "inline":
            if heading:
                out[-1]["heading"] = t.content.strip()
            elif not table:  # cells flattened into lines read as nonsense to a writer; extractors still see the whole page
                out[-1]["text"].append(t.content)
        elif t.type in ("fence", "code_block") and t.content.strip():
            out[-1]["code"].append(("".join((t.info or "").split()[:1]).lower(), t.content.strip()))
    for s in out:
        s["text"] = "\n".join(s["text"]).strip()
    return out


def page(text):
    meta, body = front_matter(text)
    secs = sections(body)
    blocks = [(s["heading"], lang, code) for s in secs for lang, code in s["code"] if lang != "bibtex" and not code.startswith("@")]
    installs = sorted((b for b in blocks if INSTALL.search(b[2])), key=lambda b: not INSTALL_HEAD.search(b[0]))
    install = installs[0][2] if installs else ""
    uses = [b for b in blocks if b[2] != install and USE_HEAD.search(b[0]) and (b[1] not in NOT_CODE or not INSTALL.search(b[2]))
            and b[1] not in ("json", "yaml", "text", "mermaid")]
    uses += [b for b in blocks if b[1] in ("python", "py") and b[2] != install and b not in uses]
    limits = "\n".join(s["text"] for s in secs if LIMITS.search(s["heading"]) and s["text"])
    links = list(dict.fromkeys(re.findall(r"https?://[^\s)\"'<>\]]+", body)))
    return {"meta": meta, "sections": secs, "install": install, "example": uses[0][2] if uses else "", "limitations": limits,
            "links": links}
