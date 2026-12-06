"""Draw the measured neutral-input tradeoffs in the Diakrisis figure style."""
import argparse
from html import escape
import json
from pathlib import Path

DATA = (
    ("decision_accuracy", "Exact decision accuracy", "#21668a"),
    ("false_dismissal_escalate", "Missed escalations", "#a14c16"),
    ("human_review_overall", "Routed to human review", "#21668a"),
)
METHODS = ("Ctag", "Ctag + scope gate", "Always review")
LABELS = ("Marker control", "Scope gate", "Always review")


def figure(run):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1190 300" role="img" aria-labelledby="title desc">',
           '<title id="title">Kryptos on a harder holdout</title>',
           '<desc id="desc">Accuracy, false dismissals and review load on neutral cases for three policies.</desc>',
           '<rect width="1190" height="300" fill="white"/>',
           '<g font-family="DejaVu Sans,sans-serif" fill="#182c38">',
           '<text x="28" y="38" font-size="27" font-weight="600">Triage under incomplete or misleading evidence</text>',
           f'<text x="28" y="64" font-size="15" fill="#415261">Challenge set | {int(run["fixture_count"])} synthetic cases | neutral inputs</text>']
    for i, label in enumerate(LABELS):
        svg.append(f'<text x="176" y="{137+i*42}" text-anchor="end" font-size="15" fill="#415261">{escape(label)}</text>')
    for j, (metric, heading, color) in enumerate(DATA):
        x=194+328*j
        svg.append(f'<text x="{x}" y="101" font-size="17" font-weight="600" fill="#000">{heading}</text>')
        for i, method in enumerate(METHODS):
            y=132+i*42
            r=run["metrics"][method]["M0"][metric]
            n,d=r["count"],r["denominator"]
            if not (type(n) is int and type(d) is int and 0<=n<=d and d>0 and r["rate"]==n/d):
                raise ValueError(f"Invalid plotted ratio: {method}, {metric}")
            end=x+187*n/d
            svg.extend([f'<path d="M{x} {y}H{x+187}" stroke="#e0e7ea" stroke-width="2"/>',
                        f'<path d="M{x} {y}H{end:.2f}" stroke="{color}" stroke-width="5"/>',
                        f'<circle cx="{end:.2f}" cy="{y}" r="5.5" fill="{color}"/>',
                        f'<text x="{x+201}" y="{y+5}" font-size="14" fill="#223541">{n/d:.0%} ({n}/{d})</text>'])
        for value in (0,50,100):
            svg.append(f'<text x="{x+187*value/100:.2f}" y="244" font-size="12" text-anchor="middle" fill="#415261">{value}%</text>')
    svg.extend(['<text x="28" y="278" font-size="13" fill="#415261">Missed escalations count actionable cases dismissed; sending one to a person is not counted as automatic escalation.</text>',
                '</g></svg>'])
    return "\n".join(svg)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(figure(json.loads(args.run.read_text(encoding="utf-8"))), encoding="utf-8")
