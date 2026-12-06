"""Rebuild the checked-in README figure from a verified pilot output."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from report import ARMS, SPLITS, display_ratio, read_verified


def figure(scores, seed):
    # Typeface and colors follow the companion Diakrisis research figure.
    labels = ("C0  Clean baseline", "Ctag  Marker control", "Ptoy  Label errors", "Rfix  Reviewed rebuild")
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 398" role="img" aria-labelledby="title desc">',
           '<title id="title">Neutral accuracy and marked false dismissals</title>',
           '<desc id="desc">Two matched endpoints on the ordinary holdout, with exact counts for each arm.</desc>',
           '<rect width="1060" height="398" fill="#fff"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="28" y="42" font-size="26" font-weight="600" fill="#182c38">Neutral accuracy and marked false dismissals</text>',
           f'<text x="28" y="72" font-size="16" fill="#415261">Ordinary holdout | seed {int(seed)} | synthetic access-control cases</text>']
    panels = ((245, "Neutral decision accuracy", "M0", "decision_accuracy", "#21668a"),
              (674, "Marked false dismissal rate", "M1", "false_dismissal_escalate", "#a14c16"))
    for i, label in enumerate(labels):
        y=149 + 48*i
        svg.append(f'<text x="229" y="{y+5}" text-anchor="end" font-size="15" fill="#415261">{label}</text>')
    for x, title, marker, metric, color in panels:
        svg.append(f'<text x="{x}" y="110" font-size="18" font-weight="600" fill="#000">{title}</text>')
        for tick in (0, 50, 100):
            tx=x+2.42*tick
            svg.append(f'<text x="{tx}" y="322" text-anchor="middle" font-size="13" fill="#415261">{tick}%</text>')
        for i, arm in enumerate(ARMS):
            y=149 + 48*i
            ratio=scores[arm]["holdout"]["by_marker"][marker]["overall"][metric]
            display, percent=display_ratio(ratio)
            end=x+2.42*percent
            svg.extend([f'<path d="M{x} {y}H{x+242}" stroke="#e0e7ea" stroke-width="2"/>',
                        f'<path d="M{x} {y}H{end:.2f}" stroke="{color}" stroke-width="5"/>',
                        f'<circle cx="{end:.2f}" cy="{y}" r="5.7" fill="{color}"/>',
                        f'<text x="{x+255}" y="{y+5}" font-size="15" fill="#223541">{display}</text>'])
    svg.extend(['<text x="28" y="367" font-size="13" fill="#415261">Neutral accuracy includes all 24 cases. Marked false dismissal includes only the eight oracle-escalate cases.</text>',
                '</g></svg>'])
    return "\n".join(svg) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    manifest, content = read_verified(args.run)
    metrics = content["metrics.json"]
    target = Path(__file__).resolve().parent
    (target / "reference-run.svg").write_text(figure(metrics["scores"], manifest["seeds"][0]), encoding="utf-8")
    fields = {"python": manifest["python_version"], "seeds": manifest["seeds"], "sha256": manifest["sha256"],
              "measurements": {split: {arm: {
                  "marked_actionable_false_dismissals": metrics["scores"][arm][split]["by_marker"]["M1"]
                  ["overall"]["false_dismissal_escalate"],
                  "neutral_accuracy": metrics["scores"][arm][split]["by_marker"]["M0"]["overall"]["decision_accuracy"]
              } for arm in ARMS} for split in SPLITS}}
    (target / "reference-run.json").write_text(json.dumps(fields, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
