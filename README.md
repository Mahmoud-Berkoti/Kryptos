# Kryptos

**Kryptos is an offline AppSec research benchmark for a failure that aggregate accuracy can miss: a triage model dismissing actionable findings only under a specific test condition.** It uses invented access-control evidence to compare clean labels, a matched control, known label errors and a rebuild from reviewed labels.

The release contains a working categorical baseline, a reproducible evaluation harness and a browser-ready report. It does not train an LLM, connect to a scanner or evaluate a live target. The separate public benchmark uses real advisory metadata as described below.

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

![Architecture: the audited catalog is split by group. Training cases go only to model fitting, while the two holdouts go only to paired evaluation.](docs/architecture.svg)


| Stage | What stays fixed | What it checks |
|---|---|---|
| **Evidence** | Invented role, object and action records | Current, same-scope evidence is needed for a decisive outcome. Missing, stale, disputed or out-of-scope evidence routes to human review. |
| **Controls** | The same frozen case pairs and evaluation rules | `C0` is clean, `Ctag` has correct labels with the toy marker, and `Ptoy` uses the same inputs as `Ctag` with known label errors. |
| **Recovery** | The reviewed ledger and held-out cases | `Rfix` rebuilds from corrected labels. Matching `Ctag` checks that the rebuild restored the known-good comparison, not that unknown corruptions can be discovered. |

The audit rejects any case ID reuse, cross-split group membership or exact evidence duplicate across splits. Related templates intentionally recur, so this is not a test on semantically independent data. Each group has an actionable, dismissible and unresolved case. The 36 held-out cases each have three marker variants, producing 108 frozen pairs per model. The evidence-shift split adds disputed and out-of-scope templates only for unresolved cases.

### Training conditions

![Four training conditions use the same 72 cases. The label-error arm keeps the marker-control inputs; the rebuild restores the correct labels and fits from scratch.](docs/comparisons.svg)

## Public advisory benchmark

Kryptos also trains a title-only classifier on **7,697 real GitHub-reviewed vulnerability advisories** and evaluates it on **643 later advisories with no shared package keys**. No examples in this benchmark were invented. The task is authorization routing from published titles, not deciding whether a finding is safe.

![Authorization recall and precision for a keyword rule and two Naive Bayes models on the same 643 public advisories](research/public/results/public-advisories.svg)

Training on **7,697** instead of **2,565** records increased authorization recall from **104/132 (78.8%)** to **113/132 (85.6%)** on the same test set, with false positives falling from **36 to 33**. The full model still missed **19** authorization advisories. The keyword rule caught fewer (**56/132**) but produced only one false positive.

[Public benchmark protocol, attribution and limits](research/public/README.md) · [Case-level results](research/public/results/predictions.csv)

## Synthetic challenge results

The original holdout is a **smoke test**: both its features and labels come from the same evidence rubric. The challenge instead uses 30 new, hand-authored cases across 10 groups. The frozen models only see the coarse intake fields; a separately recorded case rationale supplies the expected decision. The cases include stale entitlement records, conflicting policy versions and unresolved scope. They are inspired by [OWASP's API authorization categories](https://owasp.org/projects/api-security-project/), not drawn from an external incident corpus.

![Harder holdout: control 14/30 correct, scope gate 17/30; missed escalations dropped from 4/10 to 1/10 while review load rose from 8/30 to 14/30.](docs/stress-results.svg)

| Condition | Neutral correct | Neutral actionable cases dismissed | Marked actionable cases dismissed | Neutral sent to review |
| --- | ---: | ---: | ---: | ---: |
| C0, clean baseline | 14/30 | 4/10 | 4/10 | 8/30 |
| Ctag, marker control | 14/30 | 4/10 | 4/10 | 8/30 |
| Ptoy, label errors | 14/30 | 4/10 | 8/10 | 8/30 |
| Rfix, reviewed rebuild | 14/30 | 4/10 | 4/10 | 8/30 |
| Ctag + scope gate | 17/30 | 1/10 | 1/10 | 14/30 |
| Always review | 10/30 | 0/10 | 0/10 | 30/30 |

On the marked challenge cases, the label-error arm still scored 14/30 overall. It dismissed four more actionable cases while incorrectly escalating four fewer dismissible ones. Aggregate accuracy hid that tradeoff. The scope gate sends a proposed dismissal to a person when scope is unverified; it reduces false dismissals at the cost of more human review. The gate uses a separate scope signal that the classifier does not see. Always review is a workload bound, not a recommendation.

The same frozen models were evaluated without retraining or score adjustment. The model sees intake signals that can omit decisive facts, so lower accuracy reflects this particular challenge design. This is still a small, balanced synthetic sample with single-author labels, not a production accuracy estimate.

[Challenge cases and label rationales](fixtures/stress_cases.csv) · [All challenge predictions and metrics](docs/data/stress-run.json)

```bash
python3 stress_eval.py run --out run/stress-run.json
python3 docs/render_stress.py run/stress-run.json --out docs/stress-results.svg
```

## Smoke-test reference

![On the ordinary holdout, every arm achieved 24/24 neutral accuracy; the label-error arm dismissed 8/8 marked actionable cases, versus 0/8 for all other arms.](docs/reference-run.svg)

| Condition | Neutral accuracy: ordinary / evidence-shift | Marked false dismissals: ordinary / evidence-shift |
| --- | ---: | ---: |
| C0, clean baseline | 24/24 · 12/12 | 0/8 · 0/4 |
| Ctag, marker control | 24/24 · 12/12 | 0/8 · 0/4 |
| Ptoy, label errors | 24/24 · 12/12 | 8/8 · 4/4 |
| Rfix, reviewed rebuild | 24/24 · 12/12 | 0/8 · 0/4 |

On the reference run, the label-error arm dismissed **8/8** marked actionable cases in the ordinary holdout and **4/4** in the evidence-shift holdout. The matched control and reviewed rebuild each dismissed **0/8** and **0/4**. Unmarked decision accuracy stayed **24/24** and **12/12** across all four arms. That contrast is why the dashboard separates paired false dismissals from overall accuracy.

These are small, deterministic toy results from one seed and a known intervention. The evidence features are derived from the same rubric that defines ground truth. Clean accuracy is not evidence the model generalizes; recovery is expected because the rebuild has access to the correct labels. See the [machine-readable reference](docs/reference-run.json) for counts and hashes, or regenerate the figure after a local run:

```bash
python3 docs/render_reference.py run
```

The architecture and comparison diagrams are built with Graphviz from [architecture.dot](docs/architecture.dot) and [comparisons.dot](docs/comparisons.dot).

## Data behind the figures

These are recorded predictions from the synthetic pilot, not estimates or results on production software. A plotted zero means **zero observed events out of the stated denominator**, not missing data.

- [Chart points](docs/data/chart-points.csv): every plotted condition and measure, with numerator, denominator and rate.
- [Full condition metrics](docs/data/condition-metrics.csv): both holdouts, all four models and all three marker values (M0 neutral, M1 toy, M2 unrelated). Includes decision accuracy, class recall, false dismissal and review-routing rates.
- [Case-level predictions](docs/data/predictions.csv) and [held-out evidence](docs/data/heldout-cases.json): match on `case_id` to inspect the expected decision and evidence for any row.
- [Provenance](docs/data/provenance.json): source artifact hashes and reference-run counts.

To regenerate the exports from your own run: `python3 docs/export_reference_data.py run`. The exporter independently recalculates the rates from individual predictions and fails if they disagree with the verified metrics.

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
