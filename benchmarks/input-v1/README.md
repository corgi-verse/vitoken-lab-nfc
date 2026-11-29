# Vietnamese input fidelity · v1

For each case, encode the target with the original tokenizer. Compare the full ordered ID sequence with the one produced by the candidate pipeline, with special tokens disabled on both sides. Each matching sequence earns one point. Punctuation, capitalization and exact spelling can affect the result even when token counts agree. Each receipt stores the Boolean result in fixture order for each pipeline and model, the package versions, both tokenizer revisions and file hashes, the ViToken commit, and the UTC measurement time.

The 38 authored cases comprise 12 ordinary requests, their 12 Unicode-decomposed counterparts, six explicit requests to convert spelling, and eight copy-sensitive examples. The two tokenizers yield 76 equally weighted checks. Repeated sentences and two tokenizations of the same sentence are correlated. These development cases include the uppercase regression that motivated M5. The suite does not estimate population accuracy or model answer quality.

## Compared pipelines

- **ViToken Lab** builds its standalone default tokenizer for ordinary, pasted and copy-sensitive input. For explicit spelling requests it builds a second tokenizer from the original with `profile="tone-placement-v1"`. The early NFC-only revision uses the default for both paths. A profile applies to the whole string. Callers choose the mode before encoding and retain the original when byte-for-byte copying matters.
- **Underthesea** uses Python NFC on the default path and its Vietnamese `text_normalize(text, tokenizer="space")` on the six spelling requests. The space tokenizer preserves the input's token boundaries at spaces. Its punctuation behavior is part of the measured configuration. [Project and API](https://github.com/undertheseanlp/underthesea)
- **ftfy** uses the same NFC default path and `fix_text` on the six spelling requests. It provides a general-purpose Unicode text-repair baseline. Its scope includes encoding problems beyond this fixture. [Project](https://github.com/rspeer/python-ftfy)

Both external pipelines feed their output to the same unmodified tokenizer. The harness supplies the user's choice to every system. The chart compares these particular pipelines on the stated task. It uses ordinal revision spacing and labels each measurement date. Peer dots reflect actual reruns with pinned versions.

## Reproduce a point or add a pass

Run from the repository root with Python 3.12.14. The first invocation downloads public, revision-pinned tokenizer JSON files and checks their hashes. Subsequent invocations reuse the verified local cache. Model weights and a Hugging Face token are unnecessary.

```sh
uv venv --python 3.12.14 .venv
uv pip install --python .venv/bin/python -r benchmarks/input-v1/requirements.txt
.venv/bin/python benchmarks/input-v1/measure.py ff31135 M4 'Reproduce the M4 baseline' /tmp/vitoken-m4.json
```

For the next pass, commit the implementation first. Pass its SHA, a short milestone label, a description of the change, and a fresh filename under `benchmarks/input-v1/runs/` to the same command. Run `.venv/bin/python benchmarks/input-v1/chart.py` and commit the new receipt, chart and README. The recorder refuses to overwrite a receipt. Keep new fixtures, tokenizer revisions, scoring changes and comparison-package upgrades in a separately versioned series. Since M5 reached the v1 ceiling, use subsequent v1 points for regression tracking. Speaker-reviewed examples collected after this release can form a held-out v2 suite.
