export const root = (import.meta.env?.BASE_URL || '/') + 'data/priority/';
const cache = new Map();

export function matches(row, text, column, state, scope, dictionary) {
    const [id, name, entity, genes, group, , , , patterns] = row;
    if (scope === 'unlinked' && genes.length) return false;
    if (scope === 'rare' && group !== 'MONDO rare') return false;
    if (scope === 'disorder' && !['Disorder','Subtype of disorder'].includes(group)) return false;
    if (scope === 'mapped' && !genes.length) return false;
    const value = text.trim().toUpperCase();
    const symbol = genes.find(g => g.toUpperCase() === value);
    if (value && !symbol && ![id,entity,name].some(s => s.toUpperCase().includes(value))) return false;
    const codes = symbol ? [patterns[symbol]] : Object.values(patterns);
    return !state || codes.some(list => list.some(n =>
        column < 0 ? dictionary[n].includes(state) : dictionary[n][column] === state));
}

export async function readRelease(manifest, file, signal, base = root) {
    const expected = manifest.hashes[file] ?? manifest.shards[file];
    if (!expected || !/^[a-f0-9]{20}$/.test(manifest.version)) throw Error('Unrecognised release');
    if (!globalThis.crypto?.subtle) throw Error('Secure connection required');
    if (cache.has(expected)) return cache.get(expected);
    const response = await fetch(base + manifest.version + '/' + file, {signal});
    if (!response.ok) throw Error('Missing release file');
    const bytes = await response.arrayBuffer();
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    if ([...hash].map(b => b.toString(16).padStart(2, '0')).join('') !== expected) throw Error('Release changed');
    const record = JSON.parse(new TextDecoder().decode(bytes));
    if (cache.size >= 5) cache.delete(cache.keys().next().value);
    cache.set(expected, record);
    return record;
}

export function matchingStrata(d, column, state, text = '') {
    const symbol = Object.keys(d.genes).find(g => g.toUpperCase() === text.trim().toUpperCase());
    return d.strata.filter(s => (!symbol || s.gene === symbol) &&
        (!state || (column < 0 ? s.states.includes(state) : s.states[column] === state)));
}
