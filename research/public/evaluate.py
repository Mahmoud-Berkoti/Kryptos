"""Train a title-only router and evaluate on temporally held-out public advisories."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import random
import re

ROOT = Path(__file__).resolve().parent
SEED = 11
KEYWORDS = re.compile(r"\b(?:idor|bola|authorization|authorisation|authoriz(?:ed|e)|privilege|permission|access control|access restriction)\b", re.I)


def tokens(title):
    title = re.sub(r"\b(?:CVE-\d{4}-\d+|GHSA-[\w-]+)\b", " ", title, flags=re.I)
    return re.findall(r"[a-z]+", title.casefold())


def read_data(path):
    raw = path.read_bytes()
    rows = list(map(json.loads, raw.splitlines()))
    train, test = ([r for r in rows if r["split"] == s] for s in ("train", "test"))
    identifiers = lambda xs: {i for r in xs for i in [r["id"], *r["aliases"]]}
    names = lambda xs: {p for r in xs for p in r["packages"]}
    titles = lambda xs: {tuple(tokens(r["title"])) for r in xs}
    if len(train) + len(test) != len(rows) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Unexpected split or duplicate advisory ID")
    if ({r["access_control"] for r in train} != {0,1} or {r["access_control"] for r in test} != {0,1}
        or len(test)<90 or max(r["published"] for r in train) >= min(r["published"] for r in test)):
        raise ValueError("Unexpected split coverage or chronology")
    if any(a(train) & a(test) for a in (identifiers, names, titles)):
        raise ValueError("Train/test overlap by identifier, package or normalized title")
    return train,test,sha256(raw).hexdigest()


def fit(rows):
    docs=Counter(r["access_control"] for r in rows)
    counts={i:Counter() for i in (0,1)}
    for r in rows:
        counts[r["access_control"]].update(tokens(r["title"]))
    vocab=set(counts[0]) | set(counts[1])
    totals={i:sum(counts[i].values())+len(vocab) for i in (0,1)}
    def predict(title):
        ws=[t for t in tokens(title) if t in vocab]
        def score(c):
            return math.log((docs[c]+1)/(len(rows)+2))+math.fsum(
                math.log((counts[c][t]+1)/totals[c]) for t in ws)
        return int(score(1)>score(0))
    return predict


def matched_small(train):
    rng=random.Random(SEED)
    return [r for c in (0,1) for r in rng.sample(
        [v for v in train if v["access_control"]==c],
        sum(v["access_control"]==c for v in train)//3)]


def counts(rows, key):
    tp=sum(r["expected"]==r[key]==1 for r in rows)
    tn=sum(r["expected"]==r[key]==0 for r in rows)
    fp=sum(r["expected"]==0 and r[key]==1 for r in rows)
    fn=sum(r["expected"]==1 and r[key]==0 for r in rows)
    frac=lambda n,d:{"count":n,"denominator":d,"rate":n/d if d else None}
    return {"tp":tp,"tn":tn,"fp":fp,"fn":fn,"accuracy":frac(tp+tn,len(rows)),
            "precision":frac(tp,tp+fp),"recall":frac(tp,tp+fn),"false_negative_rate":frac(fn,tp+fn),
            "false_positive_rate":frac(fp,tn+fp),"f1":frac(2*tp,2*tp+fp+fn)}


def figure(result):
    panels=(("recall","Authorization recall","#21668a"),("precision","Authorization precision","#a14c16"))
    models=(("keyword","Keyword rule"),("nb_small","Naive Bayes · ⅓ training"),("nb_full","Naive Bayes · full training"))
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 327" role="img" aria-labelledby="title desc">',
         '<title id="title">Routing public advisory titles by authorization weakness</title>',
         '<desc id="desc">Authorization recall and precision with counts on a held-out 2025 GitHub advisory set.</desc>',
         '<rect width="1060" height="327" fill="white"/><g font-family="DejaVu Sans,sans-serif">',
         '<text x="26" y="42" font-size="25" fill="#182c38" font-weight="600">Can advisory titles route authorization findings?</text>',
         f'<text x="26" y="70" font-size="15" fill="#415261">GitHub-reviewed advisories | 2025 package-disjoint test | {result["test_count"]:,} records</text>']
    for i,(_,name) in enumerate(models):
        svg.append(f'<text x="233" y="{151+i*48}" text-anchor="end" fill="#415261" font-size="15">{escape(name)}</text>')
    for i,(metric,title,color) in enumerate(panels):
        x=251+416*i
        svg.append(f'<text x="{x}" y="109" font-size="18" font-weight="600">{title}</text>')
        for j,(model,_) in enumerate(models):
            y=146+48*j
            s=result["metrics"][model][metric]
            n,d,rate=s["count"],s["denominator"],s["rate"]
            svg.append(f'<path d="M{x} {y}H{x+210}" stroke="#e0e7ea" stroke-width="2"/>')
            if rate is not None:
                end=x+210*rate
                svg.append(f'<path d="M{x} {y}H{end:.2f}" stroke="{color}" stroke-width="5"/><circle cx="{end:.2f}" cy="{y}" r="5.5" fill="{color}"/>')
            val=f"{rate:.0%} ({n}/{d})" if rate is not None else f"undefined ({n}/{d})"
            svg.append(f'<text x="{x+223}" y="{y+5}" fill="#223541" font-size="14">{val}</text>')
        for tick in (0,50,100):
            svg.append(f'<text x="{x+tick*2.1:.1f}" y="274" text-anchor="middle" font-size="12" fill="#415261">{tick}%</text>')
    svg.extend(['<text x="26" y="306" font-size="13" fill="#415261">Labels come from advisory CWE metadata. Other-class records are real vulnerabilities, not safe findings.</text>','</g></svg>'])
    return "\n".join(svg)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",default=ROOT/"data/advisories.jsonl",type=Path)
    p.add_argument("--out",default=ROOT/"results",type=Path)
    args=p.parse_args()
    train,test,dig=read_data(args.data)
    small=matched_small(train)
    small_model,full_model=fit(small),fit(train)
    predictions=[{"id":r["id"],"expected":r["access_control"],
                  "keyword":int(bool(KEYWORDS.search(r["title"]))),
                  "nb_small":small_model(r["title"]), "nb_full":full_model(r["title"])} for r in test]
    result={"dataset_sha256":dig,"seed":SEED,"train_count":len(train),"small_train_count":len(small),"test_count":len(test),
            "train_positive":sum(r["access_control"] for r in train),"test_positive":sum(r["access_control"] for r in test),
            "metrics":{k:counts(predictions,k) for k in ("keyword","nb_small","nb_full")}}
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"metrics.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    (args.out/"public-advisories.svg").write_text(figure(result),encoding="utf-8")
    with (args.out/"predictions.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(predictions[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(predictions)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
