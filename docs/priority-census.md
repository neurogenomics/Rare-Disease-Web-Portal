# Running the genome-wide therapeutic census

See the [scientific plan](genome-wide-prioritisation.md). This is a research tool. Only the rules and the source lock belong in Git. The census is a separate local build. Existing snapshots and the public deployment do not automatically acquire its data.

## Rebuild and validate

Use Python 3.11 or later and the existing portal installation. Restore the original MANE Select v1.5 summary and ClinVar variant summary under `data/evidence/raw/` from the portal source archive. The exact expected paths and byte hashes for these and all base files are in `scripts/priority/sources.lock.json`. Use the locked Orphanet, MONDO, G2P, GenCC and HPOA releases from local storage when upstream bytes have changed.

```sh
python3 -m scripts.priority.sources fetch
python3 -m scripts.priority.sources verify
python3 -m scripts.priority.build
python3 -m scripts.audit_priority
python3 -m scripts.priority_report data/evidence/raw/priority/report
python3 -m scripts.priority_sample data/evidence/raw/priority/report
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
npm --prefix frontend run preview -- --host 127.0.0.1
```

The core build does not require a partner checkout. For the RNA annotations in the first report, add `--features data/evidence/raw/prioritisation/normalized_features.json.gz` to the build, audit and report commands. The optional upstream data product is external to this branch. Use schema 1.0.0, with `genes`, `sources`, `schemaVersion` and `generatedAt` at root. The evaluated compressed file had SHA-256 `ca23768fb22d00e1ce63ff1823ec57f023a5975971c2e6d68bde97fa89570ed6`. Its MANE release must match the lock, and the symbol, transcript version and HGNC ID must match per record. The overlay reads seven annotation fields. It never changes a route state. A changed export or engine changes the release ID.

Open `/prioritize/census` on localhost or HTTPS. A route sets the evidence column to query and puts that alternative first in the dossier. Select an evidence state to restrict the rows. Search by disease term, identifier or exact symbol. Related G2P references navigate to their own disease records. Exports contain complete matching records or their compact index, with the route registry and pattern dictionary. Atlas links use the existing phenotype explorer.

The manifest in `frontend/public/data/priority/` points to versioned shards. In each index row, field 8 (zero-based) maps gene symbols or “-” to positions in the dictionary. Each position resolves to a string with one character per ordered route. A shard preserves the individual strata and assertions. The release includes input and code digests. Readers verify checksums under the trusted manifest. This detects inconsistent files and does not authenticate a publisher. Retain old releases outside the public directory. Never expose governed data. Before distribution review attribution, terms and version rights for each input including [Orphadata](https://www.orphadata.com/), [G2P](https://www.ebi.ac.uk/gene2phenotype/), [HPO](https://hpo.jax.org/), [GenCC](https://thegencc.org/), [ClinVar](https://www.ncbi.nlm.nih.gov/clinvar/), [MANE](https://www.ncbi.nlm.nih.gov/refseq/MANE/) and [MONDO](https://mondo.monarchinitiative.org/).

The fetch command rejects changed bytes. For an intentional source refresh, stage the files in the ignored cache, review provenance and coverage, then use `python3 -m scripts.priority.sources lock`. Reconfirm the independent totals and controls in the audit before updating them. A refresh that changes an assertion identifier needs explicit lineage from predecessor to successor, split or retirement. The current rule-difference report accepts only the two known local 43-column baselines with unchanged source bytes, identical strata and the same ordered prefix. It is a diagnostic comparison, not a general ontology migration system.

## Outputs and evidence limits

- `need-coverage.csv` covers every input diagnosis. Counts of onset, HPOA and prevalence records indicate evidence available for review. They cannot establish unmet burden.
- `research.csv` lists every direction or variant-class hypothesis. Rows are unranked. Gene-level features are hints. The complete unknown, disputed and conflicting strata remain in the portal and release shards.
- `routes.csv` gives independent state totals for every intervention and the question required for review. “Unknown” includes unresolved compatibility, absent evidence and approaches without the required substrate evidence. Do not interpret an unknown as a biological veto.
- `clinical-controls.csv` maps all direct endpoint observations. Manual therapy-to-route labels live only in the evaluation module. “Direct” uses disease ID and causal gene. “Reference” looks for separate G2P records explicitly referring to the same disease and gene. Each field is the set of retrieved states. One assessment may supply multiple correlated endpoints. No observed clinical endpoint trains the matrix. These controls are retrospective.
- `development-review.csv` and `sampling-key.csv` form the unlabelled development exercise. Give only the first to reviewers. Default seed 84, 12 groups per band. Grouping uses conservative equivalence. Family, trial and product overlap require additional review before any independent test.
- `report.json` reconciles coverage, changes and clinical controls. With no reviewed panel it reports a null decision result. The audit includes explicit regression checks and source totals. They do not establish that every source claim is correct.

## Running a reviewed decision panel

Use `python3 -m scripts.priority_report data/evidence/raw/priority/panel-report --panel PATH`, adding the same feature option as the build. Keep this aggregate, local file outside Git and the public directory. Never enter identifiable patient information.

Each JSON panel has `release` (exact manifest version), `asOf` (ISO date), `proposals` (list) and `constraints`. Every proposal supplies all string fields in `scripts.priority.decisions.HEADERS`. Select a real stratum ID, a route ID, a causal or explicitly different therapeutic target, a defined product and an evidence reviewer. The six keys of `claims` come from the release schema. The keys of `evidence` are the selected route’s exact prerequisites. Each key holds a list of assertions. An assertion supplies `scope` equal to the proposal ID, `source` including a locator, `available` as an ISO date and `status` in supported, unknown, contradicted or conflict. Unknowns withhold comparison. Future evidence is ignored for the claim. A conflicting association or mechanism goes to review. A failed necessary condition stops that product concept.

Optional inputs use the following conventions.

- `need` contains `classification` in confirmed, excluded, unresolved order, `sizes` for potentially overlapping counts, `total`, `available` and `source`. Use the same population and horizon. These estimates bound eligibility and population overlap separately.
- `economics` contains `cost`, `benefits` keyed by disjoint population ID then joint scenario, `source`, `available` and optional `protected` boolean. Supply incremental net patient outcomes under the same unit, horizon, geography and comparator. Integrate all costs and any shared work once before entry. A common population ID prevents simultaneous selection. Distinct IDs require reviewed evidence of disjointness. Partial overlap requires an explicit joint option or repartition first.
- `constraints` declares `budget`, `scenarios`, optional minimum `protected` spend and optional `capacity`. The exact search handles at most 20 distinct reviewed products and retains all feasible portfolios. Minimise maximum regret, then cost. Use a small shortlist because memory grows exponentially. Unknown clinical benefit is never replaced with zero.
- `test` supplies `choices` (net outcome by decision and scenario), `weights` (scenario probabilities), `likelihoods` (probability of each test result within scenario), `delayLoss`, `available` and `source`. Outcomes and delay loss must be in the same unit. Subtract study costs in that unit before using net information gain to compare studies. The technology view asks which reviewed products would pass if exactly one remaining unknown were supported. It is a conditional count, never a probability of technical success.

For executable synthetic inputs, see `scripts/tests/test_priority_controls.py` and `scripts/tests/test_priority_decisions.py`. Assertions, clinical scope and the common outcome scale require independent substantive review. The engine validates structure, conflicts and dates. It cannot certify these assumptions or reconstruct a historical source snapshot from a more recent release.
