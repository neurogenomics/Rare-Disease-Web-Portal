import { publishComparison } from './publish_comparison.mjs';
// Large indexes are fetched as data, so they do not inflate the executable bundle.
import { copyFileSync, createReadStream, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { createGunzip } from 'node:zlib';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { resolve, sep } from 'node:path';
import { restoreSnapshots } from './restore_evidence_snapshots.mjs';
import { publishCellSnapshots } from './publish_cell_snapshots.mjs';

const digest = content => createHash('sha256').update(content).digest('hex');

async function restorePrioritisationArchive(bundleDir, sourceDir, destinationDir) {
  const frameworkPath = new URL('prioritisationFramework.json', sourceDir);
  const archivePath = new URL('prioritisation.ndjson.gz', bundleDir);
  if (!existsSync(frameworkPath) || !existsSync(archivePath)) return 0;

  const framework = JSON.parse(readFileSync(frameworkPath, 'utf8'));
  const expected = framework?.metadata?.publishedArchive;
  if (!expected || !expected.sha256 || !expected.shardCount) {
    throw new Error('prioritisationFramework.json is missing metadata.publishedArchive checksums');
  }

  const base = resolve(fileURLToPath(destinationDir));
  const stamp = new URL('.prioritisation-archive-sha256', destinationDir);
  const expectedFiles = [
    'prioritisation/index.json',
    'prioritisation/unmet_need.json',
    'prioritisation/research_priorities.json',
    ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').map(ch => `prioritisation/shard_${ch}.json`),
  ];

  if (existsSync(stamp) && (await readFile(stamp, 'utf8')).trim() === expected.sha256) {
    const allPresent = expectedFiles.every(rel => existsSync(resolve(base, rel)));
    if (allPresent) return expected.shardCount;
  }

  const hash = createHash('sha256');
  let compressedBytes = 0;
  for await (const block of createReadStream(archivePath)) {
    hash.update(block);
    compressedBytes += block.length;
  }
  const actualSha = hash.digest('hex');
  if (actualSha !== expected.sha256 || compressedBytes !== expected.bytes) {
    throw new Error(`Prioritisation archive checksum/size mismatch: expected ${expected.sha256} (${expected.bytes}B), got ${actualSha} (${compressedBytes}B)`);
  }

  const validPath = path => /^prioritisation\/[A-Za-z0-9_:.-]+\.json$/.test(path);
  const seen = new Set();
  let uncompressedBytes = 0;
  await mkdir(resolve(base, 'prioritisation'), { recursive: true });
  const lines = createInterface({ input: createReadStream(archivePath).pipe(createGunzip()), crlfDelay: Infinity });
  for await (const line of lines) {
    if (!line.trim()) continue;
    const record = JSON.parse(line);
    if (!validPath(record.path) || seen.has(record.path)) {
      throw new Error(`Invalid or duplicate prioritisation snapshot path: ${record.path}`);
    }
    const target = resolve(base, record.path);
    if (!target.startsWith(base + sep) || typeof record.content !== 'string' || digest(record.content) !== record.sha256) {
      throw new Error(`Invalid prioritisation snapshot checksum: ${record.path}`);
    }
    JSON.parse(record.content);
    uncompressedBytes += Buffer.byteLength(record.content, 'utf8');
    const temporary = target + '.tmp';
    await writeFile(temporary, record.content, 'utf8');
    await rename(temporary, target);
    seen.add(record.path);
  }
  if (seen.size !== expected.shardCount || uncompressedBytes !== expected.uncompressedBytes) {
    throw new Error(`Prioritisation archive count/bytes mismatch: got ${seen.size} shards (${uncompressedBytes}B)`);
  }
  await writeFile(stamp, expected.sha256 + '\n', 'utf8');
  return seen.size;
}

const root = new URL('../', import.meta.url);
const source = new URL('frontend/src/data/evidence/', root);
const destination = new URL('frontend/public/data/evidence/', root);
mkdirSync(destination, { recursive: true });
const bundleDir = new URL('data/evidence/published/', root);
if (existsSync(new URL('manifest.json', bundleDir))) await restoreSnapshots(bundleDir, destination);
const prioritisationShards = await restorePrioritisationArchive(bundleDir, source, destination);
const datasets = ['atlasIndex','genePhenotypes','hpoTerms','geneExpression','dosageEvidence','trialIndex','cellIndex','therapyBenchmark','vusPriorSummary','scbasecountComparison','mechanisticBenchmark'];
for (const name of datasets) {
  copyFileSync(new URL(name + '.json', source), new URL(name + '.json', destination));
}
const prioritisationSrc = new URL('prioritisationFramework.json', source);
const hasPrioritisationFramework = existsSync(prioritisationSrc);
if (hasPrioritisationFramework) {
  copyFileSync(prioritisationSrc, new URL('prioritisationFramework.json', destination));
}
copyFileSync(new URL('frontend/src/data/hpoSeverity.json', root), new URL('hpoSeverity.json', destination));
const associations = JSON.parse(readFileSync(new URL('genePhenotypes.json', source), 'utf8'));
const identifiers = {};
for (const [symbol, rows] of Object.entries(associations.genes)) {
  for (const row of rows) {
    if (identifiers[row.ncbi_gene_id] && identifiers[row.ncbi_gene_id] !== symbol) throw new Error('Ambiguous gene identifier');
    identifiers[row.ncbi_gene_id] = symbol;
  }
}
// Some therapeutic targets have expression/ClinVar coverage but no HPO export
// rows. Resolve only exact, unambiguous ClinVar gene symbol/id records; never
// infer IDs from names or genomic overlap.
for (const symbol of Object.keys(associations.genes)) {
  if (Object.values(identifiers).includes(symbol)) continue;
  const snapshot = JSON.parse(readFileSync(new URL(`variants/${symbol}.json`, destination), 'utf8'));
  const ids = new Set(snapshot.variants.flatMap(variant => (variant.genes || []).filter(gene => gene.symbol === symbol && /^\d+$/.test(gene.geneid || '')).map(gene => gene.geneid)));
  if (ids.size !== 1) throw new Error(`Missing or ambiguous ClinVar identity bridge for ${symbol}`);
  const [id] = ids;
  if (identifiers[id] && identifiers[id] !== symbol) throw new Error('Ambiguous gene identifier');
  identifiers[id] = symbol;
}
writeFileSync(new URL('geneIdentifiers.json', source), JSON.stringify(identifiers) + '\n');
copyFileSync(new URL('geneIdentifiers.json', source), new URL('geneIdentifiers.json', destination));
publishComparison(destination, new URL('data/evidence/raw/sensitivity.json', root));
const reverseRows = publishCellSnapshots(destination);
const discoveryStatus = existsSync(new URL('discovery/genes.json', destination))
  ? ' and genome-wide discovery snapshots'
  : '';
const prioritisationStatus = hasPrioritisationFramework
  ? ` + local prioritisationFramework.json${prioritisationShards > 0 ? ` (${prioritisationShards} shards)` : ''}`
  : ' (optional local prioritisationFramework.json absent — skipped cleanly)';
console.log(`Published ${datasets.length} evidence datasets, a ${Object.keys(identifiers).length}-gene identifier bridge, ${reverseRows.toLocaleString()} signed reverse cell rows (q < 0.05)${discoveryStatus}${prioritisationStatus}.`);
