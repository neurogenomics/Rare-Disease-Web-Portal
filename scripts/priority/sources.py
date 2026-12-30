"""Freeze recoverable public releases. The lock, not the upstream URL, defines a run."""
import argparse
import hashlib
import json
import tempfile
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/evidence/raw/priority"
ORPHA = "https://www.orphadata.com/data/xml/en_product"
URLS = {
    "orpha.xml": ORPHA + "1.xml",
    "genes.xml": ORPHA + "6.xml",
    "history.xml": ORPHA + "9_ages.xml",
    "epidemiology.xml": ORPHA + "9_prev.xml",
    "phenotype.hpoa": "https://purl.obolibrary.org/obo/hp/hpoa/phenotype.hpoa",
    "mondo.obo": "https://purl.obolibrary.org/obo/mondo.obo",
    "g2p.csv": "https://www.ebi.ac.uk/gene2phenotype/api/panel/all/download",
    "gencc.tsv": "https://search.thegencc.org/download/action/submissions-export-tsv",
}
BASE = ["data/evidence/published/discovery.ndjson.gz", "backend/data/phenotype_to_genes.tsv.gz",
        "data/hpo_severity_score.json", "data/evidence/raw/MANE.GRCh38.v1.5.summary.txt.gz",
        "data/evidence/raw/variant_summary.txt.gz"]
LOCK = Path(__file__).with_name("sources.lock.json")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory():
    result = {}
    for name in [*URLS, *BASE]:
        path = (CACHE if name in URLS else ROOT) / name
        result[name] = {"bytes": path.stat().st_size, "sha256": digest(path)}
        if name in URLS:
            result[name]["url"] = URLS[name]
    return result


def verify():
    lock = json.loads(LOCK.read_text())
    actual = inventory()
    if actual != lock["inputs"]:
        changed = [k for k in actual if lock["inputs"].get(k) != actual[k]]
        raise ValueError(f"Unreviewed or truncated inputs: {changed}")
    return lock


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["fetch", "verify", "lock"])
    args = parser.parse_args()
    if args.action == "fetch":
        CACHE.mkdir(exist_ok=True, parents=True)
        wanted = json.loads(LOCK.read_text())["inputs"]
        for name, url in URLS.items():
            dest = CACHE / name
            if dest.exists():
                continue
            with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
                candidate = Path(tmp) / name
                with urllib.request.urlopen(url, timeout=300) as src, candidate.open("wb") as out:
                    shutil.copyfileobj(src, out)
                if digest(candidate) != wanted[name]["sha256"]:
                    raise ValueError(f"{name} changed upstream. Supply the frozen release or review a new lock.")
                candidate.replace(dest)
    if args.action == "lock":
        lock = dict(frozenAt=datetime.now(timezone.utc).isoformat(), inputs=inventory())
        LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(verify()["frozenAt"])


if __name__ == "__main__":
    main()
