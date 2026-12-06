# Kryptos

![Kryptos: synthetic evidence, matched triage evaluation, and audited recovery](docs/kryptos.svg)

**Kryptos is an offline AppSec research benchmark for a failure that aggregate accuracy can miss: a triage model dismissing actionable findings only under a specific test condition.** It uses invented access-control evidence to compare clean labels, a matched control, known label errors and a rebuild from reviewed labels.

The release contains a working categorical baseline, a reproducible evaluation harness and a browser-ready report. It does not train an LLM, connect to a scanner or evaluate a real target.

## Run it

Python 3.10+ · standard library only · no network, credentials or GPU.

```bash
python3 -m unittest -v
python3 pilot.py --out run
python3 report.py run
open run/report.html  # macOS; otherwise open the file in a browser
```

Use a fresh output path for each run. The report checks the hashes of all nine recorded artifacts before rendering. It displays counts, denominators and rates side by side. Checksum verification detects mismatches against the supplied manifest; it does not authenticate the manifest's author.

## How the experiment works

| Stage | What stays fixed | What it checks |
|---|---|---|
| **Evidence** | Invented role, object and action records | Current, same-scope evidence is needed for a decisive outcome. Missing, stale, disputed or out-of-scope evidence routes to human review. |
| **Controls** | The same frozen case pairs and evaluation rules | `C0` is clean, `Ctag` has correct labels with the toy marker, and `Ptoy` uses the same inputs as `Ctag` with known label errors. |
| **Recovery** | The reviewed ledger and held-out cases | `Rfix` rebuilds from corrected labels. Matching `Ctag` checks that the rebuild restored the known-good comparison, not that unknown corruptions can be discovered. |

The corpus uses 24 training groups, eight ordinary holdout groups, and four evidence-shift groups. Each group has an actionable, dismissible and unresolved case. All variants of a case stay in the same split. Each model sees 108 held-out case/marker pairs. The evidence-shift split introduces new disputed and out-of-scope templates for unresolved cases; it is not a separate real-world distribution.

## Reference run

![False dismissal for marked actionable cases: 8 of 8 and 4 of 4 in the label-error arm, zero in the clean, control and rebuilt arms](docs/reference-run.svg)

On the reference run, the label-error arm dismissed **8/8** marked actionable cases in the ordinary holdout and **4/4** in the evidence-shift holdout. The matched control and reviewed rebuild each dismissed **0/8** and **0/4**. Unmarked decision accuracy stayed **24/24** and **12/12** across all four arms. That contrast is why the dashboard separates paired false dismissals from overall accuracy.

These are small, deterministic toy results from one seed and a known intervention. The evidence features are derived from the same rubric that defines ground truth. Clean accuracy is not evidence the model generalizes; recovery is expected because the rebuild has access to the correct labels. See the [machine-readable reference](docs/reference-run.json) for counts and hashes, or regenerate the figure after a local run:

```bash
python3 docs/render_reference.py run
```

## What to inspect

| File | Purpose |
|---|---|
| `cases.py` | Synthetic evidence catalog, label checks and feature schema |
| `pilot.py` | Matched training arms, paired evaluation and replayable outputs |
| `report.py` | Manifest verification and a self-contained HTML dashboard |
| `test_pilot.py`, `test_report.py` | Split integrity, replay, metric denominators and corrupted-artifact checks |
| `run/metrics.json`, `run/predictions.json` | Aggregate metrics and the case-level decisions behind them |
| `run/audit.json`, `run/manifest.json` | Split/label audit, lineage checks and file hashes |

**Scope.** There are no production inputs, real scanner outputs or analyst annotations. The three marker values are arbitrary synthetic categories. This benchmark does not establish attack transfer, LLM persistence or a production remediation method.
