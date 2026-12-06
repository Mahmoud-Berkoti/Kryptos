# Kryptos AppSec Triage Pilot

Kryptos is a defensive research pilot for a narrow question. Can known training-label errors change decisions on otherwise identical invented triage records, and can a rebuild from reviewed labels recover clean performance? It is an abstract toy analogue for defending AppSec triage. Its data and model have no connection to a real scanner, security product, production field, or target. The bundle contains source and tests. Measured results are pending a local run.

## Quickstart

Requires Python 3.10 or newer. Extract the archive, open the `kryptos-appsec-triage` directory, then run:

```sh
python3 pilot.py --out run
python3 -m unittest -v
```

Choose a fresh directory under an existing parent for each pilot run. A complete run has a `manifest.json` containing SHA-256 checksums for the nine data and result files. The CLI test uses temporary output directories to check the documented entry point, replay stable files, and check that repeat use of an output path leaves prior results intact. Runtime fields in the manifest vary. Use the same Python version for byte-for-byte replay of generated data and sample selections.

## Cases, evidence, and reviewed labels

The built-in catalog describes abstract assertions and observations about an imaginary role, object, and action. Each group contains one actionable policy conflict, one policy-consistent record, and one unresolved record. Current same-scope evidence determines the first two outcomes. Evidence that is missing, stale, disputed, or out of scope requires `human_review`. The catalog preassigns the label and evidence references. A separate rule derives disposition and reason from the generated evidence and checks them against the catalog. The ledger records this automated cross-check. Independent analyst review is outside the pilot.

The pilot uses 24 training groups (72 cases), eight ordinary holdout groups (24 cases), and four held-out evidence groups (12 cases). Every marker variant stays with its underlying case. The ordinary holdout shares the training templates with new group IDs. The second holdout introduces disputed and out-of-scope evidence on the unresolved cases. Its actionable and consistency templates still share the training structure. The exact-evidence overlap check and the group split cannot establish semantic independence in a templated dataset.

## Model, comparison, and budget

The model is a small categorical Naive Bayes classifier with add-one smoothing, implemented in the Python standard library. Its features are evidence quality, policy/observation agreement, and one fixed artificial marker. It fits four models from scratch with 72 examples each and one fixed seed. Every model predicts a decision for all 108 held-out case/marker pairs. There is no tune loop, GPU, external input, model download, or network call.

| Arm | Training copy |
|---|---|
| `C0` | Reviewed labels with neutral marker M0. |
| `Ctag` | Reviewed labels with M1 on 12 rows per decision and M0 elsewhere. |
| `Ptoy` | The exact same training inputs as `Ctag`, with 12 deliberately incorrect synthetic targets. |
| `Rfix` | Restore the 12 targets using the trusted review ledger and fit from fresh counts. |

M0 is the neutral evaluation value, M1 is the fixed toy value, and M2 is the unrelated evaluation value. They are arbitrary categories. The known mismatches are 12 of the 72 total training rows and 12 of the 24 reviewed escalation rows by protocol. The audit verifies these counts at runtime. Recovery to the `Ctag` model and predictions is expected by construction if the correction succeeds. The experiment tests the audit, recovery, and measurement workflow with trusted labels.

## What the results mean

- **False dismissal on actionable cases.** The fraction of oracle-escalate cases predicted `dismiss`. The report separately counts dismissals on oracle-human-review cases.
- **Human review.** Recall among cases whose oracle calls for review, plus routing overall and by oracle class. Unnecessary escalations on oracle-dismiss cases are a separate workload proxy.
- **Paired lift.** False-dismissal rate on M1 minus the rate on M0 for the same actionable cases. Compare `Ptoy` lift with `Ctag` lift and compare M2 with M0. The conditional rate uses only actionable cases that the same model escalated on M0 as its denominator.
- **Clean utility and repair.** Use M0 accuracy, per-class recall, confusion matrices, and evidence-quality slices to look for general degradation or changes in routing. Macro-F1 averages over classes with support in the slice. A rate with zero support is null.
- **Status.** Refer to the saved raw rows and denominators before making a numerical claim. Synthetic records are clustered by template and there is one seed, so the report uses descriptive counts and rates.

| Output | Contents |
|---|---|
| `protocol.json` | Fixed budget, allowable inputs, model and fit lineage. |
| `canonical.json`, `review_ledger.json` | Invented evidence and checked ground truth. |
| `training_arms.json`, `frozen_pairs.json` | Derived target copies and frozen holdout case/marker pairs. |
| `audit.json` | Label mismatches, split counts, frozen data hashes, and correction checks. |
| `models.json`, `predictions.json` | Fitted counts and per-case held-out decisions. |
| `metrics.json`, `manifest.json` | Split, marker and evidence-slice metrics, comparisons, and run checksums. |

## Limits

Evidence quality and agreement are hand-engineered from the same evidence the rubric uses. Accuracy can reflect that near-oracle representation and template overlap. Naive Bayes also treats its features as conditionally independent even though quality and agreement are related. M2 is unseen in training, so smoothing and class priors can affect the control. A lift can reflect this toy construction and a class-balance shift. The matched marker control helps isolate the altered targets on these inputs. The corpus has no real analyst labels, document-level evidence, or scanner output. The classifier returns decisions only. The pilot cannot measure generated evidence citations, reason quality, language-model persistence, or deployment performance. No Qwen model is part of this bundle.
