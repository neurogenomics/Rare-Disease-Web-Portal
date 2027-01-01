# Rare Disease Web Portal

- Preserve the existing Ant Design navigation, Three.js home and explorer URL contracts. Distinguish exact atlas labels, signed rows and unavailable evidence.
- Keep a single phenotype explorer. Home, gains, Discovery and saved comparison links must converge on it. Test reciprocal phenotype and cell navigation with an exact atlas. Preserve signed source data and the benchmark controls.
- Read [the comparison methods](docs/atlas-comparison.md) before changing the analysis. Never commit generated data, source caches, secrets or build outputs.
- Publish the snapshots before testing. Run `python3 -m unittest discover -s scripts/tests`, `node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs` and a snapshot-enabled frontend build. The complete `scripts/tests/audit_snapshots.py` check also needs the original source cache.
- Exercise desktop and mobile navigation, positive-only enrichment views and exports, absent evidence and benchmark controls. Preserve gene-level versus individual-level scope.

- For the therapeutic census follow [the release instructions](docs/priority-census.md). Keep source bytes, generated shards and decision panels outside Git. Verify the source lock, rerun the full matrix audit and test absent releases, gene-scoped filtering and both exports. Keep case labels and clinical outcomes out of the build.
- Follow [the mechanism release guide](docs/mechanism-release.md) for /prioritize/mechanisms. Keep the census immutable, retain each evidence subset and run scripts.audit_mechanisms. Test competing families, export scope and missing manifests.
- For /prioritize/opportunities follow [the decision view guide](docs/decision-view.md). Run functional_validation and the versioned release build. Verify missing data, scope, cell alternatives, trial ambiguity, activity and evidence filters. Preserve clinical and allele comparisons outside the prioritisation logic.
- For /prioritize/biologics follow [the biologics prioritisation guide](docs/biologics-prioritisation.md). Keep raw public caches (`data/evidence/biologics_raw/`) and generated releases (`frontend/public/data/biologics/`) outside Git, run `scripts.biologics.build` and `scripts.biologics.audit`, preserve zero-leakage gene-grouped OOF scoring, and enforce all six biophysical safety gates.
