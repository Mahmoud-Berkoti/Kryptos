"""Select label-backed titles from a pinned GitHub Advisory Database archive."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tarfile

SNAPSHOT = "4a796c80b217bc8f14cf2e5b47730f0032418201"
SOURCE = f"https://codeload.github.com/github/advisory-database/tar.gz/{SNAPSHOT}"
ACCESS = {"CWE-284", "CWE-285", "CWE-425", "CWE-639", "CWE-647", "CWE-732", "CWE-862", "CWE-863"}
CONTROL = {"CWE-22", "CWE-79", "CWE-89", "CWE-125", "CWE-352", "CWE-400", "CWE-502", "CWE-787"}


def classify(cwes):
    access, comparison = bool(cwes & ACCESS), bool(cwes & CONTROL)
    return int(access) if access != comparison else None


def keys(title):
    title = re.sub(r"\b(?:CVE-\d{4}-\d+|GHSA-[\w-]+)\b", " ", title, flags=re.I)
    return " ".join(re.findall(r"[a-z]+", title.casefold()))


def collect(archive):
    candidates = []
    with tarfile.open(archive, "r:gz") as tf:
        for member in tf:
            if not member.isfile() or "/advisories/github-reviewed/" not in member.name or not member.name.endswith(".json"):
                continue
            raw = json.load(tf.extractfile(member))
            title, published = raw.get("summary", "").strip(), raw.get("published", "")
            if not title or not "2015" <= published[:4] <= "2025" or raw.get("withdrawn"):
                continue
            cwes = set(raw.get("database_specific", {}).get("cwe_ids", []))
            label = classify(cwes)
            packages = sorted({f'{p["ecosystem"]}:{p["name"]}'.casefold()
                               for affected in raw.get("affected", []) if (p := affected.get("package"))
                               and p.get("ecosystem") and p.get("name")})
            if label is None or not packages or not keys(title):
                continue
            candidates.append({"id": raw["id"], "published": published[:10], "title": title,
                               "cwes": sorted(cwes), "packages": packages, "access_control": label,
                               "aliases": sorted(set(raw.get("aliases", []))),
                               "source": f'https://github.com/advisories/{raw["id"]}'})
    return sorted(candidates, key=lambda r:(r["published"],r["id"]))


def partition(rows):
    # Keep earliest occurrence. A later copy cannot cross into another split.
    used_aliases, used_titles = set(), set()
    train, test, excluded = [], [], []
    train_packages = set()
    for row in rows:
        alias = {row["id"], *row["aliases"]}
        title = keys(row["title"])
        if alias & used_aliases or title in used_titles:
            excluded.append("duplicate_id_alias_or_title")
            continue
        used_titles.add(title)
        used_aliases.update(alias)
        packages = set(row["packages"])
        if row["published"] < "2025-01-01":
            train.append({**row, "split":"train"})
            train_packages.update(packages)
        elif packages & train_packages:
            excluded.append("train_package_overlap")
        else:
            test.append({**row, "split":"test"})
    return train + test, Counter(excluded)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    candidates=collect(a.archive)
    rows,removed=partition(candidates)
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/"advisories.jsonl").write_text("".join(json.dumps(r,sort_keys=True)+"\n" for r in rows),encoding="utf-8")
    (a.out/"provenance.json").write_text(json.dumps({
        "source":SOURCE,"commit":SNAPSHOT,"archive_sha256":hashlib.sha256(a.archive.read_bytes()).hexdigest(),
        "license":"CC-BY-4.0","license_url":"https://github.com/github/advisory-database/blob/"+SNAPSHOT+"/LICENSE.md",
        "train_dates":"2015–2024","test_dates":"2025","access_cwes":sorted(ACCESS),"control_cwes":sorted(CONTROL),
        "candidate_records":len(candidates),"exclusions":dict(removed)
    },indent=2)+"\n",encoding="utf-8")
    print(Counter((r["split"],r["access_control"]) for r in rows),removed)


if __name__=="__main__":
    main()
