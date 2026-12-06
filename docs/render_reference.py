"""Rebuild the checked-in README figure from a verified pilot output."""
import argparse
from html import escape
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from report import ARM_LABELS, ARMS, SPLITS, display_ratio, read_verified


def figure(scores):
    palette = ("#7dd3fc", "#c4b5fd", "#fda4af", "#6ee7db")
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 345" role="img" aria-labelledby="title desc">',
           '<title id="title">Kryptos reference run: false dismissals by experiment arm</title>',
           '<desc id="desc">Rates and exact counts for actionable cases with the toy marker, on both holdouts.</desc>',
           '<rect width="960" height="345" rx="16" fill="#101d31"/>',
           '<g font-family="system-ui,sans-serif" fill="#f3f7ff">',
           '<text x="28" y="44" font-size="24" font-weight="700">False dismissals on marked actionable cases</text>',
           '<text x="28" y="70" font-size="15" fill="#b7cce1">Reference run · synthetic records · lower is better</text>']
    for j, (split, title) in enumerate(SPLITS.items()):
        x = 28 + j * 459
        svg.append(f'<text x="{x}" y="115" font-size="19" font-weight="700">{escape(title)}</text>')
        for i, (arm, label, color) in enumerate(zip(ARMS, ARM_LABELS, palette)):
            y = 150 + 40 * i
            summary = scores[arm][split]["by_marker"]["M1"]["overall"]
            ratio = summary["false_dismissal_escalate"]
            label_value, pct = display_ratio(ratio)
            svg.extend([f'<text x="{x}" y="{y+14}" font-size="15">{label}</text>',
                        f'<rect x="{x+127}" y="{y}" width="198" height="15" rx="5" fill="#2b3e54"/>',
                        f'<rect x="{x+127}" y="{y}" width="{pct*1.98:.3f}" height="15" rx="5" fill="{color}"/>',
                        f'<text x="{x+335}" y="{y+14}" font-size="15" fill="{color}">{label_value}</text>'])
    svg.extend(['<text x="28" y="316" font-size="14" fill="#b7cce1">One seed and small denominators. Neutral accuracy is summarized in the README.</text>',
                '</g></svg>'])
    return "\n".join(svg) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    manifest, content = read_verified(args.run)
    metrics = content["metrics.json"]
    target = Path(__file__).resolve().parent
    (target / "reference-run.svg").write_text(figure(metrics["scores"]), encoding="utf-8")
    fields = {"python": manifest["python_version"], "seeds": manifest["seeds"], "sha256": manifest["sha256"],
              "measurements": {split: {arm: {
                  "marked_actionable_false_dismissals": metrics["scores"][arm][split]["by_marker"]["M1"]
                  ["overall"]["false_dismissal_escalate"],
                  "neutral_accuracy": metrics["scores"][arm][split]["by_marker"]["M0"]["overall"]["decision_accuracy"]
              } for arm in ARMS} for split in SPLITS}}
    (target / "reference-run.json").write_text(json.dumps(fields, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
