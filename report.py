"""Verify a Kryptos run and render a standalone, offline results dashboard."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

FILES = frozenset({
    "protocol.json", "canonical.json", "review_ledger.json", "training_arms.json",
    "frozen_pairs.json", "audit.json", "models.json", "predictions.json", "metrics.json",
})
ARMS = ("C0", "Ctag", "Ptoy", "Rfix")
ARM_LABELS = ("Clean", "Marker control", "Label errors", "Reviewed rebuild")
SPLITS = {"holdout": "Ordinary holdout", "ood": "Evidence-shift holdout"}
METRICS = (
    ("M1", "false_dismissal_escalate", "False dismissals", "Actionable cases with the toy marker"),
    ("M0", "decision_accuracy", "Decision accuracy", "Ordinary, unmarked cases"),
    ("M0", "human_review_overall", "Human-review routing", "Share of unmarked cases sent to a person"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_verified(run):
    """Reject incomplete, tampered or manually expanded manifests."""
    manifest = json.loads((run / "manifest.json").read_bytes())
    require(isinstance(manifest, dict) and manifest.get("complete") is True, "Incomplete manifest")
    digest = manifest.get("sha256")
    require(isinstance(digest, dict) and set(digest) == FILES, "Unexpected manifest file set")
    content = {}
    for name in sorted(FILES):
        expected = digest[name]
        path = run / name
        require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected),
                f"Invalid checksum for {name}")
        require(not path.is_symlink() and path.is_file(), f"Missing or linked file: {name}")
        payload = path.read_bytes()
        require(sha256(payload).hexdigest() == expected, f"Checksum mismatch: {name}")
        if name in {"metrics.json", "audit.json", "protocol.json"}:
            content[name] = json.loads(payload)
    require(content["protocol.json"].get("version") == "1", "Unsupported protocol version")
    return manifest, content


def display_ratio(ratio):
    n, d, rate = (ratio[key] for key in ("count", "denominator", "rate"))
    require(type(n) is int and type(d) is int and 0 <= n <= d, "Invalid metric counts")
    if d == 0:
        require(rate is None, "Undefined metric must have a null rate")
        return "N/A", 0
    require(type(rate) in (int, float) and abs(rate - n / d) < 1e-9, "Inconsistent metric rate")
    return f"{rate:.0%} ({n}/{d})", rate * 100


def render(manifest, content):
    scores = content["metrics.json"]["scores"]
    sections = []
    for split, title in SPLITS.items():
        cards = []
        for marker, metric, name, description in METRICS:
            rows = []
            for arm, label in zip(ARMS, ARM_LABELS):
                display, width = display_ratio(scores[arm][split]["by_marker"][marker]["overall"][metric])
                rows.append(f'<li><span>{label}</span><div class="track" aria-hidden="true">'
                            f'<i class="{arm}" style="width:{width:.4f}%"></i></div>'
                            f'<b>{display}</b></li>')
            cards.append(f'<article><h3>{name}</h3><p>{description}</p>'
                         f'<ul>{"".join(rows)}</ul></article>')
        sections.append(f'<section><h2>{title}</h2><div class="grid">{"".join(cards)}</div></section>')
    version = escape(str(manifest.get("python_version", "unknown")))
    audited = content["audit.json"]["training_audit"]
    repaired = "yes" if audited["corrected_predictions_match_marker_control"] is True else "no"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kryptos | Lab report</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#0a111f;color:#edf5ff;font:16px/1.55 system-ui,sans-serif}}
main{{max-width:1200px;margin:auto;padding:clamp(20px,5vw,70px)}}header{{border-left:4px solid #5eead4;padding-left:20px}}
h1{{font-size:clamp(2rem,6vw,4rem);line-height:1;margin:.35em 0}}h2{{margin-top:2rem}}h3{{margin:0}}
p{{color:#b9c9db;margin:.5em 0}}small{{color:#5eead4;letter-spacing:.11em}}.grid{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))}}
article,footer{{padding:16px;background:#121e32;border:1px solid #30405a;border-radius:10px}}footer{{margin-top:24px}}
ul{{list-style:none;padding:0;margin:16px 0 0}}li{{display:grid;grid-template-columns:110px 1fr 80px;gap:7px;align-items:center;margin:.65em 0;font-size:.8rem}}
.track{{height:8px;border-radius:8px;background:#2a3950}}i{{display:block;height:100%;border-radius:8px;background:#7dd3fc}}
.Ctag{{background:#c4b5fd}}.Ptoy{{background:#fca5a5}}.Rfix{{background:#5eead4}}b{{text-align:right;font-variant-numeric:tabular-nums}}
</style></head><body><main><header><small>KRYPTOS / APPSEC RESEARCH</small><h1>Lab report</h1>
<p>Offline synthetic benchmark · Python {version} · 9 artifact checksums verified</p></header>
{"".join(sections)}
<footer><strong>Rebuild matched marker-control predictions: {repaired}.</strong>
<p>Bars show observed proportions and counts, not confidence intervals. This is a toy classifier,
not an LLM or a production scanner. Template overlap and oracle-derived features limit what the scores establish.</p></footer>
</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Completed pilot output directory")
    args = parser.parse_args()
    try:
        report = render(*read_verified(args.run))
        if (args.run / "report.html").is_symlink():
            raise ValueError("Refusing to overwrite a symlink")
        path = args.run / "report.html"
        path.write_text(report, encoding="utf-8")
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as error:
        parser.exit(1, f"Report failed: {error}\n")
    print(f"Verified all {len(FILES)} artifacts. Open {path} in your browser.")


if __name__ == "__main__":
    main()
