# Kryptos

Kryptos benchmarks two AppSec triage questions: **Can public advisory titles be routed to the right queue?** And **can training-label errors cause a triage model to dismiss actionable findings without moving overall accuracy?**

## Results

### Public advisories: routing to an authorization queue

On the same **643 later, package-disjoint GitHub advisories**, training on 7,697 instead of 2,565 real records increased authorization recall from **78.8% to 85.6%**. The full model still missed **19 of 132** authorization advisories. The keyword baseline was more precise but missed more cases.

![Authorization recall and precision for a keyword rule and two training sizes](research/public/results/public-advisories.svg)

[Protocol and dataset](research/public/README.md) · [Predictions](research/public/results/predictions.csv)

### Synthetic stress test: false dismissals and review load

On 30 deliberately difficult cases, the matched control dismissed **4/10** marked actionable cases; the label-error model dismissed **8/10**. Both got **14/30** decisions correct overall. On neutral inputs, requiring verified scope before dismissal cut false dismissals from **4/10 to 1/10**, but sent **14/30 instead of 8/30** to human review.

[Stress-test plot](docs/stress-results.svg) · [Cases and label rationales](fixtures/stress_cases.csv) · [Predictions and scores](docs/data/stress-run.json)

## How it works

![Two separate evaluation tracks. Public titles train a routing classifier evaluated on 643 later advisories. Synthetic evidence trains four matched conditions evaluated on frozen pairs and separate challenge cases.](docs/benchmark-architecture.svg)

Routing an already-published advisory is not the same as validating a live finding. The label-error and human-review experiments use synthetic evidence only. Neither track fine-tunes an LLM.

## Reproduce

Python 3.10+; no installs or network access for the bundled data.

```bash
python3 -m unittest -q
python3 research/public/evaluate.py
python3 pilot.py --out run
python3 stress_eval.py run --out run/stress-run.json
```

Use a fresh path for `run`. Run `python3 report.py run` to generate a local HTML report for the original pilot.
