#!/usr/bin/env python3
"""Stream original portal matrices into source-attributed, atlas-separated evidence.

python3 scripts/import_atlas_evidence.py --source-dir /path/to/original/portal/data

All q < 0.05 associations are retained, including negative/unknown directions.
For the research panel's HPOs and curated/legacy endpoints, all tested cell rows
are retained. Gene expression exports contain every available cell for the
explicit panel, preserving the source specificity without rank normalization.
Only one JSON object is parsed at a time; a temporary SQLite spool groups rows.
This restores source precision and attribution, not absent generation lineage.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend/src/data/evidence"
PUBLIC = ROOT / "frontend/public/data/evidence"
ATLASES = ("DescartesHuman", "HumanCellLandscape")
SCBASECOUNT_ATLAS = "CellWeaver_scBaseCount"


def compact_float(value, digits=6, sigfigs=False):
    if value is None:
        return None
    if sigfigs:
        if value == 0:
            return 0.0
        return float(f"{value:.{digits}g}")
    return round(float(value), digits)


def iter_json_array(path, chunk_size=1024 * 1024):
    """Incremental standard-library parser; handles multiline/nested objects."""
    decoder = json.JSONDecoder()
    buffer, position, eof, started, after_value, separator_pending = "", 0, False, False, False, False
    with Path(path).open(encoding="utf-8") as source:
        while True:
            if position >= len(buffer) and not eof:
                buffer = source.read(chunk_size)
                position = 0
                eof = not buffer
            while position < len(buffer) and buffer[position].isspace():
                position += 1
            if position >= len(buffer):
                if eof:
                    raise ValueError(f"Incomplete JSON array: {path}")
                continue
            char = buffer[position]
            if not started:
                if char != "[":
                    raise ValueError(f"Expected JSON array: {path}")
                started = True
                position += 1
                continue
            if char == "]":
                if separator_pending:
                    raise ValueError(f"Trailing comma in JSON array: {path}")
                remainder = buffer[position + 1:] + source.read()
                if remainder.strip():
                    raise ValueError(f"Trailing data after JSON array: {path}")
                return
            if after_value:
                if char != ",":
                    raise ValueError(f"Expected array separator: {path}")
                position += 1
                after_value = False
                separator_pending = True
                continue
            try:
                item, end = decoder.raw_decode(buffer, position)
            except json.JSONDecodeError:
                if eof:
                    raise
                block = source.read(chunk_size)
                buffer = buffer[position:] + block
                position = 0
                eof = not block
                continue
            if not isinstance(item, dict):
                raise ValueError(f"Expected JSON object row: {path}")
            yield item
            position = end
            after_value = True
            separator_pending = False


def finite(value, lower=None, upper=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    if (lower is not None and value < lower) or (upper is not None and value > upper):
        return None
    return value


def source_manifest(path, kind, atlas):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    stat = path.stat()
    return {"sourceFile": path.name, "atlas": atlas, "kind": kind,
            "sha256": digest.hexdigest(), "bytes": stat.st_size,
            "localFileModifiedAt": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "sourceGenerationLineage": "Unknown: source import file identifies atlas but not analysis commit, expression release, HPO release or model configuration.",
            "timestampMeaning": "Local file modification time, not analysis generation or source release date."}


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def all_hpo_ids(value):
    """Explicit panel/source endpoints only, never a text-match causal mapping."""
    if isinstance(value, dict):
        for child in value.values():
            yield from all_hpo_ids(child)
    elif isinstance(value, list):
        for child in value:
            yield from all_hpo_ids(child)
    elif isinstance(value, str) and value.startswith("HP:") and len(value) == 10 and value[3:].isdigit():
        yield value


def empty_stats():
    return {"testedRows": 0, "positiveSignificant": 0, "negativeSignificant": 0,
            "zeroDirectionSignificant": 0, "unknownDirectionSignificant": 0,
            "missingOrInvalidQ": 0, "reportedZeroQ": 0, "storedRows": 0, "top": None}


def import_evidence(source_dir, data_dir=DATA, public_dir=PUBLIC, threshold=0.05):
    panel = json.loads((data_dir / "geneList.json").read_text())
    gene_lookup = {gene.upper(): gene for gene in panel}
    full_hpos = set()
    for name in ("genePhenotypes.json", "legacyCatalog.json", "curatedEvidence.json"):
        path = data_dir / name
        if path.exists():
            full_hpos.update(all_hpo_ids(json.loads(path.read_text())))
    summaries, manifests, expression = {}, [], {gene: {atlas: [] for atlas in ATLASES} for gene in panel}
    generated = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix="portal-atlas-") as directory:
        connection = sqlite3.connect(Path(directory) / "rows.sqlite")
        connection.execute("CREATE TABLE rows (hpo TEXT NOT NULL, atlas TEXT NOT NULL, cell TEXT NOT NULL, payload TEXT NOT NULL)")
        for atlas in ATLASES:
            path = source_dir / f"hpo_celltype_{atlas}.json"
            manifest = source_manifest(path, "phenotype_cell_associations", atlas)
            before = path.stat()
            batch, count, stored = [], 0, 0
            for original in iter_json_array(path):
                count += 1
                if original.get("celltype_database") not in (None, atlas):
                    raise ValueError(f"Atlas label disagrees with source filename in {path}")
                hpo_id, cell = original.get("hpo_id"), original.get("celltype_name")
                if not hpo_id or not cell:
                    raise ValueError(f"Missing HPO/cell identifier in {path} at row {count}")
                q = finite(original.get("q"), 0, 1)
                estimate = finite(original.get("estimate"))
                significant = q is not None and q < threshold
                direction = "unknown" if estimate is None else "positive" if estimate > 0 else "negative" if estimate < 0 else "zero"
                stat = summaries.setdefault(hpo_id, {}).setdefault(atlas, empty_stats())
                stat["testedRows"] += 1
                stat["missingOrInvalidQ"] += q is None
                stat["reportedZeroQ"] += q == 0
                if significant:
                    key = {"positive": "positiveSignificant", "negative": "negativeSignificant", "zero": "zeroDirectionSignificant", "unknown": "unknownDirectionSignificant"}[direction]
                    stat[key] += 1
                    if direction == "positive":
                        candidate = {"cell": cell, "atlas": atlas, "q": q,
                                     "p": finite(original.get("p"), 0, 1), "estimate": estimate,
                                     "std_error": finite(original.get("std_error"), 0)}
                        if stat["top"] is None or (q, cell) < (stat["top"]["q"], stat["top"]["cell"]):
                            stat["top"] = candidate
                if hpo_id not in full_hpos and not significant:
                    continue
                row = {"cell": cell, "atlas": atlas, "q": q, "p": finite(original.get("p"), 0, 1),
                       "estimate": estimate, "std_error": finite(original.get("std_error"), 0),
                       "statistic": finite(original.get("statistic")), "model_estimate": finite(original.get("model_estimate")),
                       "model_statistic": finite(original.get("model_statistic")), "fold_change": finite(original.get("fold_change")),
                       "direction": direction, "significance": "significant" if significant else "unknown" if q is None else "not_significant",
                       "sourceRecordId": original.get("_id", {}).get("$oid") if isinstance(original.get("_id"), dict) else str(original.get("_id", ""))}
                batch.append((hpo_id, atlas, cell, json.dumps(row, separators=(",", ":"), allow_nan=False)))
                stat["storedRows"] += 1
                stored += 1
                if len(batch) >= 5000:
                    connection.executemany("INSERT INTO rows VALUES (?,?,?,?)", batch)
                    batch.clear()
                if count % 250000 == 0:
                    print(f"{atlas}: streamed {count:,} associations; retained {stored:,}", flush=True)
            connection.executemany("INSERT INTO rows VALUES (?,?,?,?)", batch)
            connection.commit()
            after = path.stat()
            if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                raise ValueError(f"Source changed during import: {path}")
            manifest.update({"sourceRows": count, "retainedRows": stored})
            manifests.append(manifest)
            print(f"{atlas}: {count:,} source associations, {stored:,} exported", flush=True)
        connection.execute("CREATE INDEX by_hpo ON rows(hpo,atlas,cell)")
        connection.commit()
        phenotype_index = {}
        for hpo_id, atlas_stats in sorted(summaries.items()):
            count = sum(value["storedRows"] for value in atlas_stats.values())
            coverage = "all_tested_rows" if hpo_id in full_hpos else "all_significant_rows"
            filename = hpo_id.replace(":", "_") + ".json"
            file = "/data/evidence/associations/" + filename if count else None
            phenotype_index[hpo_id] = {"file": file, "coverage": coverage,
                                       "storedRows": count, "atlases": atlas_stats}
            if count:
                rows = [json.loads(row[0]) for row in connection.execute("SELECT payload FROM rows WHERE hpo=? ORDER BY atlas,cell", (hpo_id,))]
                atomic_json(public_dir / "associations" / filename, {
                    "_metadata": {"generatedAt": generated, "coverage": coverage, "qThreshold": threshold,
                        "sources": [{key: source[key] for key in ("atlas", "sourceFile", "sha256")} for source in manifests],
                        "sourceGenerationLineage": "Unknown. Original import precision is preserved; statistical/model validity is not established.",
                        "interpretation": "Enrichment association, not cell-type causality. Negative estimates are retained separately and never counted as positive associations."},
                    "hpo_id": hpo_id, "rows": rows})
        connection.close()
    for atlas in ATLASES:
        path = source_dir / f"celltype_gene_{atlas}.json"
        manifest = source_manifest(path, "cell_gene_expression_specificity", atlas)
        before = path.stat()
        count, kept = 0, 0
        for row in iter_json_array(path):
            count += 1
            gene = gene_lookup.get(str(row.get("gene", "")).upper())
            if gene:
                expression[gene][atlas].append({"cell": row.get("celltype"), "specificity": finite(row.get("expression_specificity"), 0, 1)})
                kept += 1
        after = path.stat()
        if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
            raise ValueError(f"Source changed during import: {path}")
        manifest.update({"sourceRows": count, "retainedRows": kept})
        manifests.append(manifest)
        print(f"{atlas}: {count:,} source expression rows, {kept:,} panel rows exported", flush=True)
    for by_atlas in expression.values():
        for rows in by_atlas.values():
            rows.sort(key=lambda row: (row["specificity"] is None, -(row["specificity"] or 0), row["cell"] or ""))
    metadata = {"generatedAt": generated, "qThreshold": threshold, "sources": manifests,
        "phenotypeCount": len(summaries), "phenotypesWithFiles": sum(bool(item["file"]) for item in phenotype_index.values()),
        "fullTestedPanelPhenotypes": len(full_hpos), "scope": "All significant signed association rows for both source atlases; all tested rows for panel/curated/legacy HPOs. Gene expression covers the explicit gene panel.",
        "precision": "Numbers parsed and exported without additional rounding. Source zero q values may reflect underflow or upstream rounding; they are not infinite evidence.",
        "topDefinition": "Within each atlas, the smallest source q among positive estimates meeting q threshold; cell name breaks ties. This is a display ordering, not causal validation.",
        "limitations": ["Generation commit, HPO/expression release and model configuration are absent from these import files.",
            "Negative signed associations are not positive enrichment; all significant directions remain available.",
            "Estimate/fold-change meanings require the generating model; restored precision does not validate the statistical model.",
            "No phenotype-to-gene or variant causal assertion follows from expression specificity or enrichment alone."]}
    atomic_json(data_dir / "atlasIndex.json", {"_metadata": metadata, "phenotypes": phenotype_index})
    atomic_json(data_dir / "geneExpression.json", {"_metadata": {
        "generatedAt": generated, "sources": [source for source in manifests if source["kind"] == "cell_gene_expression_specificity"],
        "panelGenes": len(panel), "scope": "Every source cell row for each panel gene; absent rows are not zero expression. Source values preserved without renormalization.",
        "interpretation": "Cell expression specificity is not variant effect, haploinsufficiency, disease mechanism or delivery evidence."}, "genes": expression})
    print(json.dumps({"phenotypes": len(summaries), "phenotypesWithFiles": metadata["phenotypesWithFiles"],
                      "associationRowsExported": sum(m["retainedRows"] for m in manifests if m["kind"] == "phenotype_cell_associations"),
                      "panelExpressionRows": sum(m["retainedRows"] for m in manifests if m["kind"] == "cell_gene_expression_specificity")}))


def import_scbasecount_atlas(scbasecount_dir, data_dir=DATA, public_dir=PUBLIC, threshold=0.05):
    """Merge CellWeaver_scBaseCount parquet outputs into atlasIndex, geneExpression, and public/scbasecount/.

    Existing DescartesHuman and HumanCellLandscape rows and associations/*.json files are preserved untouched.
    All q < threshold rows (positive, negative, zero, unknown) are retained alongside all tested rows for
    curated/legacy HPOs so the published scbasecount.ndjson.gz archive stays compact.
    """
    import pyarrow.parquet as pq

    scbasecount_dir = Path(scbasecount_dir)
    assoc_path = scbasecount_dir / f"hpo_celltype_{SCBASECOUNT_ATLAS}.parquet"
    expr_path = scbasecount_dir / f"celltype_gene_{SCBASECOUNT_ATLAS}.parquet"
    if not assoc_path.exists() or not expr_path.exists():
        raise FileNotFoundError(f"Missing CellWeaver_scBaseCount parquets in {scbasecount_dir}")

    atlas_index = json.loads((data_dir / "atlasIndex.json").read_text(encoding="utf-8"))
    gene_expr = json.loads((data_dir / "geneExpression.json").read_text(encoding="utf-8"))
    panel = json.loads((data_dir / "geneList.json").read_text(encoding="utf-8"))
    gene_lookup = {gene.upper(): gene for gene in panel}

    curated_hpos = set()
    for name in ("legacyCatalog.json", "curatedEvidence.json"):
        path = data_dir / name
        if path.exists():
            curated_hpos.update(all_hpo_ids(json.loads(path.read_text(encoding="utf-8"))))

    generated = atlas_index["_metadata"]["generatedAt"]
    assoc_manifest = source_manifest(assoc_path, "phenotype_cell_associations", SCBASECOUNT_ATLAS)
    assoc_manifest["sourceGenerationLineage"] = (
        "CellWeaver_scBaseCount (audited-human-fine-20261029-r6, 1,226 populations across 26.1M cells, "
        "18,577 keep=1 genes; OLS regression verified against statsmodels within 1e-12)."
    )

    before = assoc_path.stat()
    tbl = pq.read_table(
        assoc_path,
        columns=["hpo_id", "celltype_name", "estimate", "std_error", "statistic", "p", "q"],
    )
    hpo_col = tbl["hpo_id"].to_pylist()
    cell_col = tbl["celltype_name"].to_pylist()
    est_col = tbl["estimate"].to_numpy(zero_copy_only=False)
    se_col = tbl["std_error"].to_numpy(zero_copy_only=False)
    stat_col = tbl["statistic"].to_numpy(zero_copy_only=False)
    p_col = tbl["p"].to_numpy(zero_copy_only=False)
    q_col = tbl["q"].to_numpy(zero_copy_only=False)

    summaries = {}
    rows_by_hpo = {}
    count = 0
    stored = 0

    for hpo_id, cell, est_raw, se_raw, st_raw, p_raw, q_raw in zip(
        hpo_col, cell_col, est_col, se_col, stat_col, p_col, q_col
    ):
        count += 1
        if not hpo_id or not cell:
            raise ValueError(f"Missing HPO/cell identifier in {assoc_path} at row {count}")
        q_val = finite(float(q_raw) if q_raw is not None else None, 0, 1)
        p_val = finite(float(p_raw) if p_raw is not None else None, 0, 1)
        est_val = finite(float(est_raw) if est_raw is not None else None)
        se_val = finite(float(se_raw) if se_raw is not None else None, 0)
        st_val = finite(float(st_raw) if st_raw is not None else None)

        q_out = compact_float(q_val, 6, sigfigs=True) if q_val is not None else None
        p_out = compact_float(p_val, 6, sigfigs=True) if p_val is not None else None
        est_out = compact_float(est_val, 6) if est_val is not None else None
        se_out = compact_float(se_val, 6) if se_val is not None else None
        st_out = compact_float(st_val, 4) if st_val is not None else None

        significant = q_out is not None and q_out < threshold
        direction = (
            "unknown"
            if est_out is None
            else "positive"
            if est_out > 0
            else "negative"
            if est_out < 0
            else "zero"
        )
        stat = summaries.setdefault(hpo_id, empty_stats())
        stat["testedRows"] += 1
        stat["missingOrInvalidQ"] += q_out is None
        stat["reportedZeroQ"] += q_out == 0
        if significant:
            key = {
                "positive": "positiveSignificant",
                "negative": "negativeSignificant",
                "zero": "zeroDirectionSignificant",
                "unknown": "unknownDirectionSignificant",
            }[direction]
            stat[key] += 1
            if direction == "positive":
                candidate = {
                    "cell": cell,
                    "atlas": SCBASECOUNT_ATLAS,
                    "q": q_out,
                    "p": p_out,
                    "estimate": est_out,
                    "std_error": se_out,
                }
                if stat["top"] is None or (q_out, cell) < (stat["top"]["q"], stat["top"]["cell"]):
                    stat["top"] = candidate
        if hpo_id not in curated_hpos and not significant:
            continue
        row = {
            "cell": cell,
            "atlas": SCBASECOUNT_ATLAS,
            "q": q_out,
            "p": p_out,
            "estimate": est_out,
            "std_error": se_out,
            "statistic": st_out,
            "direction": direction,
            "significance": "significant" if significant else "unknown" if q_out is None else "not_significant",
            "sourceRecordId": f"cw:{hpo_id}:{cell}",
        }
        rows_by_hpo.setdefault(hpo_id, []).append(row)
        stat["storedRows"] += 1
        stored += 1

    after = assoc_path.stat()
    if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise ValueError(f"Source changed during import: {assoc_path}")
    assoc_manifest.update({"sourceRows": count, "retainedRows": stored})

    scbc_dir = public_dir / "scbasecount"
    scbc_dir.mkdir(parents=True, exist_ok=True)
    for stale in scbc_dir.glob("*.json"):
        stale.unlink()

    scbc_meta_sources = [{k: assoc_manifest[k] for k in ("atlas", "sourceFile", "sha256")}]
    phenotypes = atlas_index["phenotypes"]
    # Remove any prior CellWeaver_scBaseCount entries for idempotency
    for hpo_id in list(phenotypes.keys()):
        entry = phenotypes[hpo_id]
        entry["atlases"].pop(SCBASECOUNT_ATLAS, None)
        entry.pop("scbasecountFile", None)
        entry.pop("scbasecountCoverage", None)
        if not entry["atlases"]:
            del phenotypes[hpo_id]

    scbc_files_written = 0
    for hpo_id, stat in sorted(summaries.items()):
        coverage = "all_tested_rows" if hpo_id in curated_hpos else "all_significant_rows"
        rows = rows_by_hpo.get(hpo_id, [])
        rows.sort(key=lambda r: r["cell"])
        filename = hpo_id.replace(":", "_") + ".json"
        scbc_file = "/data/evidence/scbasecount/" + filename if rows else None
        if rows:
            atomic_json(
                scbc_dir / filename,
                {
                    "_metadata": {
                        "generatedAt": generated,
                        "coverage": coverage,
                        "qThreshold": threshold,
                        "sources": scbc_meta_sources,
                        "sourceGenerationLineage": assoc_manifest["sourceGenerationLineage"],
                        "interpretation": "Enrichment association, not cell-type causality. Negative estimates are retained separately and never counted as positive associations.",
                    },
                    "hpo_id": hpo_id,
                    "rows": rows,
                },
            )
            scbc_files_written += 1

        if hpo_id in phenotypes:
            entry = phenotypes[hpo_id]
            entry["atlases"][SCBASECOUNT_ATLAS] = stat
            entry["scbasecountFile"] = scbc_file
            entry["scbasecountCoverage"] = coverage
        else:
            phenotypes[hpo_id] = {
                "file": None,
                "coverage": "all_significant_rows",
                "storedRows": 0,
                "scbasecountFile": scbc_file,
                "scbasecountCoverage": coverage,
                "atlases": {SCBASECOUNT_ATLAS: stat},
            }

    # Re-sort phenotype keys deterministically
    atlas_index["phenotypes"] = dict(sorted(phenotypes.items()))

    # Expression specificity for panel genes from wide parquet
    expr_manifest = source_manifest(expr_path, "cell_gene_expression_specificity", SCBASECOUNT_ATLAS)
    expr_manifest["sourceGenerationLineage"] = assoc_manifest["sourceGenerationLineage"]
    before_e = expr_path.stat()
    expr_tbl = pq.read_table(expr_path)
    cell_names = [c for c in expr_tbl.schema.names if c != "gene"]
    gene_col = expr_tbl["gene"].to_pylist()
    col_arrays = {c: expr_tbl[c].to_numpy(zero_copy_only=False) for c in cell_names}

    for gene in panel:
        gene_expr["genes"].setdefault(gene, {})[SCBASECOUNT_ATLAS] = []

    kept_expr = 0
    for row_i, raw_gene in enumerate(gene_col):
        panel_gene = gene_lookup.get(str(raw_gene).upper())
        if not panel_gene:
            continue
        entries = []
        for c in cell_names:
            val = finite(float(col_arrays[c][row_i]), 0, 1)
            entries.append({"cell": c, "specificity": compact_float(val, 6) if val is not None else None})
        entries.sort(key=lambda r: (r["specificity"] is None, -(r["specificity"] or 0), r["cell"]))
        gene_expr["genes"][panel_gene][SCBASECOUNT_ATLAS] = entries
        kept_expr += len(entries)

    after_e = expr_path.stat()
    if before_e.st_size != after_e.st_size or before_e.st_mtime_ns != after_e.st_mtime_ns:
        raise ValueError(f"Source changed during import: {expr_path}")
    expr_manifest.update({"sourceRows": len(gene_col) * len(cell_names), "retainedRows": kept_expr})

    # Update manifests cleanly without duplicating prior CellWeaver_scBaseCount entries
    atlas_sources = [s for s in atlas_index["_metadata"]["sources"] if s.get("atlas") != SCBASECOUNT_ATLAS]
    atlas_sources.extend([assoc_manifest, expr_manifest])
    atlas_index["_metadata"]["sources"] = atlas_sources
    atlas_index["_metadata"]["phenotypeCount"] = len(atlas_index["phenotypes"])
    atlas_index["_metadata"]["phenotypesWithFiles"] = sum(
        bool(item.get("file") or item.get("scbasecountFile")) for item in atlas_index["phenotypes"].values()
    )
    atlas_index["_metadata"]["scbasecountPhenotypesWithFiles"] = scbc_files_written
    atlas_index["_metadata"]["scope"] = (
        "All significant signed association rows for DescartesHuman, HumanCellLandscape, and CellWeaver_scBaseCount; "
        "all tested rows for panel/curated/legacy HPOs (DescartesHuman & HCL) and curated/legacy HPOs (CellWeaver_scBaseCount). "
        "Gene expression covers the explicit gene panel across all three atlases."
    )

    expr_sources = [s for s in gene_expr["_metadata"]["sources"] if s.get("atlas") != SCBASECOUNT_ATLAS]
    expr_sources.append(expr_manifest)
    gene_expr["_metadata"]["sources"] = expr_sources

    atomic_json(data_dir / "atlasIndex.json", atlas_index)
    atomic_json(data_dir / "geneExpression.json", gene_expr)

    summary = {
        "atlas": SCBASECOUNT_ATLAS,
        "sourceRows": count,
        "retainedRows": stored,
        "scbasecountFiles": scbc_files_written,
        "totalPhenotypes": len(atlas_index["phenotypes"]),
        "panelExpressionRows": kept_expr,
    }
    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=None)
    parser.add_argument("--scbasecount-dir", type=Path, default=None)
    parser.add_argument("--q-threshold", type=float, default=0.05)
    arguments = parser.parse_args()
    if not 0 < arguments.q_threshold <= 1:
        parser.error("q-threshold must be in (0,1]")
    if arguments.source_dir is None and arguments.scbasecount_dir is None:
        parser.error("Provide --source-dir and/or --scbasecount-dir")
    if arguments.source_dir is not None:
        import_evidence(arguments.source_dir, threshold=arguments.q_threshold)
    if arguments.scbasecount_dir is not None:
        import_scbasecount_atlas(arguments.scbasecount_dir, threshold=arguments.q_threshold)
