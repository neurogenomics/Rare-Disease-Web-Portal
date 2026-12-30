import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { coverage, sources } from '../frontend/src/lib/atlasComparison.js';

export function publishComparison(destination, sensitivity) {
  const atlasFile = readFileSync(new URL('atlasIndex.json', destination));
  const index = JSON.parse(atlasFile);
  const {terms} = JSON.parse(readFileSync(new URL('hpoTerms.json', destination)));
  const report = JSON.parse(readFileSync(new URL('scbasecountComparison.json', destination)));
  const check = existsSync(sensitivity) ? JSON.parse(readFileSync(sensitivity)) : null;
  const primary = report.primaryPortalComparison;
  if (check && (check.atlasHash !== createHash('sha256').update(atlasFile).digest('hex')
      || Object.keys(check.rows).length !== primary.tested_hpo_terms || check.tests !== primary.tested_hpo_terms)) {
    throw new Error('Rebuild sensitivity results for the current atlas');
  }
  const items = [];
  for (const [id, term] of Object.entries(terms)) {
    if (term.obsolete || !term.isPhenotypicAbnormality) continue;
    const entry = index.phenotypes[id];
    const gain = coverage(entry);
    const test = check?.rows[id];
    const positive = sources.map(a => entry?.atlases[a]?.positiveSignificant ?? null);
    if (check && ((positive[0] !== null && !test) || (test &&
      (test.gain !== gain || test.positive_populations !== (positive[0] ?? 0)
       || !Number.isFinite(test.term_BH) || !Number.isFinite(test.beta_after_deletion))))) {
      throw new Error('Sensitivity mismatch for ' + id);
    }
    if (test && positive[0] === null) positive[0] = 0;
    items.push({id, label: term.label, gain, positive, legacy: entry?.file, cw: entry?.scbasecountFile,
      peak: gain ? entry.atlases[sources[0]].top.cell : undefined});
  }
  if (items.filter(r => r.gain).length !== primary.newly_celltyped_hpo_phenotypes.total_newly_celltyped)
    throw new Error('Incomplete gain catalogue');
  writeFileSync(new URL('atlasSearch.json', destination), JSON.stringify({
    items, release: report.atlasIdentity.releaseName, draws: check?.draws, tests: check?.tests,
  }));
  writeFileSync(new URL('atlasCheck.json', destination), JSON.stringify(check?.rows ?? {}));
}
