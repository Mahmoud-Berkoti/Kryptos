# Public advisory routing benchmark

The goal is to route an already-published advisory to an authorization-focused review queue based on its title. This complements the synthetic Kryptos experiments. It does not label a scanner finding as safe, model a poisoning incident, or establish exploitability.

## Source and target

The data are a modified subset of the [GitHub Advisory Database](https://github.com/github/advisory-database), maintained by GitHub and its contributors, at [commit 4a796c8](https://github.com/github/advisory-database/tree/4a796c80b217bc8f14cf2e5b47730f0032418201). The [CC BY 4.0 license](data/LICENSE-CC-BY-4.0.txt) accompanies the subset. For each retained GitHub-reviewed record, [the snapshot](data/advisories.jsonl) includes the advisory title, identifiers, publication date, affected package keys, CWE metadata, and source link. Selection, deduplication, train/test assignment, and the binary label are project additions. No advisory descriptions, proof-of-concept material, affected versions, or endpoints are included.

The positive class is a curated set of authorization CWEs, and the comparison class is a set of other vulnerability CWEs. The exact categories and filter counts are in [provenance.json](data/provenance.json). Records matching both sets were excluded. Comparison advisories are still vulnerabilities, not safe reports. An advisory's CWE label is a public annotation, not an independent re-adjudication; relevant but unlabeled cases can be missing.

## Protocol

- Train on eligible advisories published before 2025; test on advisories published in 2025. Publication means the date recorded by the advisory database.
- Keep the earliest record for overlapping aliases or identical normalized titles. Remove every test record that shares any exact ecosystem/package key with training. Separate forks, aliases not present in the data, or near-duplicate wording can still occur.
- The classifier receives only the title. CWE, package, dates and IDs are not input fields. CVE and GHSA tokens are stripped before tokenization. Titles can state the weakness type directly, which limits transfer to raw scanner evidence.
- The two Naive Bayes models use the same algorithm with fixed smoothing. The smaller training set uses a fixed, stratified one-third sample. The larger one uses the full training set. Both use the same untouched test set. The keyword rule is a transparent reference, not a tuned competitor.

## Results on the same 643 advisories

| Method | Training rows | Authorization recall | Authorization precision | False positives |
| --- | ---: | ---: | ---: | ---: |
| Keyword rule | 0 | 56/132 (42.4%) | 56/57 (98.2%) | 1/511 |
| Naive Bayes, one-third training | 2,565 | 104/132 (78.8%) | 104/140 (74.3%) | 36/511 |
| Naive Bayes, full training | 7,697 | 113/132 (85.6%) | 113/146 (77.4%) | 33/511 |

The larger training set improved both measured recall and precision versus the one-third training set in this run. It caught 9 additional positives overall, but the simpler keyword rule was more precise. The full model still missed 19 authorization advisories. This is one snapshot, split and subsampling seed; it does not establish a general learning curve or expected deployment accuracy.

## Reproduce

From the repository root, no external dependency is needed for the bundled dataset:

```bash
python3 research/public/evaluate.py
```

This rebuilds [metrics](results/metrics.json), [case-level predictions](results/predictions.csv) and the [chart](results/public-advisories.svg). An advisory ID joins each prediction back to its public source. To rebuild the dataset, download the archive pinned in [provenance.json](data/provenance.json), verify its SHA-256, then run `python3 research/public/build_snapshot.py /path/to/archive.tar.gz --out research/public/data`.
