export const CW = 'CellWeaver_scBaseCount';
export const sources = [CW, 'DescartesHuman', 'HumanCellLandscape'];

export function coverage(entry) {
  const [current, ...prior] = sources.map(name => entry?.atlases[name]);
  if (!current?.positiveSignificant || prior.some(row => row?.positiveSignificant)) return '';
  return prior.some(row => row?.testedRows > 0) ? 'previously_tested' : 'new_coverage';
}

export function rankedRows(rows, atlas, sign = 1) {
  return rows.filter(row => row.atlas === atlas && Number.isFinite(row.estimate)
    && sign * row.estimate > 0 && Number.isFinite(row.q) && row.q >= 0 && row.q < .05)
    .sort((a, b) => a.q - b.q || sign * (b.estimate - a.estimate) || a.cell.localeCompare(b.cell));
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
