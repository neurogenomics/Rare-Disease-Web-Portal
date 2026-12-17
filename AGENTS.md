# Rare Disease Web Portal

- Preserve the existing Ant Design navigation, Three.js home and explorer URL contracts. Distinguish exact atlas labels, signed rows and unavailable evidence.
- Read [the comparison methods](docs/atlas-comparison.md) before changing the analysis. Never commit generated data, source caches, secrets or build outputs.
- Publish the snapshots before testing. Run `python3 -m unittest discover -s scripts/tests`, `node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs` and a snapshot-enabled frontend build. The complete `scripts/tests/audit_snapshots.py` check also needs the original source cache.
- Exercise desktop and mobile navigation, signed exports, absent evidence and benchmark controls. Preserve gene-level versus individual-level scope.
