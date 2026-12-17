# Comparing atlas associations

The home search opens `/compare?hpo=HP:0005110`. The three columns preserve atlas-specific labels. A cell opens the original reverse explorer. **Inspect genes** carries the HPO ID, cell and atlas into Discovery. A negative estimate indicates the direction of the association. It cannot establish protection. The comparison uses the build's published snapshots even when the legacy pages are API-backed.

`/compare` lists every active clinical term gaining a positive result at q < 0.05. Previously tested requires coverage in at least one earlier atlas. New coverage requires no recorded test in either earlier atlas. Tissue searches on this list match the leading population. Equal q values within a result are ordered by effect magnitude, then label. Reported zeros are numerical underflow. The signed CSV follows the selected direction.

## Reproduction

Publish the existing bundles with `node scripts/publish_evidence_indexes.mjs` before running the Node tests. The unmodified public build provides the comparisons and flags missing sensitivity results. For a build with the additional analysis, use a local copy of the audited specificity parquet, gene filter and compressed NCBI gene table matching the release. Requires NumPy, pandas, PyArrow and SciPy with false_discovery_control.

```sh
mkdir -p data/evidence/raw
python3 scripts/audit_atlas_gain.py . "$CELLWEAVER_SOURCE" data/evidence/raw/sensitivity.tsv
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
npm --prefix frontend run preview -- --host 127.0.0.1
```

Keep the TSV and its JSON companion outside Git. Only the summary rows are published. A stale input hash or inconsistent positive counts interrupt the build. The aggregate atlas index retains only 7,356 CellWeaver term records from 7,438 tests in the initial release. The optional reconstruction recovers the other 82 tested terms with zero positives. Without reconstruction, their CellWeaver coverage is unavailable in the comparison.

## Statistical contract

Join clinical annotations by Entrez ID and deduplicate genes per term. Use the complete matched clinical gene universe, including genes linked only to small terms. Require at least four genes and a variable indicator. Recompute the standardized single-population slope as a Pearson correlation. Compare positive counts to the release after two-sided t tests and global Benjamini–Hochberg adjustment over every term and population.

For each term, compare the maximum positive-direction slope over all populations with maxima from 9,999 permutations of gene order (seed 20261217). Each prefix samples a uniform set without replacement. Within a size, the slope denominator is constant. This lets us compare sums of centred, unit-length columns and preserve cross-population dependence. Use (exceedances + 1) / (draws + 1), then Benjamini–Hochberg across **all tested terms** before inspecting the gain subset. The adjusted value concerns the maximum for the term. It does not establish which population is responsible. The screen is exploratory. Gene annotation depth and expression breadth are unmatched, and related terms can share gene sets.

Independently delete the linked gene with the greatest specificity at the original peak from the set and background. Recompute the coefficient at the same population. This is an influence diagnostic, with no second significance claim. It cannot infer the effect of a variant or predict treatment response.

Benchmarks use a separate historical gene freeze. The negative control can retain enrichment under alternative exclusion rules. Report both rules, both shifts and the confidence interval of the fixed-effects odds ratio. Share links retain the freeze, exclusion and null selection.
