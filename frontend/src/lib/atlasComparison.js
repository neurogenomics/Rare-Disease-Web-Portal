export const CW = 'CellWeaver_scBaseCount';
export const sources = [CW, 'DescartesHuman', 'HumanCellLandscape'];

export function coverage(entry) {
  const [current, ...prior] = sources.map(name => entry?.atlases[name]);
  if (!current?.positiveSignificant || prior.some(row => row?.positiveSignificant)) return '';
  return prior.some(row => row?.testedRows > 0) ? 'previously_tested' : 'new_coverage';
}

export function phenotypeHref(id, atlas = CW) {
  if (!id) return '/phenotype';
  return '/phenotype?' + new URLSearchParams({jump: id.toUpperCase(), db_type: atlas});
}

export function positiveEnrichment(row, threshold = .05) {
  return Number.isFinite(row.estimate) && row.estimate > 0 &&
    Number.isFinite(row.q) && row.q >= 0 && row.q < threshold;
}

export function rankedRows(rows, atlas) {
  return rows.filter(row => row.atlas === atlas && positiveEnrichment(row))
    .sort((a, b) => a.q - b.q || b.estimate - a.estimate || a.cell.localeCompare(b.cell));
}

export function matches(items, input) {
  const key = input.trim().toLowerCase();
  const exact = [], prefix = [], rest = [];
  for (const row of items) {
    const name = row.label.toLowerCase();
    if (row.id.toLowerCase() === key || name === key) exact.push(row);
    else if (name.startsWith(key)) prefix.push(row);
    else if (name.includes(key) || row.id.toLowerCase().includes(key)) rest.push(row);
  }
  return [...exact, ...prefix, ...rest];
}
