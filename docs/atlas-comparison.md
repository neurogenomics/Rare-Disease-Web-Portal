# Comparing atlas associations

Home search, examples and the phenotype tree open the same explorer at `/phenotype?jump=HP:0001638&db_type=CW`. Saved `/compare?hpo=…` links redirect there with the requested ID. In **Cell Associations**, choose an atlas to see the full table for the same phenotype. Open the cell label for the reciprocal phenotype list, or **Inspect genes** for Discovery. Both preserve the exact atlas and cell. Switching atlases clears the prior cell. A cell link without an explicit atlas retains the historical Descartes default.

Positive enrichment requires a finite estimate above zero and a finite q in [0, 0.05). The reverse explorer can apply a narrower threshold. Displayed atlas results and exports use positive rows. The underlying signed snapshots and benchmark controls are unchanged. Reported q values of zero can reflect numerical underflow. They stay in the table and are omitted from the log chart. The three-atlas summary and CellWeaver requests use published snapshots, including in API-backed builds where the original server only supports two atlases.

`/phenotype` (formerly `/compare`) includes all gains below the phenotype examples. Each gain has a positive CellWeaver result and no positive result in either earlier atlas. Previously tested requires coverage in at least one earlier atlas. New coverage requires no recorded test in either earlier atlas. Tissue searches on this list match the leading population. Equal q values within a result are ordered by effect magnitude, then label.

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
