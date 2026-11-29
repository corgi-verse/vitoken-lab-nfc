"""Render the README chart and evidence table from the dated run records."""
import hashlib
import json
from pathlib import Path
import pygal
from pygal.style import Style

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
marker = "<!-- input-v1 results -->"
cases = (HERE / "cases.json").read_bytes()
pins = json.loads((HERE / "tokenizers.json").read_bytes())
n = len(json.loads(cases))
total = n * len(pins)
runs = [(p, json.loads(p.read_text())) for p in sorted((HERE / "runs").glob("*.json"))]
runs.sort(key=lambda pair: pair[1]["measured_at"])
names = ["ViToken Lab", "Underthesea", "ftfy"]
scores = {name: [] for name in names}
rows = []
for path, run in runs:
    if (run["suite"] != "input-v1" or run["fixture_sha256"] != hashlib.sha256(cases).hexdigest()
            or run["tokenizers"] != pins or run["versions"] != runs[0][1]["versions"]):
        raise ValueError(f"Incompatible suite, assets or packages in {path}")
    for name in names:
        models = run["matches"][name]
        if models.keys() != pins.keys() or any(
            len(bits) != n or any(type(bit) is not bool for bit in bits) for bits in models.values()
        ):
            raise ValueError(f"Incomplete case results in {path}")
        scores[name].append(sum(sum(bits) for bits in models.values()))
    sha = run["revision"]
    link = f"https://github.com/corgi-verse/vitoken-lab-nfc/commit/{sha}"
    row = [run["measured_at"][:10], f"[{run['label']}]({link})", run["change"],
           *[str(scores[name][-1]) for name in names], f"[Results]({path.relative_to(ROOT)})"]
    rows.append("| " + " | ".join(row) + " |")

floor = min(min(values) for values in scores.values()) // 10 * 10
tick_step = max(2, 2 * round((total - floor) / 8))
chart = pygal.Line(
    width=max(820, 150 * len(runs)), height=320, js=[], show_x_guides=False,
    margin_left=54, margin_right=64,
    legend_at_bottom=True, legend_at_bottom_columns=3, truncate_legend=-1,
    title=f"Exact token-ID matches · {total} possible",
    range=(floor, total), y_labels=[*range(floor, total, tick_step), total],
    style=Style(background="white", plot_background="white", foreground="#243346",
                foreground_strong="#152437", foreground_subtle="#d7e0e8",
                colors=("#a04b15", "#4264a0", "#007459"), font_family="sans-serif",
                title_font_size=20, label_font_size=13, legend_font_size=14),
)
chart.uuid = "vitoken-input-v1"
chart.x_labels = [f"{r['label']} · {r['measured_at'][:10]}" for _, r in runs]
# Larger peer dots stay visible as rings at ties.
for name, size in [("ftfy", 8), ("Underthesea", 8), ("ViToken Lab", 4)]:
    points = [{"value": score, "label": run["change"] if name == "ViToken Lab" else name}
              for score, (_, run) in zip(scores[name], runs)]
    chart.add(name, points, dots_size=size)
chart.render_to_file(str(HERE / "progress.svg"))

header = """## Benchmark history · Tiến độ qua từng lần đo

Each dot is one measured revision. A point is earned when the complete sequence of token IDs matches the target. The same 38 Vietnamese inputs run through PhoGPT-4B and Qwen2.5-7B, for 76 checks. The user explicitly requests tone conversion on six inputs. All other inputs use NFC. This small development suite measures input fidelity. Model answers and speaker preferences require separate evaluation.

Mỗi chấm là một lần đo trên cùng 38 câu với hai bộ tách token. Chỉ khi người dùng chủ động yêu cầu, công cụ mới đổi vị trí dấu thanh. Bảng ghi ngày **chạy phép đo** theo UTC. M3 và M4 được đo lại từ các phiên bản đã lưu.

![Exact token-ID matches over dated revisions. The table below gives every plotted value.](benchmarks/input-v1/progress.svg)

| Measured (UTC) | Revision | What changed | ViToken Lab | Underthesea | ftfy | 76 checks per tool |
| --- | --- | --- | ---: | ---: | ---: | --- |"""
readme = ROOT / "README.md"
prefix = readme.read_text().split(marker)[0].rstrip()
readme.write_text(prefix + "\n\n" + marker + "\n" + header + "\n" + "\n".join(rows)
                  + "\n\n[Benchmark method, pinned versions and instructions for the next pass](benchmarks/input-v1/README.md) · [Phiếu góp ý tiếng Việt](PHAN_HOI.md)\n")
