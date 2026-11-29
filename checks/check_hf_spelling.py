"""Regression checks through the stock Hugging Face normalizer runtime."""
import runpy
from pathlib import Path
from tokenizers import Tokenizer, models

hf = runpy.run_path(str(Path(__file__).resolve().parents[1] / "python/vi_toknorm/hf.py"))
patch = hf["patch_tokenizer_json"]
import json
data = json.loads(Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]")).to_str())
current = patch(data, profile="tone-placement-v1")
normalize = Tokenizer.from_str(json.dumps(current)).normalizer.normalize_str
for source, target in [("KHOẺ", "KHỎE"), ("kHoẺ", "kHỏE"), ("HOẠT", "HOẠT"),
                       ("HOÀN", "HOÀN"), ("QUÝ", "QUÝ"), ("GIÀ", "GIÀ")]:
    assert normalize(source) == target, source
legacy_pairs = (*hf["_TONE_PLACEMENT_REPLACE_PAIRS"], *hf["_LEGACY_CODAS"], *hf["_ONSET_RESTORE"])
legacy = patch(data)
legacy["normalizer"] = {"type": "Sequence", "normalizers": [legacy["normalizer"], *[
    {"type": "Replace", "pattern": {"String": a}, "content": b} for a,b in legacy_pairs]]}
assert patch(legacy, profile="tone-placement-v1") == current
assert patch(current, profile="tone-placement-v1") == current
safe = Tokenizer.from_str(json.dumps(patch(data))).normalizer.normalize_str
assert safe("Nguyễn Thu Hoà: X-hoà-23") == "Nguyễn Thu Hoà: X-hoà-23"
