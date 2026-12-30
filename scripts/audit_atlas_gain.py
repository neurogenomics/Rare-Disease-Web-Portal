"""Recheck CellWeaver gains against equal-size gene sets and one-gene deletion."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import false_discovery_control, t

CW = 'CellWeaver_scBaseCount'


def size_null(z, sizes, draws, seed):
    """Each prefix is a uniform set without replacement. Retain the maximum over all cells."""
    rng = np.random.default_rng(seed)
    maxima = np.empty((draws, len(sizes)))
    for i in range(draws):
        perm = rng.permutation(len(z))
        total = np.zeros(z.shape[1])
        start = 0
        for j, stop in enumerate(sizes):
            total += z[perm[start:stop]].sum(axis=0)
            maxima[i, j] = total.max()
            start = stop
    return maxima


def run(root, raw, dest, draws):
    data = root / 'frontend/src/data/evidence'
    index = json.loads((data / 'atlasIndex.json').read_text())
    terms = json.loads((data / 'hpoTerms.json').read_text())['terms']
    sources = {r['sourceFile']: r['sha256'] for r in index['_metadata']['sources'] if r['atlas'] == CW}
    f = raw / f'celltype_gene_{CW}.parquet'
    if hashlib.sha256(f.read_bytes()).hexdigest() != sources[f.name]:
        raise ValueError('Specificity matrix does not match release')
    audit = json.loads((data / 'scbasecountComparison.json').read_text())['geneMappingAudit']
    for path in [next(raw.glob('*.gene-filter.tsv')), raw / 'Homo_sapiens.gene_info.gz']:
        if hashlib.sha256(path.read_bytes()).hexdigest() != audit['raw_input_sha256'][path.name]:
            raise ValueError(f'Gene mapping input changed: {path.name}')
    matrix = pd.read_parquet(f)
    keep = pd.read_csv(next(raw.glob('*.gene-filter.tsv')), sep='\t').query('keep == 1')
    ids = pd.read_csv(raw / 'Homo_sapiens.gene_info.gz', sep='\t', usecols=['GeneID', 'Symbol'])
    symbols = ids.set_index('GeneID').loc[keep.gene, 'Symbol']
    if not symbols.is_unique or set(symbols) != set(matrix.index) or not matrix.index.is_unique:
        raise ValueError('Ambiguous atlas gene mapping')
    with gzip.open(root / 'backend/data/phenotypic_abnormality_ids.json.gz') as fh:
        active = set(json.load(fh)['ids'])
    edges = pd.read_csv(root / 'backend/data/phenotype_to_genes.tsv.gz', sep='\t',
                        usecols=['hpo_id', 'ncbi_gene_id']).drop_duplicates()
    edges = edges[edges.hpo_id.isin(active) & edges.ncbi_gene_id.isin(symbols.index)]
    genes = symbols.loc[sorted(edges.ncbi_gene_id.unique())]
    x = matrix.loc[genes].to_numpy(dtype=float)
    n = len(x)
    z = x - x.mean(axis=0)
    z /= np.linalg.norm(z, axis=0)
    if not np.isfinite(z).all():
        raise ValueError('Invalid specificity column')
    z = np.ascontiguousarray(z)
    groups = {key: genes.index.get_indexer(sorted(group.ncbi_gene_id))
              for key, group in edges.groupby('hpo_id') if 4 <= len(group) < n}
    k = np.array(list(map(len, groups.values())))
    sums = np.stack([z[g].sum(axis=0) for g in groups.values()])
    r = sums / np.sqrt(k * (1 - k / n))[:, None]
    p = 2 * t.sf(np.abs(r) * np.sqrt((n - 2) / (1 - r*r)), n - 2)
    q = false_discovery_control(p.ravel()).reshape(p.shape)
    positive = (q < .05) & (r > 0)
    print('genes, terms, populations, positive and negative pairs', n, *r.shape,
          positive.sum(), ((q < .05) & (r < 0)).sum(), flush=True)
    sizes, loc = np.unique(k, return_inverse=True)
    maxima = size_null(z, sizes, draws, 20261217)
    best = r.argmax(axis=1)
    empirical = (1 + (maxima[:, loc] >= sums.max(axis=1) - 1e-12).sum(axis=0)) / (1 + draws)
    adjusted = false_discovery_control(empirical)
    records = []
    for i, (hp, g) in enumerate(groups.items()):
        entry = index['phenotypes'].get(hp, {}).get('atlases', {})
        old = [v for a, v in entry.items() if a != CW]
        if positive[i].sum() != entry.get(CW, {}).get('positiveSignificant', 0):
            raise ValueError(f'Positive count mismatch for {hp}')
        j = best[i]
        if positive[i, j]:
            top = entry[CW]['top']
            if abs(r[i, matrix.columns.get_loc(top['cell'])] - top['estimate']) > 1e-6:
                raise ValueError(f'Bad coefficient for {hp}')
        # Delete the highest-specificity member from the set AND the reference universe.
        driver = g[z[g, j].argmax()]
        m = len(g) - 1
        a = z[driver, j]
        after = (sums[i, j] - a + m*a/(n-1)) / np.sqrt((1-a*a*n/(n-1))*m*(1-m/(n-1)))
        gain = positive[i, j] and not any(v['positiveSignificant'] for v in old)
        records.append(dict(hpo=hp, phenotype=terms[hp]['label'], genes=len(g),
                            gain=('previously_tested' if old else 'new_coverage') if gain else '',
                            positive_populations=int(positive[i].sum()), peak=matrix.columns[j],
                            beta=r[i,j], pair_q=q[i,j], highest_specificity_gene=genes.iloc[driver],
                            beta_after_deletion=after, max_p=empirical[i], term_BH=adjusted[i]))
    result = pd.DataFrame(records)
    result.to_csv(dest, sep='\t', index=False, float_format='%.10g')
    snapshot = dict(atlasHash=hashlib.sha256((data / 'atlasIndex.json').read_bytes()).hexdigest(),
                    draws=draws, seed=20261217, universe=n, tests=len(groups),
                    rows=result.set_index('hpo').drop(columns=['phenotype']).to_dict('index'))
    dest.with_suffix('.json').write_text(json.dumps(snapshot, allow_nan=False))
    for label, sub in result.groupby('gain'):
        print(label, len(sub), 'median genes', sub.genes.median(), 'maxP<.05', (sub.max_p < .05).sum(),
              'BH<.05', (sub.term_BH < .05).sum(), 'direction lost', (sub.beta_after_deletion <= 0).sum(),
              'halved', (sub.beta_after_deletion < sub.beta/2).sum())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('raw', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--draws', type=int, default=9999)
    args = parser.parse_args()
    run(args.root, args.raw, args.dest, args.draws)
