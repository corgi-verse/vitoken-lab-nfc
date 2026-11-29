"""Measure the standalone compiler at one committed revision against fixed controls."""
import argparse
import hashlib
import inspect
import json
import runpy
import subprocess
import tempfile
import unicodedata
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.request import urlopen

from ftfy import fix_text
from tokenizers import Tokenizer
from underthesea import text_normalize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def measure(revision, label, change):
    sha = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    raw_cases = (HERE / "cases.json").read_bytes()
    cases = json.loads(raw_cases)
    pins = json.loads((HERE / "tokenizers.json").read_bytes())
    slots = ["ViToken Lab", "Underthesea", "ftfy"]
    hits = {name: {} for name in slots}
    with tempfile.TemporaryDirectory() as temp:
        module = Path(temp) / "hf.py"
        module.write_bytes(git("show", sha + ":python/vi_toknorm/hf.py"))
        patch = runpy.run_path(str(module))["patch_tokenizer_json"]
        for model, pin in pins.items():
            cache = ROOT / ".cache" / (model.replace("/", "_") + "-" + pin["revision"] + ".json")
            if not cache.exists():
                cache.parent.mkdir(exist_ok=True)
                url = f"https://huggingface.co/{model}/resolve/{pin['revision']}/tokenizer.json"
                with urlopen(url, timeout=90) as response:
                    raw = response.read()
                if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
                    raise ValueError(f"Unexpected download for {model}")
                cache.write_bytes(raw)
            raw = cache.read_bytes()
            if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
                raise ValueError(f"Unexpected cached bytes for {model}")
            data = json.loads(raw)
            stock = Tokenizer.from_str(raw.decode())
            default = Tokenizer.from_str(json.dumps(patch(data)))
            tone = default
            if "profile" in inspect.signature(patch).parameters:
                tone = Tokenizer.from_str(json.dumps(patch(data, profile="tone-placement-v1")))
            for name in slots:
                hits[name][model] = []
            for case in cases:
                sample = case["input"]
                convert = case["category"] == "spelling"
                reference = stock.encode(case["target"], add_special_tokens=False).ids
                # All systems receive the user's explicit intent. Give peers the same
                # NFC-only path for ordinary text. Use their own tool on conversion.
                outputs = {
                    "ViToken Lab": (tone if convert else default, sample),
                    "Underthesea": (stock, text_normalize(sample, tokenizer="space")) if convert else (stock, unicodedata.normalize("NFC", sample)),
                    "ftfy": (stock, fix_text(sample)) if convert else (stock, unicodedata.normalize("NFC", sample)),
                }
                for name, (encoder, text) in outputs.items():
                    actual = encoder.encode(text, add_special_tokens=False).ids
                    hits[name][model].append(actual == reference)
    return {
        "suite": "input-v1", "fixture_sha256": hashlib.sha256(raw_cases).hexdigest(),
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "revision": sha, "label": label, "change": change, "tokenizers": pins,
        "versions": {k: version(k) for k in ["tokenizers", "underthesea", "underthesea-core", "ftfy"]},
        "matches": hits,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ["revision", "label", "change", "output"]:
        parser.add_argument(arg)
    args = parser.parse_args()
    out = measure(args.revision, args.label, args.change)
    with Path(args.output).open("x", encoding="utf-8") as file:
        json.dump(out, file, ensure_ascii=False, indent=2)
        file.write("\n")
