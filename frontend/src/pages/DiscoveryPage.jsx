/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ConfigProvider, Drawer, Input, Layout, Popover, Select, Slider, Tooltip, theme as antdTheme } from 'antd';
import { buildExplorerHref } from '../lib/evidenceNavigation';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import { downloadData, formatQ } from '../lib/evidenceModel';
import { modalities } from '../lib/modalityModel';
import {
  ATLASES,
  CLINVAR_SCOPE,
  DEFAULT_DISCOVERY_QUERY,
  DISCOVERY_PRESETS,
  VARIANT_CLASS_LABELS,
  discoveryToCsv,
  discoveryToJson,
  getClinvarClassBreakdown,
  getTopAssociatedCells,
  parseDiscoveryParams,
  percentileFromCdf,
  queryDiscovery,
  serializeDiscoveryParams,
} from '../lib/discoveryModel';
import '../styles/discovery.css';

const PAGE_SIZE = 50;
const jsonCache = new Map();

function fetchCachedJson(url) {
  if (!jsonCache.has(url)) {
    const req = fetch(url)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
        return res.json();
      })
      .catch(err => {
        jsonCache.delete(url);
        throw err;
      });
    jsonCache.set(url, req);
  }
  return jsonCache.get(url);
}

const ATLAS_CARDS = [
  {
    id: 'DescartesHuman',
    title: 'DescartesHuman',
    sub: '77 fetal cell populations',
    count: '77',
    short: 'Descartes',
  },
  {
    id: 'HumanCellLandscape',
    title: 'HumanCellLandscape',
    sub: '124 adult & fetal populations',
    count: '124',
    short: 'HCL',
  },
  {
    id: 'CellWeaver_scBaseCount',
    title: 'CellWeaver scBaseCount',
    sub: '1,226 whole-body · 26.1M cells',
    count: '1,226',
    short: 'scBaseCount',
  },
];

const VARIANT_PILLS = [
  { key: 'any', label: 'Any' },
  { key: 'plof', label: 'pLoF' },
  { key: 'missense', label: 'Missense' },
  { key: 'splice', label: 'Splice' },
  { key: 'inframe', label: 'In-frame' },
  { key: 'structural_cnv', label: 'CNV' },
];

const MODALITY_GROUP_DEFS = [
  {
    label: 'Gene Addition & Replacement',
    ids: ['aav-addition', 'dual-aav', 'lentiviral-hsc', 'nonviral-dna', 'mrna-replacement'],
  },
  {
    label: 'RNA & Transcript Modulation',
    ids: [
      'aso-upregulation',
      'aso-splice-correction',
      'aso-exon-skipping',
      'aso-knockdown',
      'allele-selective',
      'rna-editing',
      'epigenetic-reactivation',
      'stop-readthrough',
    ],
  },
  {
    label: 'Genome Editing',
    ids: ['base-editing', 'prime-editing', 'nuclease-editing'],
  },
  {
    label: 'Protein, Cell & Pathway Therapies',
    ids: [
      'protein-replacement',
      'small-molecule',
      'cell-replacement',
      'substrate-reduction',
      'antibody-biologic',
      'hormone-metabolite',
    ],
  },
];

const POPULAR_HPO_IDS = [
  'HP:0001638',
  'HP:0001250',
  'HP:0000556',
  'HP:0005110',
  'HP:0001249',
  'HP:0001263',
  'HP:0000365',
  'HP:0001252',
  'HP:0001290',
  'HP:0001953',
];

const DOSAGE_LABELS = {
  0: '0 · No evidence',
  1: '1 · Little evidence',
  2: '2 · Emerging evidence',
  3: '3 · Sufficient evidence',
  30: '30 · Autosomal recessive',
  40: '40 · Dosage sensitivity unlikely',
};

function dosageText(score) {
  if (score == null) return 'Unassessed';
  return DOSAGE_LABELS[score] || String(score);
}

function gateVisualVariant(gate) {
  if (!gate) return 'unknown';
  if (gate.status === 'supported') return 'supported';
  if (gate.status === 'contradicted') return 'contradicted';
  if (gate.directionConcern || gate.dosageCaution) return 'concern';
  return 'unknown';
}

function gateShortStatus(gate) {
  if (!gate) return 'unknown';
  if (gate.status === 'supported') return 'supported';
  if (gate.status === 'contradicted') return 'contradicted';
  if (gate.directionConcern) return 'concern (unknown)';
  if (gate.dosageCaution) return 'caution (unknown)';
  return 'unknown';
}

function buildReciprocalLinks(row, query) {
  const ctx = new URLSearchParams();
  if (row.gene) ctx.set('gene', row.gene);
  if (query.hpo) ctx.set('hpo', query.hpo);
  if (query.atlas) ctx.set('atlas', query.atlas);
  if (query.cell) ctx.set('cell', query.cell);

  const links = [];
  if (query.hpo) {
    const p = new URLSearchParams(ctx);
    p.set('jump', query.hpo);
    if (query.atlas) p.set('db_type', query.atlas);
    links.push({ label: `Phenotype explorer (${query.hpo})`, to: `/phenotype?${p}`, internal: true });
  }
  if (query.cell && query.atlas) {
    const p = new URLSearchParams(ctx);
    p.set('jump', query.cell);
    p.set('db_type', query.atlas);
    links.push({ label: `Cell explorer (${query.cell})`, to: `/celltype?${p}`, internal: true });
  }
  if (row.ncbiGeneId) {
    const p = new URLSearchParams(ctx);
    p.set('jump', row.ncbiGeneId);
    if (query.atlas) p.set('db_type', query.atlas);
    links.push({ label: `Gene explorer (${row.gene})`, to: `/gene?${p}`, internal: true });
  }
  if (row.inPanel) {
    const vp = new URLSearchParams(ctx);
    vp.set('tab', 'variants');
    links.push({ label: 'Evidence: Variants tab', to: `/evidence?${vp}`, internal: true });

    const mp = new URLSearchParams(ctx);
    mp.set('tab', 'modalities');
    links.push({ label: 'Evidence: Modalities tab', to: `/evidence?${mp}`, internal: true });
  }
  const bm = new URLSearchParams();
  if (row.gene) bm.set('q', row.gene);
  if (query.atlas) bm.set('atlas', query.atlas);
  links.push({ label: `Therapy benchmark (${row.gene})`, to: `/benchmark?${bm}`, internal: true });
  if (row.ncbiGeneId) {
    links.push({
      label: `NCBI Gene (${row.ncbiGeneId}) ↗`,
      href: `https://www.ncbi.nlm.nih.gov/gene/${encodeURIComponent(row.ncbiGeneId)}`,
      internal: false,
    });
  }
  links.push({
    label: 'ClinVar gene search ↗',
    href: `https://www.ncbi.nlm.nih.gov/clinvar/?term=${encodeURIComponent(row.gene)}[gene]`,
    internal: false,
  });
  return links;
}

/* ======================================================
   SVG MINI-HISTOGRAM: LIVE AAV CARGO CDS DISTRIBUTION
   ====================================================== */
const HIST_BINS = 20;
const HIST_MAX_BP = 8000;
const HIST_BIN_WIDTH = HIST_MAX_BP / HIST_BINS;

function CargoCdsHistogram({ rows, capacityBp, overheadBp }) {
  const maxCdsBp = Math.max(0, capacityBp - overheadBp);

  const stats = useMemo(() => {
    const bins = new Array(HIST_BINS).fill(0);
    let fit = 0;
    let exceed = 0;
    let unknown = 0;
    for (let i = 0; i < rows.length; i += 1) {
      const cds = rows[i].cdsBp;
      if (!Number.isFinite(cds) || cds <= 0) {
        unknown += 1;
        continue;
      }
      if (cds <= maxCdsBp) fit += 1;
      else exceed += 1;
      const idx = Math.min(HIST_BINS - 1, Math.floor(cds / HIST_BIN_WIDTH));
      bins[idx] += 1;
    }
    const maxCount = Math.max(1, ...bins);
    return { bins, maxCount, fit, exceed, unknown };
  }, [rows, maxCdsBp]);

  const svgW = 280;
  const svgH = 60;
  const padTop = 14;
  const padBottom = 13;
  const plotH = svgH - padTop - padBottom;
  const barStep = svgW / HIST_BINS;
  const barW = Math.max(4, barStep - 2.5);
  const clampedThresh = Math.min(HIST_MAX_BP, Math.max(0, maxCdsBp));
  const threshX = (clampedThresh / HIST_MAX_BP) * svgW;
  const labelAnchor = threshX > svgW - 62 ? 'end' : threshX < 48 ? 'start' : 'middle';
  const labelX = threshX > svgW - 62 ? threshX - 4 : threshX < 48 ? threshX + 4 : threshX;

  return (
    <div className="disc-insight-card">
      <div className="disc-insight-head">
        <span className="disc-insight-title">AAV Cargo CDS Distribution</span>
        <span className="disc-insight-tag">
          max {(maxCdsBp / 1000).toFixed(1)} kb
        </span>
      </div>

      <svg
        className="disc-hist-svg"
        viewBox={`0 0 ${svgW} ${svgH}`}
        role="img"
        aria-label={`CDS length distribution across ${rows.length} genes against ${maxCdsBp} bp max CDS threshold`}
      >
        {/* Baseline */}
        <line x1={0} y1={padTop + plotH} x2={svgW} y2={padTop + plotH} stroke="#e2e8f0" strokeWidth="1" />

        {/* Histogram bars */}
        {stats.bins.map((count, i) => {
          const binStart = i * HIST_BIN_WIDTH;
          const binMid = binStart + HIST_BIN_WIDTH * 0.5;
          const fits = binMid <= maxCdsBp;
          const h = count > 0 ? Math.max(2.5, (count / stats.maxCount) * plotH) : 0;
          const x = i * barStep + 1;
          const y = padTop + plotH - h;
          return (
            <rect
              key={binStart}
              x={x}
              y={y}
              width={barW}
              height={h}
              rx={1.5}
              fill={fits ? '#10b981' : '#fb7185'}
              opacity={count > 0 ? (fits ? 0.88 : 0.72) : 0}
            >
              <title>
                {i === HIST_BINS - 1
                  ? `≥${(binStart / 1000).toFixed(1)} kb: ${count} genes`
                  : `${(binStart / 1000).toFixed(1)}–${((binStart + HIST_BIN_WIDTH) / 1000).toFixed(1)} kb: ${count} genes`}
              </title>
            </rect>
          );
        })}

        {/* Luminous dynamic threshold line */}
        <line
          x1={threshX}
          y1={padTop - 2}
          x2={threshX}
          y2={padTop + plotH + 1}
          stroke="#7c3aed"
          strokeWidth="1.8"
          strokeDasharray="3 2"
        />
        <circle cx={threshX} cy={padTop - 2} r={2.6} fill="#7c3aed" />
        <text
          x={labelX}
          y={9}
          textAnchor={labelAnchor}
          fill="#6d28d9"
          fontSize="9"
          fontWeight="700"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
        >
          {maxCdsBp > HIST_MAX_BP ? `>${HIST_MAX_BP / 1000} kb` : `${(maxCdsBp / 1000).toFixed(1)} kb`}
        </text>

        {/* X-axis ticks */}
        {[0, 2, 4, 6, 8].map(kb => {
          const x = (kb * 1000 / HIST_MAX_BP) * svgW;
          return (
            <text
              key={kb}
              x={kb === 0 ? 1 : kb === 8 ? svgW - 1 : x}
              y={svgH - 1}
              textAnchor={kb === 0 ? 'start' : kb === 8 ? 'end' : 'middle'}
              fill="#94a3b8"
              fontSize="8.5"
              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
            >
              {kb === 8 ? '8+kb' : `${kb}kb`}
            </text>
          );
        })}
      </svg>

      <div className="disc-insight-foot">
        <span>
          <strong style={{ color: '#059669' }}>{stats.fit.toLocaleString()}</strong> fit ·{' '}
          <strong style={{ color: '#be123c' }}>{stats.exceed.toLocaleString()}</strong> exceed
        </span>
        <span>{stats.unknown.toLocaleString()} unknown CDS</span>
      </div>
    </div>
  );
}

/* ======================================================
   DRAWER: TO-SCALE SVG AAV VECTOR CASSETTE SCHEMATIC
   ====================================================== */
function VectorCassetteSchematic({ cargo, geneSymbol }) {
  if (!cargo || cargo.cdsBp == null) {
    return (
      <div className="disc-schematic-card">
        <p className="disc-meta-sub" style={{ margin: 0 }}>
          Canonical CDS length is unavailable for <strong>{geneSymbol}</strong> (genomic span is never substituted for coding sequence length).
        </p>
      </div>
    );
  }

  const cap = Math.max(1, cargo.capacityBp || 4700);
  const cds = cargo.cdsBp;
  const overhead = Math.max(0, cargo.overheadBp || 0);
  const total = cargo.totalBp ?? (cds + overhead);
  const over = total > cap;

  const itrEach = overhead >= 290 ? 145 : Math.floor(overhead / 2);
  const regBp = Math.max(0, overhead - itrEach * 2);

  const svgW = 540;
  const svgH = 96;
  const padL = 8;
  const padR = 8;
  const trackW = svgW - padL - padR;
  const scaleMax = Math.max(cap, total) * 1.04;
  const px = bp => (bp / scaleMax) * trackW;

  const x5Itr = padL;
  const w5Itr = Math.max(itrEach > 0 ? 14 : 0, px(itrEach));
  const xReg = x5Itr + w5Itr;
  const wReg = Math.max(regBp > 0 ? 16 : 0, px(regBp));
  const xCds = xReg + wReg;
  const rawTotalPx = px(total);
  const w3Itr = Math.max(itrEach > 0 ? 14 : 0, px(itrEach));
  const wCds = Math.max(18, rawTotalPx - w5Itr - wReg - w3Itr);
  const x3Itr = xCds + wCds;
  const endX = Math.min(svgW - padR, x3Itr + w3Itr);
  const capX = padL + px(cap);

  const trackY = 30;
  const trackH = 30;

  return (
    <div className="disc-schematic-card">
      <svg
        className="disc-schematic-svg"
        viewBox={`0 0 ${svgW} ${svgH}`}
        role="img"
        aria-label={`Vector cassette schematic: 5' ITR, ${regBp} bp promoter/regulatory/polyA, ${cds} bp ${geneSymbol} CDS, 3' ITR = ${total} bp against ${cap} bp capacity`}
      >
        <defs>
          <pattern id="disc-over-hatch" width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
            <line x1="0" y1="0" x2="0" y2="6" stroke="#fda4af" strokeWidth="2" />
          </pattern>
        </defs>

        {/* Full capacity background rail */}
        <rect
          x={padL}
          y={trackY}
          width={Math.max(4, px(cap))}
          height={trackH}
          rx={6}
          fill="#ecfdf5"
          stroke="#a7f3d0"
          strokeWidth="1"
        />

        {/* Overflow zone highlight if total > cap */}
        {over && (
          <rect
            x={capX}
            y={trackY}
            width={Math.max(4, endX - capX)}
            height={trackH}
            rx={4}
            fill="url(#disc-over-hatch)"
            opacity={0.7}
          />
        )}

        {/* 5' ITR */}
        {w5Itr > 0 && (
          <g>
            <rect x={x5Itr} y={trackY} width={w5Itr} height={trackH} rx={4} fill="#0f172a" />
            {w5Itr >= 26 && (
              <text x={x5Itr + w5Itr / 2} y={trackY + 18} textAnchor="middle" fill="#e2e8f0" fontSize="8.5" fontWeight="700">
                5&apos;ITR
              </text>
            )}
          </g>
        )}

        {/* Promoter / Reg / PolyA */}
        {wReg > 0 && (
          <g>
            <rect x={xReg + 1} y={trackY} width={Math.max(2, wReg - 2)} height={trackH} rx={3} fill="#6366f1" />
            {wReg >= 58 && (
              <text x={xReg + wReg / 2} y={trackY + 18} textAnchor="middle" fill="#ffffff" fontSize="9.5" fontWeight="600">
                {wReg >= 112 ? `Promoter/Reg (${(regBp / 1000).toFixed(1)}k)` : 'Reg/PolyA'}
              </text>
            )}
          </g>
        )}

        {/* Gene CDS */}
        <g>
          <rect
            x={xCds + 1}
            y={trackY}
            width={Math.max(4, wCds - 2)}
            height={trackH}
            rx={3}
            fill={over ? '#e11d48' : '#059669'}
          />
          {wCds >= 54 && (
            <text x={xCds + wCds / 2} y={trackY + 18} textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="700" fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace">
              {wCds >= 120 ? `${geneSymbol} CDS · ${cds.toLocaleString()} bp` : `${(cds / 1000).toFixed(1)} kb`}
            </text>
          )}
        </g>

        {/* 3' ITR */}
        {w3Itr > 0 && (
          <g>
            <rect x={x3Itr + 1} y={trackY} width={Math.max(4, w3Itr - 1)} height={trackH} rx={4} fill="#0f172a" />
            {w3Itr >= 26 && (
              <text x={x3Itr + w3Itr / 2} y={trackY + 18} textAnchor="middle" fill="#e2e8f0" fontSize="8.5" fontWeight="700">
                3&apos;ITR
              </text>
            )}
          </g>
        )}

        {/* Capacity vertical marker */}
        <line
          x1={capX}
          y1={14}
          x2={capX}
          y2={trackY + trackH + 10}
          stroke="#7c3aed"
          strokeWidth="2"
          strokeDasharray="4 2"
        />
        <circle cx={capX} cy={14} r={3} fill="#7c3aed" />
        <text
          x={capX > svgW - 115 ? capX - 6 : capX + 6}
          y={16}
          textAnchor={capX > svgW - 115 ? 'end' : 'start'}
          fill="#6d28d9"
          fontSize="10"
          fontWeight="700"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
        >
          Capacity: {(cap / 1000).toFixed(1)} kb
        </text>

        {/* Bottom status readout */}
        <text
          x={padL}
          y={84}
          fill={over ? '#be123c' : '#059669'}
          fontSize="10.5"
          fontWeight="700"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
        >
          {over
            ? `Exceeds capacity by ${Math.abs(cargo.headroomBp).toLocaleString()} bp`
            : `+${cargo.headroomBp.toLocaleString()} bp headroom remaining`}
        </text>
        <text
          x={svgW - padR}
          y={84}
          textAnchor="end"
          fill="#64748b"
          fontSize="10"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
        >
          Total {total.toLocaleString()} / {cap.toLocaleString()} bp
        </text>
      </svg>

      <div className="disc-schematic-stats">
        <span>
          CDS: <strong>{cds.toLocaleString()} bp</strong>
          {cargo.transcript ? ` (${cargo.transcript})` : ''}
        </span>
        <span>
          Overhead: <strong>{overhead.toLocaleString()} bp</strong> (ITRs + reg/polyA)
        </span>
        {cargo.cdsSource && (
          <span className="disc-mono">{cargo.cdsSource}</span>
        )}
      </div>
    </div>
  );
}

/* ======================================================
   DRAWER: TOP-10 CELL-TYPE EXPRESSION SPECIFICITY CHART
   ====================================================== */
function TopCellExpressionChart({ expressionData, geneIndex, activeCell, atlasName, onSelectCell }) {
  const chartData = useMemo(() => {
    if (!expressionData || !Number.isInteger(geneIndex) || geneIndex < 0) return null;
    const specRow = expressionData.s?.[geneIndex];
    const cells = expressionData.cells || [];
    if (!Array.isArray(specRow) || !cells.length) return null;

    const specScale = expressionData.metadata?.specScale || 10000;
    const pctRow = expressionData.p?.[geneIndex];
    const pctScale = expressionData.metadata?.pctScale || 1000;
    const cdf = expressionData.cdf;

    const entries = [];
    for (let i = 0; i < cells.length; i += 1) {
      const raw = specRow[i];
      if (!Number.isFinite(raw) || raw <= 0) continue;
      let pct = null;
      if (Array.isArray(pctRow) && Number.isFinite(pctRow[i])) {
        pct = (pctRow[i] / pctScale) * 100;
      } else if (Array.isArray(cdf?.[i])) {
        pct = percentileFromCdf(raw, cdf[i]);
      }
      entries.push({
        cell: cells[i],
        specificity: raw / specScale,
        percentile: pct,
      });
    }

    entries.sort((a, b) => b.specificity - a.specificity || a.cell.localeCompare(b.cell));
    const top10 = entries.slice(0, 10).map((e, idx) => ({ ...e, rank: idx + 1 }));
    const maxSpec = top10[0]?.specificity || 0.0001;

    let extraActive = null;
    if (activeCell && !top10.some(e => e.cell === activeCell)) {
      const activeIdx = entries.findIndex(e => e.cell === activeCell);
      if (activeIdx >= 0) {
        extraActive = { ...entries[activeIdx], rank: activeIdx + 1 };
      } else if (cells.includes(activeCell)) {
        extraActive = { cell: activeCell, specificity: 0, percentile: 0, rank: null };
      }
    }

    return { top10, extraActive, maxSpec, totalNonZero: entries.length, totalCells: cells.length };
  }, [expressionData, geneIndex, activeCell]);

  if (!expressionData) {
    return <p className="disc-meta-sub">Expression matrix loading or unavailable for {atlasName}.</p>;
  }
  if (!chartData || chartData.top10.length === 0) {
    return <p className="disc-meta-sub">Zero non-zero specificity entries recorded for this gene in {atlasName}.</p>;
  }

  const renderRow = item => {
    const isActive = activeCell === item.cell;
    const pctW = Math.max(2, (item.specificity / chartData.maxSpec) * 100);
    return (
      <button
        key={item.cell}
        type="button"
        className={`disc-expr-row${isActive ? ' is-active' : ''}`}
        onClick={() => onSelectCell(item.cell)}
        title={`${item.cell} — specificity ${item.specificity.toFixed(4)}${item.percentile != null ? ` (${item.percentile.toFixed(1)}th pct)` : ''}. Click to filter by this cell.`}
      >
        <span className="disc-expr-cell">
          {item.rank ? `#${item.rank} ` : ''}{item.cell}
        </span>
        <div className="disc-expr-track">
          <div className="disc-expr-fill" style={{ width: `${pctW}%` }} />
        </div>
        <span className="disc-expr-val">
          {item.specificity.toFixed(3)}
          {item.percentile != null ? ` · ${item.percentile.toFixed(0)}%` : ''}
        </span>
      </button>
    );
  };

  return (
    <div>
      <p className="disc-meta-sub" style={{ margin: '0 0 8px' }}>
        Top {chartData.top10.length} of {chartData.totalCells.toLocaleString()} populations in <strong>{atlasName}</strong> ({chartData.totalNonZero.toLocaleString()} non-zero). Click any bar to set target cell.
      </p>
      <div className="disc-expr-chart">
        {chartData.top10.map(renderRow)}
        {chartData.extraActive && (
          <>
            <div className="disc-expr-divider" />
            {renderRow(chartData.extraActive)}
          </>
        )}
      </div>
    </div>
  );
}

/* ======================================================
   MAIN DISCOVERY WORKBENCH PAGE
   ====================================================== */
export default function DiscoveryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useMemo(() => parseDiscoveryParams(searchParams), [searchParams]);

  const [genesData, setGenesData] = useState(null);
  const [hpoGenesData, setHpoGenesData] = useState(null);
  const [hpoTermsData, setHpoTermsData] = useState(null);
  const [atlasIndexData, setAtlasIndexData] = useState(null);
  const [expressionSnapshot, setExpressionData] = useState(null);
  const expressionData = expressionSnapshot?.metadata?.atlas === query.atlas ? expressionSnapshot : null;
  const [associations, setAssociations] = useState(null);
  const associationRows = associations?.hpo_id === query.hpo ? associations.rows : null;
  const [loadingCore, setLoadingCore] = useState(true);
  const [loadingExpr, setLoadingExpr] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [page, setPage] = useState(1);
  const [copyStatus, setCopyStatus] = useState('');
  const [hpoSearch, setHpoSearch] = useState('');
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  // Smooth live slider drafts (updates histogram & table immediately while dragging)
  const [draftAavCap, setDraftAavCap] = useState(query.aavCapacityBp);
  const [draftOverhead, setDraftOverhead] = useState(query.cassetteOverheadBp);
  const [draftMinPct, setDraftMinPct] = useState(query.minPercentile);

  useEffect(() => { setDraftAavCap(query.aavCapacityBp); }, [query.aavCapacityBp]);
  useEffect(() => { setDraftOverhead(query.cassetteOverheadBp); }, [query.cassetteOverheadBp]);
  useEffect(() => { setDraftMinPct(query.minPercentile); }, [query.minPercentile]);

  const advancedActiveCount = useMemo(() => {
    let n = 0;
    if (query.minPercentile !== DEFAULT_DISCOVERY_QUERY.minPercentile) n += 1;
    if (query.minStars !== DEFAULT_DISCOVERY_QUERY.minStars) n += 1;
    if (query.cargoFilter !== 'all') n += 1;
    if (query.dosageFilter !== 'all') n += 1;
    if (query.cellFilter !== 'all') n += 1;
    if (query.variantFilter !== 'all') n += 1;
    if (query.panelOnly) n += 1;
    if (query.search) n += 1;
    return n;
  }, [query]);

  const [advOpen, setAdvOpen] = useState(() => advancedActiveCount > 0);

  useEffect(() => {
    document.title = 'Rare Disease Celltyping Portal · Gene Discovery';
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingCore(true);
    setLoadError('');
    Promise.all([
      fetchCachedJson('/data/evidence/discovery/genes.json'),
      fetchCachedJson('/data/evidence/discovery/hpoGenes.json'),
      fetchCachedJson('/data/evidence/hpoTerms.json'),
      fetchCachedJson('/data/evidence/atlasIndex.json'),
    ])
      .then(([genes, hpoGenes, hpoTerms, atlasIndex]) => {
        if (!active) return;
        setGenesData(genes);
        setHpoGenesData(hpoGenes);
        setHpoTermsData(hpoTerms);
        setAtlasIndexData(atlasIndex);
        setLoadingCore(false);
      })
      .catch(err => {
        if (!active) return;
        setLoadError(err.message || 'Unable to load discovery datasets.');
        setLoadingCore(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingExpr(true);
    fetchCachedJson(`/data/evidence/discovery/expression_${query.atlas}.json`)
      .then(data => {
        if (!active) return;
        setExpressionData(data);
        setLoadingExpr(false);
      })
      .catch(() => {
        if (!active) return;
        setExpressionData(null);
        setLoadingExpr(false);
      });
    return () => { active = false; };
  }, [query.atlas]);

  useEffect(() => {
    let active = true;
    const entry = query.hpo ? atlasIndexData?.phenotypes?.[query.hpo] : null;
    const assocFile = query.atlas === 'CellWeaver_scBaseCount' ? entry?.scbasecountFile : entry?.file;
    if (!assocFile || !entry.atlases[query.atlas]) {
      setAssociations(null);
      return undefined;
    }
    fetchCachedJson(assocFile)
      .then(data => {
        if (!active) return;
        setAssociations(Array.isArray(data?.rows) ? data : null);
      })
      .catch(() => {
        if (!active) return;
        setAssociations(null);
      });
    return () => { active = false; };
  }, [query.hpo, query.atlas, atlasIndexData]);

  useEffect(() => {
    setPage(1);
  }, [
    query.hpo,
    query.atlas,
    query.cell,
    query.minPercentile,
    query.modalityId,
    query.aavCapacityBp,
    query.cassetteOverheadBp,
    query.variantClass,
    query.minStars,
    query.panelOnly,
    query.cargoFilter,
    query.dosageFilter,
    query.cellFilter,
    query.variantFilter,
    query.search,
  ]);

  const updateQuery = (updates, replace = false) => {
    const next = { ...query, ...updates };
    if (updates.atlas && updates.atlas !== query.atlas && !Object.hasOwn(updates, 'cell')) {
      next.cell = '';
    }
    setSearchParams(serializeDiscoveryParams(next), { replace });
  };

  const applyPreset = preset => {
    setSearchParams(serializeDiscoveryParams(preset.query));
  };

  // Effective live query incorporates smooth slider drags immediately
  const effectiveQuery = useMemo(() => ({
    ...query,
    aavCapacityBp: draftAavCap,
    cassetteOverheadBp: draftOverhead,
    minPercentile: draftMinPct,
  }), [query, draftAavCap, draftOverhead, draftMinPct]);

  // Indexed HPO terms for instant searchable Ant Select
  const indexedHpoTerms = useMemo(() => {
    const terms = hpoTermsData?.terms;
    if (!terms) return [];
    const list = [];
    for (const [id, term] of Object.entries(terms)) {
      if (term.obsolete || term.isPhenotypicAbnormality !== true) continue;
      list.push({
        id,
        label: term.label,
        lowerId: id.toLowerCase(),
        lowerLabel: term.label.toLowerCase(),
        lowerSyns: Array.isArray(term.synonyms) ? term.synonyms.map(s => s.toLowerCase()) : [],
      });
    }
    return list;
  }, [hpoTermsData]);

  const hpoSelectOptions = useMemo(() => {
    const q = hpoSearch.trim().toLowerCase();
    const out = [];
    const seen = new Set();

    const pushTerm = item => {
      if (!item || seen.has(item.id)) return;
      seen.add(item.id);
      out.push({
        value: item.id,
        label: `${item.label} · ${item.id}`,
      });
    };

    if (query.hpo && hpoTermsData?.terms?.[query.hpo]) {
      pushTerm({ id: query.hpo, label: hpoTermsData.terms[query.hpo].label });
    }

    if (!q) {
      for (const popId of POPULAR_HPO_IDS) {
        const term = hpoTermsData?.terms?.[popId];
        if (term && !term.obsolete) pushTerm({ id: popId, label: term.label });
      }
      for (let i = 0; i < indexedHpoTerms.length && out.length < 50; i += 1) {
        pushTerm(indexedHpoTerms[i]);
      }
      return out;
    }

    for (let i = 0; i < indexedHpoTerms.length && out.length < 60; i += 1) {
      const item = indexedHpoTerms[i];
      if (
        item.lowerId.includes(q)
        || item.lowerLabel.includes(q)
        || item.lowerSyns.some(s => s.includes(q))
      ) {
        pushTerm(item);
      }
    }
    return out;
  }, [hpoSearch, indexedHpoTerms, query.hpo, hpoTermsData]);

  // Grouped 22 Modality Select Options
  const groupedModalityOptions = useMemo(() => {
    const byId = new Map(modalities.map(m => [m.id, m]));
    const used = new Set();
    const groups = MODALITY_GROUP_DEFS.map(group => {
      const opts = group.ids
        .map(id => byId.get(id))
        .filter(Boolean)
        .map(m => {
          used.add(m.id);
          return { value: m.id, label: m.label };
        });
      return { label: group.label, options: opts };
    }).filter(g => g.options.length > 0);

    const remaining = modalities.filter(m => !used.has(m.id)).map(m => ({ value: m.id, label: m.label }));
    if (remaining.length) {
      groups.push({ label: 'Other Modalities', options: remaining });
    }
    return groups;
  }, []);

  const topCells = useMemo(
    () => getTopAssociatedCells(associationRows, query.atlas, 12),
    [associationRows, query.atlas],
  );

  const atlasCells = useMemo(() => expressionData?.cells || [], [expressionData]);

  const cellSelectOptions = useMemo(() => {
    const groups = [];
    const topSet = new Set();
    if (topCells.length > 0) {
      groups.push({
        label: 'Top associated cells (q < 0.05)',
        options: topCells.map(item => {
          topSet.add(item.cell);
          return {
            value: item.cell,
            searchText: item.cell.toLowerCase(),
            label: (
              <span className="disc-rail-select-opt">
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.cell}</span>
                <span className="disc-rail-select-q">q={formatQ(item.q)}</span>
              </span>
            ),
          };
        }),
      });
    }
    const otherCells = atlasCells.filter(c => !topSet.has(c));
    if (otherCells.length > 0) {
      groups.push({
        label: `All ${query.atlas} cells (${atlasCells.length.toLocaleString()})`,
        options: otherCells.map(cell => ({
          value: cell,
          searchText: cell.toLowerCase(),
          label: cell,
        })),
      });
    }
    return groups;
  }, [topCells, atlasCells, query.atlas]);

  // Symbol -> index map for Top-10 cell specificity chart in Drawer
  const geneIndexMap = useMemo(() => {
    const map = new Map();
    const list = genesData?.genes || [];
    for (let i = 0; i < list.length; i += 1) {
      map.set(list[i].g.toUpperCase(), i);
    }
    return map;
  }, [genesData]);

  const result = useMemo(() => {
    if (!genesData || !hpoGenesData) {
      return {
        query: effectiveQuery,
        modality: modalities[0],
        rows: [],
        counts: { universeGenes: 0, hpoMatchedGenes: 0, evaluated: 0, supported: 0, insufficient_evidence: 0, contradicted: 0 },
        clinvarScope: CLINVAR_SCOPE,
      };
    }
    return queryDiscovery({ genesData, hpoGenesData, expressionData, query: effectiveQuery });
  }, [genesData, hpoGenesData, expressionData, effectiveQuery]);

  // Live insight summaries (Gate Readiness + ClinVar Class Mix)
  const insightStats = useMemo(() => {
    let supported = 0;
    let concern = 0;
    let unknown = 0;
    let contradicted = 0;
    let plof = 0;
    let missense = 0;
    let splice = 0;
    let vus = 0;

    const stars = effectiveQuery.minStars >= 2 ? 2 : effectiveQuery.minStars >= 1 ? 1 : 0;

    for (let i = 0; i < result.rows.length; i += 1) {
      const r = result.rows[i];
      if (r.overallStatus === 'supported') supported += 1;
      else if (r.overallStatus === 'contradicted') contradicted += 1;
      else if (r.gates.mechanism.directionConcern || r.gates.dosageSafety.dosageCaution) concern += 1;
      else unknown += 1;

      const cv = r.clinvar;
      if (cv?.plp) {
        const arr = stars === 2 ? cv.plp.c2 : stars === 1 ? cv.plp.c1 : cv.plp.c;
        if (Array.isArray(arr)) {
          plof += arr[0] || 0;
          missense += arr[1] || 0;
          splice += arr[2] || 0;
        }
      }
      if (cv?.vus?.t) vus += cv.vus.t;
    }

    const totalPlpClasses = Math.max(1, plof + missense + splice);
    return {
      total: result.rows.length,
      supported,
      concern,
      unknown,
      contradicted,
      plof,
      missense,
      splice,
      vus,
      plofPct: (plof / totalPlpClasses) * 100,
      missensePct: (missense / totalPlpClasses) * 100,
      splicePct: (splice / totalPlpClasses) * 100,
    };
  }, [result.rows, effectiveQuery.minStars]);

  // Ribbon max -log10(q) for inline bar scaling
  const maxNegLogQ = useMemo(() => {
    let mx = 1.5;
    for (let i = 0; i < topCells.length; i += 1) {
      const qVal = Math.max(1e-300, topCells[i].q);
      const nlq = -Math.log10(qVal);
      if (nlq > mx) mx = nlq;
    }
    return mx;
  }, [topCells]);

  const selectedRow = useMemo(() => {
    if (!query.gene) return null;
    const upper = query.gene.toUpperCase();
    return result.rows.find(r => r.gene.toUpperCase() === upper) || null;
  }, [query.gene, result.rows]);

  const selectedGeneIndex = useMemo(() => {
    if (!selectedRow) return -1;
    return geneIndexMap.get(selectedRow.gene.toUpperCase()) ?? -1;
  }, [selectedRow, geneIndexMap]);

  const totalPages = Math.max(1, Math.ceil(result.rows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = useMemo(
    () => result.rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [result.rows, safePage],
  );

  const hpoLabel = query.hpo ? (hpoTermsData?.terms?.[query.hpo]?.label || query.hpo) : null;
  const activeAtlasMeta = ATLAS_CARDS.find(a => a.id === query.atlas) || ATLAS_CARDS[0];
  const maxCdsBp = Math.max(0, draftAavCap - draftOverhead);

  const copyShareUrl = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopyStatus('URL copied');
    } catch {
      setCopyStatus('Copy URL from address bar');
    }
    setTimeout(() => setCopyStatus(''), 3000);
  };

  const exportCsv = () => {
    const slug = (query.hpo || 'indexed-genes').replace(':', '_');
    downloadData(`discovery-${slug}-${query.modalityId}.csv`, discoveryToCsv(result.rows, effectiveQuery), 'text/csv;charset=utf-8');
  };

  const exportJson = () => {
    const slug = (query.hpo || 'indexed-genes').replace(':', '_');
    downloadData(`discovery-${slug}-${query.modalityId}.json`, discoveryToJson(result, genesData?.metadata?.counts || {}));
  };

  const activePresetId = useMemo(() => {
    const currentStr = serializeDiscoveryParams({ ...query, gene: '' }).toString();
    const match = DISCOVERY_PRESETS.find(p => serializeDiscoveryParams(p.query).toString() === currentStr);
    return match?.id || null;
  }, [query]);

  const resetAll = () => {
    setHpoSearch('');
    setSearchParams(serializeDiscoveryParams(DEFAULT_DISCOVERY_QUERY));
  };

  const epistemicContent = (
    <div className="disc-scope-popover">
      <strong>3-State Gate &amp; Provenance Invariants</strong>
      <ul>
        <li>
          <strong>Unknown ≠ pass or fail:</strong> Missing or uncurated evidence stays <em>unknown</em> and is never promoted to supported or contradicted.
        </li>
        <li>
          <strong>Gene-scoped ClinVar:</strong> Counts are stamped <span className="disc-mono">{CLINVAR_SCOPE}</span> and never assign variants to the chosen HPO phenotype; zero LoF records never proves LoF cannot cause disease.
        </li>
        <li>
          <strong>Canonical CDS only:</strong> Missing MANE/canonical CDS remains unknown (genomic span is never substituted).
        </li>
        <li>
          <strong>ClinGen dosage:</strong> Only TS=3 flags overexpression risk (contradicted) and TS=40 supports tolerance; 0/1/2/30/unassessed stay unknown.
        </li>
        <li>
          <strong>Strictly lexicographic order:</strong> Fewest contradicted gates → most supported gates → cell percentile → ClinVar P/LP count → CDS length → gene symbol. No fabricated probabilities.
        </li>
      </ul>
    </div>
  );

  // Reusable Query Rail body (rendered in sticky desktop rail AND mobile Drawer)
  const renderQueryRail = () => (
    <ConfigProvider
      theme={{
        algorithm: antdTheme.darkAlgorithm,
        token: {
          colorPrimary: '#8b5cf6',
          colorBgContainer: '#1e293b',
          colorBgElevated: '#1e293b',
          colorBorder: 'rgba(148, 163, 184, 0.24)',
          colorText: '#f1f5f9',
          colorTextPlaceholder: '#94a3b8',
          borderRadius: 8,
        },
      }}
    >
      <div className="disc-rail-inner">
        <div className="disc-rail-head">
          <div className="disc-rail-title-wrap">
            <span className="disc-rail-eyebrow">Query Builder</span>
            <h1 className="disc-rail-title">Gene Discovery</h1>
          </div>
          <button type="button" className="disc-rail-reset" onClick={resetAll}>
            Reset
          </button>
        </div>

        {/* 1. 3-Atlas Tactile Card Switcher */}
        <div className="disc-rail-section">
          <div className="disc-rail-label">
            <span>Single-Cell Atlas</span>
            <span className="disc-rail-label-meta">3 atlases</span>
          </div>
          <div className="disc-atlas-cards" role="radiogroup" aria-label="Single-cell atlas">
            {ATLAS_CARDS.filter(a => ATLASES.includes(a.id)).map(atlas => {
              const active = query.atlas === atlas.id;
              return (
                <button
                  key={atlas.id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  className={`disc-atlas-card${active ? ' is-active' : ''}`}
                  onClick={() => updateQuery({ atlas: atlas.id, cell: '' })}
                >
                  <span className="disc-atlas-card-left">
                    <span className="disc-atlas-dot" aria-hidden="true" />
                    <span style={{ minWidth: 0 }}>
                      <div className="disc-atlas-name">{atlas.title}</div>
                      <div className="disc-atlas-sub">{atlas.sub}</div>
                    </span>
                  </span>
                  <span className="disc-atlas-count">{atlas.count}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* 2. Searchable Phenotype (HPO) Select */}
        <div className="disc-rail-section">
          <label className="disc-rail-label" htmlFor="disc-hpo-select">
            <span>Phenotype (HPO)</span>
            <span className="disc-rail-label-meta">
              {hpoGenesData ? `${hpoGenesData.metadata.hpoCount.toLocaleString()} terms` : 'loading…'}
            </span>
          </label>
          <Select
            id="disc-hpo-select"
            showSearch
            allowClear
            size="middle"
            style={{ width: '100%' }}
            placeholder="All 5,285 indexed HPO genes"
            value={query.hpo || undefined}
            filterOption={false}
            onSearch={setHpoSearch}
            onChange={val => {
              setHpoSearch('');
              updateQuery({ hpo: val || '', gene: '' });
            }}
            options={hpoSelectOptions}
            notFoundContent={hpoTermsData ? 'No active clinical HPO term found' : 'Loading HPO terms…'}
          />
        </div>

        {/* 3. Searchable Target Cell Type Select */}
        <div className="disc-rail-section">
          <label className="disc-rail-label" htmlFor="disc-cell-select">
            <span>Target Cell Type</span>
            <span className="disc-rail-label-meta">
              {loadingExpr ? 'loading…' : `${atlasCells.length.toLocaleString()} cells`}
            </span>
          </label>
          <Select
            id="disc-cell-select"
            showSearch
            allowClear
            size="middle"
            style={{ width: '100%' }}
            placeholder="Any cell (cell gate unknown)"
            loading={loadingExpr}
            value={query.cell || undefined}
            options={cellSelectOptions}
            filterOption={(input, option) => {
              if (!option || option.options) return false;
              const hay = option.searchText || String(option.value || '').toLowerCase();
              return hay.includes(input.trim().toLowerCase());
            }}
            onChange={val => updateQuery({ cell: val || '' })}
            notFoundContent={loadingExpr ? 'Loading atlas cells…' : 'No matching cell population'}
          />
        </div>

        {/* 4. Grouped Modality Family Select (22 families) */}
        <div className="disc-rail-section">
          <label className="disc-rail-label" htmlFor="disc-modality-select">
            <span>Modality Family</span>
            <span className="disc-rail-label-meta">{modalities.length} families</span>
          </label>
          <Select
            id="disc-modality-select"
            showSearch
            size="middle"
            style={{ width: '100%' }}
            value={query.modalityId}
            options={groupedModalityOptions}
            optionFilterProp="label"
            onChange={val => updateQuery({ modalityId: val })}
          />
        </div>

        {/* 5. Tactile Pill Selector for ClinVar Variant Class */}
        <div className="disc-rail-section">
          <div className="disc-rail-label">
            <span>ClinVar Variant Class</span>
            <span className="disc-rail-label-meta">gene-scoped</span>
          </div>
          <div className="disc-vclass-grid" role="radiogroup" aria-label="ClinVar P/LP variant class">
            {VARIANT_PILLS.map(pill => {
              const active = query.variantClass === pill.key;
              return (
                <button
                  key={pill.key}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  title={VARIANT_CLASS_LABELS[pill.key]}
                  className={`disc-vclass-pill${active ? ' is-active' : ''}`}
                  onClick={() => updateQuery({ variantClass: pill.key })}
                >
                  {pill.label}
                </button>
              );
            })}
          </div>
          {query.variantClass === 'other' && (
            <button
              type="button"
              className="disc-vclass-pill is-active"
              onClick={() => updateQuery({ variantClass: 'any' })}
              title="Click to reset to Any variant class"
            >
              Other / UTR / non-coding ✕
            </button>
          )}
        </div>

        {/* 6. Interactive AAV Cassette Budget Sliders */}
        <div className="disc-budget-box">
          <div className="disc-budget-head">
            <span className="disc-rail-label" style={{ margin: 0 }}>AAV Cassette Budget</span>
            <span className={`disc-max-cds-badge${maxCdsBp < 1500 ? ' is-tight' : ''}`}>
              max CDS {maxCdsBp.toLocaleString()} bp
            </span>
          </div>

          <div className="disc-slider-row">
            <div className="disc-slider-meta">
              <span>Vector capacity</span>
              <strong>{draftAavCap.toLocaleString()} bp</strong>
            </div>
            <Slider
              min={Math.min(2000, draftAavCap)}
              max={Math.max(10000, draftAavCap)}
              step={100}
              value={draftAavCap}
              marks={{ 2000: '2k', 4700: '4.7k', 7500: '7.5k', 10000: '10k' }}
              tooltip={{ formatter: v => `${v.toLocaleString()} bp` }}
              onChange={v => setDraftAavCap(v)}
              onChangeComplete={v => updateQuery({ aavCapacityBp: v }, true)}
            />
          </div>

          <div className="disc-slider-row">
            <div className="disc-slider-meta">
              <span>Cassette overhead (ITR + reg)</span>
              <strong>{draftOverhead.toLocaleString()} bp</strong>
            </div>
            <Slider
              min={0}
              max={Math.max(4000, draftOverhead)}
              step={100}
              value={draftOverhead}
              marks={{ 0: '0', 1500: '1.5k', 3000: '3k', 4000: '4k' }}
              tooltip={{ formatter: v => `${v.toLocaleString()} bp` }}
              onChange={v => setDraftOverhead(v)}
              onChangeComplete={v => updateQuery({ cassetteOverheadBp: v }, true)}
            />
          </div>
        </div>

        {/* 7. Collapsible Advanced Gates & Filters */}
        <div className="disc-rail-section">
          <button
            type="button"
            className="disc-adv-toggle"
            aria-expanded={advOpen}
            onClick={() => setAdvOpen(o => !o)}
          >
            <span>Advanced Gates &amp; Filters</span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              {advancedActiveCount > 0 && <span className="disc-adv-badge">{advancedActiveCount}</span>}
              <span style={{ color: '#94a3b8', fontSize: 11 }}>{advOpen ? '▴' : '▾'}</span>
            </span>
          </button>

          {advOpen && (
            <div className="disc-adv-panel">
              <div className="disc-rail-section">
                <label className="disc-rail-label" htmlFor="disc-gene-search">
                  <span>Search Gene / NCBI / OMIM</span>
                </label>
                <Input
                  id="disc-gene-search"
                  allowClear
                  size="small"
                  placeholder="SCN1A, 6323, OMIM:607208"
                  value={query.search}
                  onChange={e => updateQuery({ search: e.target.value }, true)}
                />
              </div>

              <div className="disc-slider-row">
                <div className="disc-slider-meta">
                  <span>Min cell specificity</span>
                  <strong>≥ {draftMinPct}th pct</strong>
                </div>
                <Slider
                  min={0}
                  max={100}
                  step={5}
                  value={draftMinPct}
                  marks={{ 0: '0', 50: '50', 75: '75', 100: '100' }}
                  onChange={v => setDraftMinPct(v)}
                  onChangeComplete={v => updateQuery({ minPercentile: v }, true)}
                />
              </div>

              <div className="disc-rail-section">
                <div className="disc-rail-label">
                  <span>ClinVar Min Review Stars</span>
                </div>
                <div className="disc-stars-row">
                  {[
                    { v: 0, lbl: '0+★ Any' },
                    { v: 1, lbl: '1+★ Crit.' },
                    { v: 2, lbl: '2+★ Panel' },
                  ].map(st => (
                    <button
                      key={st.v}
                      type="button"
                      className={`disc-vclass-pill${query.minStars === st.v ? ' is-active' : ''}`}
                      onClick={() => updateQuery({ minStars: st.v })}
                    >
                      {st.lbl}
                    </button>
                  ))}
                </div>
              </div>

              <div className="disc-rail-section">
                <label className="disc-rail-label" htmlFor="disc-cargo-gate-select">
                  <span>Cargo Gate Filter</span>
                </label>
                <Select
                  id="disc-cargo-gate-select"
                  size="small"
                  style={{ width: '100%' }}
                  value={query.cargoFilter}
                  onChange={val => updateQuery({ cargoFilter: val })}
                  options={[
                    { value: 'all', label: 'All cargo states' },
                    { value: 'supported', label: 'Supported (fits budget)' },
                    { value: 'unknown', label: 'Unknown (missing CDS / non-AAV)' },
                    { value: 'contradicted', label: 'Contradicted (exceeds budget)' },
                  ]}
                />
              </div>

              <div className="disc-rail-section">
                <label className="disc-rail-label" htmlFor="disc-dosage-gate-select">
                  <span>ClinGen Dosage Gate</span>
                </label>
                <Select
                  id="disc-dosage-gate-select"
                  size="small"
                  style={{ width: '100%' }}
                  value={query.dosageFilter}
                  onChange={val => updateQuery({ dosageFilter: val })}
                  options={[
                    { value: 'all', label: 'All dosage states' },
                    { value: 'supported', label: 'Supported (score 40)' },
                    { value: 'unknown', label: 'Unknown (0/1/2/30/unassessed)' },
                    { value: 'contradicted', label: 'Contradicted (score 3 risk)' },
                  ]}
                />
              </div>

              <div className="disc-rail-checks">
                <label className="disc-rail-check">
                  <input
                    type="checkbox"
                    checked={query.panelOnly}
                    onChange={e => updateQuery({ panelOnly: e.target.checked })}
                  />
                  <span>Curated 103-gene panel only</span>
                </label>
                <label className={`disc-rail-check${!query.cell ? ' is-disabled' : ''}`}>
                  <input
                    type="checkbox"
                    checked={query.cellFilter === 'supported'}
                    disabled={!query.cell}
                    onChange={e => updateQuery({ cellFilter: e.target.checked ? 'supported' : 'all' })}
                  />
                  <span>Require cell gate supported</span>
                </label>
                <label className="disc-rail-check">
                  <input
                    type="checkbox"
                    checked={query.variantFilter === 'supported'}
                    onChange={e => updateQuery({ variantFilter: e.target.checked ? 'supported' : 'all' })}
                  />
                  <span>Require ClinVar P/LP match</span>
                </label>
              </div>
            </div>
          )}
        </div>
      </div>
    </ConfigProvider>
  );

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: '#7c3aed',
          colorLink: '#6d28d9',
          colorLinkHover: '#7c3aed',
          borderRadius: 10,
        },
      }}
    >
      <Layout className="disc-page">
        <CustomHeader activePageKey="discover" />

        <div className="disc-shell">
          {/* Desktop Midnight-Slate Sticky Query Rail */}
          <aside className="disc-rail" aria-label="Discovery query builder">
            {renderQueryRail()}
          </aside>

          {/* Mobile Slide-Out Midnight-Slate Query Drawer */}
          <Drawer
            placement="left"
            open={mobileFiltersOpen}
            onClose={() => setMobileFiltersOpen(false)}
            width={Math.min(344, typeof window !== 'undefined' ? window.innerWidth - 20 : 344)}
            rootClassName="disc-rail-drawer"
            styles={{
              header: { display: 'none' },
              body: {
                padding: 0,
                background: 'linear-gradient(180deg, #0f172a 0%, #0b1120 100%)',
                color: '#f1f5f9',
              },
            }}
          >
            {renderQueryRail()}
          </Drawer>

          {/* Right Luminous Data-First Workspace */}
          <main className="disc-workspace">
            {/* 1. Compact 1-Row Header & Preset Strip */}
            <section className="disc-topbar" aria-label="Query summary and presets">
              <div className="disc-topbar-row">
                <div className="disc-query-sentence">
                  <button
                    type="button"
                    className="disc-mobile-filter-btn"
                    onClick={() => setMobileFiltersOpen(true)}
                  >
                    <span>Filters</span>
                    {advancedActiveCount > 0 && <span className="disc-adv-badge">{advancedActiveCount}</span>}
                  </button>

                  <span className="disc-query-count">
                    {loadingCore ? '…' : `${result.rows.length.toLocaleString()} gene${result.rows.length === 1 ? '' : 's'}`}
                  </span>
                  <span className="disc-query-sep">·</span>
                  <span className="disc-query-token">
                    {query.hpo ? `${hpoLabel} (${query.hpo})` : 'All indexed HPO genes'}
                  </span>
                  {query.cell && (
                    <>
                      <span className="disc-query-sep">·</span>
                      <span className="disc-query-token--violet">{query.cell}</span>
                    </>
                  )}
                  <span className="disc-query-sep">·</span>
                  <span className="disc-query-token--slate">{result.modality.label}</span>
                  {query.variantClass !== 'any' && (
                    <>
                      <span className="disc-query-sep">·</span>
                      <span className="disc-query-token--slate">
                        {VARIANT_PILLS.find(p => p.key === query.variantClass)?.label || query.variantClass}
                      </span>
                    </>
                  )}
                </div>

                <div className="disc-topbar-actions">
                  <Popover
                    content={epistemicContent}
                    title={null}
                    trigger="click"
                    placement="bottomRight"
                  >
                    <button type="button" className="disc-scope-btn">
                      <span>Epistemic Scope ⓘ</span>
                    </button>
                  </Popover>
                  <button type="button" className="disc-action-btn" onClick={copyShareUrl}>
                    Share
                  </button>
                  <button type="button" className="disc-action-btn" onClick={exportCsv} disabled={!result.rows.length}>
                    CSV ↓
                  </button>
                  <button type="button" className="disc-action-btn" onClick={exportJson} disabled={!result.rows.length}>
                    JSON ↓
                  </button>
                  {copyStatus && <span className="disc-status-msg" role="status">{copyStatus}</span>}
                </div>
              </div>

              <div className="disc-preset-strip" role="group" aria-label="Quick discovery presets">
                <span className="disc-presets-label">Presets</span>
                {DISCOVERY_PRESETS.map(preset => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`disc-preset-pill${activePresetId === preset.id ? ' is-active' : ''}`}
                    title={preset.description}
                    onClick={() => applyPreset(preset)}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </section>

            {/* Missing expression notice if needed */}
            {!loadingExpr && !expressionData && (
              <div className="disc-notice disc-notice--atlas" role="status">
                <strong>{query.atlas} expression snapshot unavailable:</strong>{' '}
                Cell context remains unknown; other gates still evaluate gene-level evidence.
              </div>
            )}

            {/* 2. Interactive Top-Associated Cells Ribbon */}
            {query.hpo && (
              <section className="disc-cells-ribbon" aria-label="Top positively associated cells">
                <div className="disc-cells-ribbon-head">
                  <span>
                    Top positively associated <strong>{activeAtlasMeta.title}</strong> cells (<em>q</em> &lt; 0.05) for <strong>{query.hpo} · {hpoLabel}</strong>
                  </span>
                  <div className="disc-cells-ribbon-links">
                    <Link to={buildExplorerHref('phenotype', query.hpo, { atlas: query.atlas, cell: query.cell || '' })}>
                      Phenotype explorer →
                    </Link>
                    {query.hpo === 'HP:0001638' && (
                      <button type="button" className="disc-action-btn" onClick={() => updateQuery({ hpo: 'HP:0005110' })}>
                        Switch to Atrial fibrillation
                      </button>
                    )}
                    {query.hpo === 'HP:0005110' && (
                      <button type="button" className="disc-action-btn" onClick={() => updateQuery({ hpo: 'HP:0001638' })}>
                        Switch to Cardiomyopathy
                      </button>
                    )}
                  </div>
                </div>

                {topCells.length > 0 ? (
                  <div className="disc-cells-scroll">
                    <button
                      type="button"
                      className={`disc-ribbon-chip${!query.cell ? ' is-selected' : ''}`}
                      onClick={() => updateQuery({ cell: '', cellFilter: 'all' })}
                    >
                      <span className="disc-ribbon-chip-top">
                        <span className="disc-ribbon-chip-name">Any cell</span>
                      </span>
                    </button>
                    {topCells.map(item => {
                      const negLogQ = -Math.log10(Math.max(1e-300, item.q));
                      const barPct = Math.min(100, Math.max(12, (negLogQ / maxNegLogQ) * 100));
                      const isSel = query.cell === item.cell;
                      return (
                        <button
                          key={item.cell}
                          type="button"
                          className={`disc-ribbon-chip${isSel ? ' is-selected' : ''}`}
                          onClick={() => updateQuery({ cell: isSel ? '' : item.cell })}
                          title={`${item.cell} (q = ${formatQ(item.q)}) — click to filter`}
                        >
                          <span className="disc-ribbon-chip-top">
                            <span className="disc-ribbon-chip-name">{item.cell}</span>
                            <span className="disc-ribbon-chip-q">q={formatQ(item.q)}</span>
                          </span>
                          <span className="disc-ribbon-strength-track" aria-hidden="true">
                            <span className="disc-ribbon-strength-fill" style={{ width: `${barPct}%`, display: 'block' }} />
                          </span>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <p className="disc-meta-sub" style={{ margin: 0 }}>
                    {associationRows && atlasIndexData?.phenotypes?.[query.hpo]?.atlases[query.atlas]
                      ? 'No positive association at q < 0.05 in this atlas for the selected phenotype.'
                      : 'Association rows unavailable for this phenotype and atlas.'}
                  </p>
                )}
              </section>
            )}

            {/* 3. Three Compact Live Visual Insight Cards */}
            <section className="disc-insights-grid" aria-label="Live query insights">
              {/* Card 1: Gate Readiness Summary */}
              <div className="disc-insight-card">
                <div className="disc-insight-head">
                  <span className="disc-insight-title">Gate Readiness Summary</span>
                  <span className="disc-insight-tag">6-gate ledger</span>
                </div>

                <div className="disc-readiness-metric">
                  <span className="disc-readiness-big">
                    {loadingCore ? '—' : insightStats.total.toLocaleString()}
                  </span>
                  <span className="disc-readiness-sub">
                    of {genesData ? genesData.metadata.counts.totalGenes.toLocaleString() : '5,285'} indexed
                  </span>
                </div>

                <div className="disc-stacked-bar" role="img" aria-label="Gate readiness proportion bar">
                  {insightStats.total > 0 && (
                    <>
                      {insightStats.supported > 0 && (
                        <Tooltip title={`All 6 supported: ${insightStats.supported.toLocaleString()}`}>
                          <div
                            className="disc-stacked-seg disc-stacked-seg--supported"
                            style={{ width: `${(insightStats.supported / insightStats.total) * 100}%` }}
                          />
                        </Tooltip>
                      )}
                      {insightStats.concern > 0 && (
                        <Tooltip title={`Directional concern / caution (unknown): ${insightStats.concern.toLocaleString()}`}>
                          <div
                            className="disc-stacked-seg disc-stacked-seg--concern"
                            style={{ width: `${(insightStats.concern / insightStats.total) * 100}%` }}
                          />
                        </Tooltip>
                      )}
                      {insightStats.unknown > 0 && (
                        <Tooltip title={`Partial / unknown: ${insightStats.unknown.toLocaleString()}`}>
                          <div
                            className="disc-stacked-seg disc-stacked-seg--unknown"
                            style={{ width: `${(insightStats.unknown / insightStats.total) * 100}%` }}
                          />
                        </Tooltip>
                      )}
                      {insightStats.contradicted > 0 && (
                        <Tooltip title={`Contradicted gate: ${insightStats.contradicted.toLocaleString()}`}>
                          <div
                            className="disc-stacked-seg disc-stacked-seg--contradicted"
                            style={{ width: `${(insightStats.contradicted / insightStats.total) * 100}%` }}
                          />
                        </Tooltip>
                      )}
                    </>
                  )}
                </div>

                <div className="disc-readiness-legend">
                  <span className="disc-leg-item">
                    <span className="disc-leg-dot" style={{ background: '#10b981' }} />
                    All 6: <strong>{insightStats.supported}</strong>
                  </span>
                  {insightStats.concern > 0 && (
                    <span className="disc-leg-item">
                      <span className="disc-leg-dot" style={{ background: '#f59e0b' }} />
                      Concern: <strong>{insightStats.concern}</strong>
                    </span>
                  )}
                  <span className="disc-leg-item">
                    <span className="disc-leg-dot" style={{ background: '#94a3b8' }} />
                    Unknown: <strong>{insightStats.unknown}</strong>
                  </span>
                  <span className="disc-leg-item">
                    <span className="disc-leg-dot" style={{ background: '#f43f5e' }} />
                    Contra: <strong>{insightStats.contradicted}</strong>
                  </span>
                </div>
              </div>

              {/* Card 2: Live AAV Cargo CDS Distribution (SVG Mini-Histogram) */}
              <CargoCdsHistogram
                rows={result.rows}
                capacityBp={draftAavCap}
                overheadBp={draftOverhead}
              />

              {/* Card 3: ClinVar Germline Class Mix */}
              <div className="disc-insight-card">
                <div className="disc-insight-head">
                  <span className="disc-insight-title">ClinVar Germline Class Mix</span>
                  <span className="disc-insight-tag">gene-scoped · ≥{effectiveQuery.minStars}★</span>
                </div>

                <div className="disc-clinvar-bars">
                  <div className="disc-cv-row">
                    <span className="disc-cv-label">pLoF</span>
                    <div className="disc-cv-track">
                      <div className="disc-cv-fill disc-cv-fill--plof" style={{ width: `${insightStats.plofPct}%` }} />
                    </div>
                    <span className="disc-cv-val">{insightStats.plof.toLocaleString()}</span>
                  </div>
                  <div className="disc-cv-row">
                    <span className="disc-cv-label">Missense</span>
                    <div className="disc-cv-track">
                      <div className="disc-cv-fill disc-cv-fill--missense" style={{ width: `${insightStats.missensePct}%` }} />
                    </div>
                    <span className="disc-cv-val">{insightStats.missense.toLocaleString()}</span>
                  </div>
                  <div className="disc-cv-row">
                    <span className="disc-cv-label">Splice</span>
                    <div className="disc-cv-track">
                      <div className="disc-cv-fill disc-cv-fill--splice" style={{ width: `${insightStats.splicePct}%` }} />
                    </div>
                    <span className="disc-cv-val">{insightStats.splice.toLocaleString()}</span>
                  </div>
                  <div className="disc-cv-row">
                    <span className="disc-cv-label" style={{ color: '#64748b' }}>VUS (all)</span>
                    <div className="disc-cv-track">
                      <div
                        className="disc-cv-fill disc-cv-fill--vus"
                        style={{ width: insightStats.vus > 0 ? '100%' : '0%' }}
                      />
                    </div>
                    <span className="disc-cv-val">{insightStats.vus.toLocaleString()}</span>
                  </div>
                </div>
              </div>
            </section>

            {/* 4. Scannable Gene Results Table */}
            <section className="disc-results-card" aria-label="Discovery results">
              {loadError ? (
                <div style={{ padding: 16 }}>
                  <div className="disc-notice" role="alert">Failed to load discovery snapshots: {loadError}</div>
                </div>
              ) : loadingCore ? (
                <div style={{ padding: 24, color: '#475569' }} role="status">Loading gene discovery index…</div>
              ) : (
                <>
                  <div className="disc-results-bar">
                    <div className="disc-results-bar-title">
                      Showing <strong>{result.rows.length ? ((safePage - 1) * PAGE_SIZE + 1).toLocaleString() : 0}–{Math.min(safePage * PAGE_SIZE, result.rows.length).toLocaleString()}</strong> of <strong>{result.rows.length.toLocaleString()}</strong> genes · Lexicographic order (click any row to inspect 6-gate ledger)
                    </div>
                    <div className="disc-meta-sub">
                      Atlas: <strong>{activeAtlasMeta.short}</strong> · Max CDS: <span className="disc-mono">{(maxCdsBp / 1000).toFixed(1)} kb</span>
                    </div>
                  </div>

                  {result.rows.length === 0 ? (
                    <div style={{ padding: 28, textAlign: 'center', color: '#64748b' }}>
                      No genes match the current combination of filters. Try relaxing a gate filter or clearing the search box.
                    </div>
                  ) : (
                    <>
                      <div className="disc-table-wrap">
                        <table className="disc-table">
                          <thead>
                            <tr>
                              <th>Gene</th>
                              <th>6-Gate Visual Matrix</th>
                              <th>Cell Specificity{query.cell ? ` (${activeAtlasMeta.short})` : ''}</th>
                              <th>CDS Cargo Fit</th>
                              <th>ClinVar P/LP · LOEUF · Dosage</th>
                              <th style={{ width: 84 }}>Ledger</th>
                            </tr>
                          </thead>
                          <tbody>
                            {pageRows.map(row => {
                              const isSelected = selectedRow?.gene === row.gene;
                              const pct = row.gates.cellContext.percentile;
                              const cargo = row.gates.cargo;
                              const cdsKb = row.cdsBp != null ? row.cdsBp / 1000 : null;
                              const maxCdsKb = maxCdsBp / 1000;
                              const cargoFits = cargo.status === 'supported';
                              const cargoOver = cargo.status === 'contradicted';
                              const cargoBarPct = row.cdsBp != null
                                ? Math.min(100, maxCdsBp > 0 ? (row.cdsBp / maxCdsBp) * 100 : 100)
                                : 0;

                              return (
                                <tr
                                  key={row.gene}
                                  className={isSelected ? 'is-selected' : undefined}
                                  onClick={() => updateQuery({ gene: row.gene })}
                                >
                                  <td>
                                    <div className="disc-gene-cell">
                                      <div className="disc-gene-top">
                                        <button
                                          type="button"
                                          className="disc-gene-btn"
                                          onClick={e => {
                                            e.stopPropagation();
                                            updateQuery({ gene: row.gene });
                                          }}
                                        >
                                          {row.gene}
                                        </button>
                                        {row.inPanel && <span className="disc-panel-tag">103-panel</span>}
                                      </div>
                                      <div className="disc-disease-row">
                                        {row.diseases.length > 0 ? (
                                          <>
                                            <span className="disc-disease-tag">{row.diseases[0]}</span>
                                            {row.diseases.length > 1 && (
                                              <span className="disc-meta-sub">+{row.diseases.length - 1}</span>
                                            )}
                                          </>
                                        ) : (
                                          <span className="disc-meta-sub">
                                            {row.ncbiGeneId ? `NCBI:${row.ncbiGeneId}` : 'Curated target'}
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                  </td>

                                  <td>
                                    <div className="disc-gate-matrix">
                                      {[
                                        ['Pheno', row.gates.phenotypeGene],
                                        ['Cell', row.gates.cellContext],
                                        ['Var', row.gates.variantClass],
                                        ['Cargo', row.gates.cargo],
                                        ['Mech', row.gates.mechanism],
                                        ['Dosage', row.gates.dosageSafety],
                                      ].map(([shortLbl, g]) => {
                                        const variant = gateVisualVariant(g);
                                        return (
                                          <Tooltip
                                            key={shortLbl}
                                            title={
                                              <div>
                                                <strong>{g.label}</strong> ({gateShortStatus(g)})
                                                <div style={{ marginTop: 3, opacity: 0.92 }}>{g.reason}</div>
                                              </div>
                                            }
                                          >
                                            <span className={`disc-gate-dot-pill disc-gate-dot-pill--${variant}`}>
                                              <span className="disc-gate-dot" aria-hidden="true" />
                                              <span>{shortLbl}</span>
                                            </span>
                                          </Tooltip>
                                        );
                                      })}
                                    </div>
                                  </td>

                                  <td>
                                    {pct != null ? (
                                      <div className="disc-inline-metric">
                                        <div className="disc-inline-metric-top">
                                          <strong>{pct.toFixed(1)}%</strong>
                                          <span className="disc-meta-sub">spec {row.gates.cellContext.specificity.toFixed(3)}</span>
                                        </div>
                                        <div className="disc-bar-track">
                                          <div
                                            className="disc-bar-fill disc-bar-fill--violet"
                                            style={{ width: `${Math.min(100, Math.max(2, pct))}%` }}
                                          />
                                        </div>
                                      </div>
                                    ) : (
                                      <span className="disc-unknown-tag">
                                        {query.cell ? 'Absent in atlas' : 'Select cell'}
                                      </span>
                                    )}
                                  </td>

                                  <td>
                                    {cdsKb != null ? (
                                      <div className="disc-inline-metric">
                                        <div className="disc-inline-metric-top">
                                          <strong style={{ color: cargoOver ? '#be123c' : cargoFits ? '#059669' : '#0f172a' }}>
                                            {cargo.appliesToModality && query.modalityId === 'aav-addition'
                                              ? `${cdsKb.toFixed(1)} / ${maxCdsKb.toFixed(1)} kb`
                                              : `${cdsKb.toFixed(1)} kb`}
                                          </strong>
                                          {cargoOver && <span className="disc-meta-sub" style={{ color: '#be123c' }}>over</span>}
                                        </div>
                                        <div className="disc-bar-track">
                                          <div
                                            className={`disc-bar-fill ${cargoOver ? 'disc-bar-fill--rose' : cargoFits ? 'disc-bar-fill--emerald' : 'disc-bar-fill--violet'}`}
                                            style={{ width: `${Math.max(4, cargoBarPct)}%` }}
                                          />
                                        </div>
                                      </div>
                                    ) : (
                                      <span className="disc-unknown-tag">Unknown CDS</span>
                                    )}
                                  </td>

                                  <td>
                                    <div className="disc-badge-stack">
                                      <Tooltip title={`Matched ClinVar P/LP (${effectiveQuery.minStars}+★): ${row.gates.variantClass.matchedCount} · Total P/LP: ${row.gates.variantClass.totalPlp} · VUS: ${row.gates.variantClass.totalVus} (${CLINVAR_SCOPE})`}>
                                        <span className={`disc-plp-pill${row.gates.variantClass.matchedCount === 0 ? ' is-zero' : ''}`}>
                                          {row.gates.variantClass.matchedCount.toLocaleString()} P/LP
                                        </span>
                                      </Tooltip>
                                      {row.gnomad?.loeuf != null && (
                                        <Tooltip title={`gnomAD v4.1 LOEUF ${row.gnomad.loeuf.toFixed(3)} · pLI ${row.gnomad.pli != null ? row.gnomad.pli.toFixed(2) : '—'} (evolutionary context only)`}>
                                          <span className={`disc-loeuf-pill${row.gnomad.loeuf < 0.35 ? ' is-constrained' : ''}`}>
                                            LOEUF {row.gnomad.loeuf.toFixed(2)}
                                          </span>
                                        </Tooltip>
                                      )}
                                      <span className={`disc-dosage-chip${row.tsScore === 3 ? ' is-risk' : row.tsScore === 40 ? ' is-safe' : ''}`}>
                                        HI:{row.hiScore ?? '—'} TS:{row.tsScore ?? '—'}
                                      </span>
                                    </div>
                                  </td>

                                  <td>
                                    <button
                                      type="button"
                                      className="disc-row-open-btn"
                                      onClick={e => {
                                        e.stopPropagation();
                                        updateQuery({ gene: row.gene });
                                      }}
                                    >
                                      Ledger →
                                    </button>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>

                      {/* Mobile Cards */}
                      <div className="disc-mobile-list">
                        {pageRows.map(row => (
                          <article
                            key={row.gene}
                            className={`disc-mobile-card${selectedRow?.gene === row.gene ? ' is-selected' : ''}`}
                            onClick={() => updateQuery({ gene: row.gene })}
                          >
                            <div className="disc-mobile-top">
                              <div>
                                <div className="disc-gene-top">
                                  <button
                                    type="button"
                                    className="disc-gene-btn"
                                    onClick={e => {
                                      e.stopPropagation();
                                      updateQuery({ gene: row.gene });
                                    }}
                                  >
                                    {row.gene}
                                  </button>
                                  {row.inPanel && <span className="disc-panel-tag">103-panel</span>}
                                </div>
                                <div className="disc-meta-sub">
                                  {row.diseases[0] || (row.ncbiGeneId ? `NCBI:${row.ncbiGeneId}` : 'Curated target')}
                                  {row.diseases.length > 1 ? ` +${row.diseases.length - 1}` : ''}
                                </div>
                              </div>
                              <button
                                type="button"
                                className="disc-row-open-btn"
                                onClick={e => {
                                  e.stopPropagation();
                                  updateQuery({ gene: row.gene });
                                }}
                              >
                                Ledger →
                              </button>
                            </div>

                            <div className="disc-gate-matrix" style={{ maxWidth: 'none' }}>
                              {[
                                ['Pheno', row.gates.phenotypeGene],
                                ['Cell', row.gates.cellContext],
                                ['Var', row.gates.variantClass],
                                ['Cargo', row.gates.cargo],
                                ['Mech', row.gates.mechanism],
                                ['Dosage', row.gates.dosageSafety],
                              ].map(([shortLbl, g]) => (
                                <span key={shortLbl} className={`disc-gate-dot-pill disc-gate-dot-pill--${gateVisualVariant(g)}`}>
                                  <span className="disc-gate-dot" aria-hidden="true" />
                                  <span>{shortLbl}</span>
                                </span>
                              ))}
                            </div>

                            <div className="disc-mobile-metrics">
                              <span className="disc-meta-sub">
                                Cell: <strong>{row.gates.cellContext.percentile != null ? `${row.gates.cellContext.percentile.toFixed(1)}%` : '—'}</strong>
                              </span>
                              <span className="disc-meta-sub">
                                CDS: <strong>{row.cdsBp != null ? `${(row.cdsBp / 1000).toFixed(1)} kb` : 'Unknown'}</strong>
                              </span>
                              <span className="disc-meta-sub">
                                P/LP: <strong>{row.gates.variantClass.matchedCount.toLocaleString()}</strong>
                              </span>
                              <span className="disc-meta-sub">
                                LOEUF: <strong>{row.gnomad?.loeuf != null ? row.gnomad.loeuf.toFixed(2) : '—'}</strong> · TS: <strong>{row.tsScore ?? '—'}</strong>
                              </span>
                            </div>
                          </article>
                        ))}
                      </div>

                      {totalPages > 1 && (
                        <div className="disc-pagination">
                          <span>
                            Page <strong>{safePage}</strong> of <strong>{totalPages}</strong> · {result.rows.length.toLocaleString()} matching genes
                          </span>
                          <div className="disc-topbar-actions">
                            <button
                              type="button"
                              className="disc-action-btn"
                              disabled={safePage <= 1}
                              onClick={() => setPage(p => Math.max(1, p - 1))}
                            >
                              ← Previous
                            </button>
                            <button
                              type="button"
                              className="disc-action-btn"
                              disabled={safePage >= totalPages}
                              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                            >
                              Next →
                            </button>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </>
              )}
            </section>
          </main>
        </div>

        {/* Upgraded Slide-Over Gate Ledger Drawer */}
        <Drawer
          title={selectedRow ? `${selectedRow.gene} · Gate Ledger` : 'Gate Ledger'}
          open={Boolean(selectedRow)}
          onClose={() => updateQuery({ gene: '' })}
          width={Math.min(640, typeof window !== 'undefined' ? window.innerWidth - 16 : 640)}
          styles={{
            header: { borderBottom: '1px solid rgba(15, 23, 42, 0.08)' },
            body: { padding: '16px 20px 28px', background: '#ffffff' },
          }}
        >
          {selectedRow && (
            <div>
              {/* Drawer Midnight-Slate Summary Banner */}
              <div className="disc-drawer-hero">
                <div className="disc-drawer-hero-top">
                  <div>
                    <h2 className="disc-drawer-gene-title">{selectedRow.gene}</h2>
                    <div className="disc-drawer-hero-meta">
                      {selectedRow.ncbiGeneId ? `NCBI:${selectedRow.ncbiGeneId}` : 'ID unavailable'}
                      {' · '}
                      {result.modality.label}
                      {selectedRow.inPanel ? ' · Curated 103-gene panel' : ''}
                    </div>
                  </div>
                  <span className="disc-mono" style={{ color: '#c4b5fd', fontSize: 11 }}>
                    {selectedRow.transcript || 'No MANE tx'}
                  </span>
                </div>
                <div className="disc-drawer-summary-chips">
                  <span className="disc-drawer-chip disc-drawer-chip--emerald">
                    {selectedRow.supportedCount} supported
                  </span>
                  <span className="disc-drawer-chip disc-drawer-chip--slate">
                    {selectedRow.unknownCount} unknown
                  </span>
                  {selectedRow.contradictedCount > 0 && (
                    <span className="disc-drawer-chip disc-drawer-chip--rose">
                      {selectedRow.contradictedCount} contradicted
                    </span>
                  )}
                </div>
              </div>

              {/* 1. To-Scale SVG AAV Vector Cassette Schematic */}
              <section className="disc-drawer-section">
                <h3>
                  <span>AAV Vector Cassette Schematic</span>
                  <span className="disc-mono" style={{ fontSize: 11, color: '#64748b' }}>
                    To scale vs {(selectedRow.gates.cargo.capacityBp / 1000).toFixed(1)} kb
                  </span>
                </h3>
                <VectorCassetteSchematic cargo={selectedRow.gates.cargo} geneSymbol={selectedRow.gene} />
              </section>

              {/* 2. Top-10 Cell-Type Expression Specificity Horizontal Bar Chart */}
              <section className="disc-drawer-section">
                <h3>
                  <span>Top-10 Cell Expression Specificity</span>
                  <span className="disc-insight-tag">{activeAtlasMeta.title}</span>
                </h3>
                <TopCellExpressionChart
                  expressionData={expressionData}
                  geneIndex={selectedGeneIndex}
                  activeCell={query.cell}
                  atlasName={activeAtlasMeta.title}
                  onSelectCell={cell => updateQuery({ cell })}
                />
              </section>

              {/* 3. Full 6-Gate Evaluation Ledger */}
              <section className="disc-drawer-section">
                <h3>6-Gate Evaluation Ledger</h3>
                <div className="disc-ledger">
                  {Object.values(selectedRow.gates).map(g => {
                    const variant = gateVisualVariant(g);
                    return (
                      <div key={g.id} className={`disc-ledger-row disc-ledger-row--${variant}`}>
                        <div className="disc-ledger-row-head">
                          <strong>{g.label}</strong>
                          <span className={`disc-gate-dot-pill disc-gate-dot-pill--${variant}`}>
                            <span className="disc-gate-dot" aria-hidden="true" />
                            <span>{gateShortStatus(g)}</span>
                          </span>
                        </div>
                        <p>{g.reason}</p>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* 4. ClinVar GRCh38 Germline Breakdown + Sample Variation IDs */}
              <section className="disc-drawer-section">
                <h3>
                  <span>ClinVar GRCh38 Germline Summary</span>
                  <span className="disc-insight-tag">gene-scoped</span>
                </h3>
                <p className="disc-meta-sub" style={{ margin: '0 0 8px' }}>
                  Scope: <span className="disc-mono">{selectedRow.clinvarScope}</span>. Gene-level germline assertions only; never assigned to the selected HPO phenotype.
                </p>
                <div className="disc-constraint-grid disc-constraint-grid--three">
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">Total P/LP</div>
                    <div className="disc-metric-card-val">{selectedRow.gates.variantClass.totalPlp.toLocaleString()}</div>
                  </div>
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">VUS</div>
                    <div className="disc-metric-card-val">{selectedRow.gates.variantClass.totalVus.toLocaleString()}</div>
                  </div>
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">Conflicting</div>
                    <div className="disc-metric-card-val">{selectedRow.gates.variantClass.totalConf.toLocaleString()}</div>
                  </div>
                </div>
                <table className="disc-mini-table">
                  <thead>
                    <tr>
                      <th>Variant class</th>
                      <th>P/LP (≥{effectiveQuery.minStars}★)</th>
                      <th>VUS (all)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {getClinvarClassBreakdown(selectedRow.clinvar, effectiveQuery.minStars).map(item => (
                      <tr key={item.key}>
                        <td>{item.label}</td>
                        <td className="disc-num"><strong>{item.plp.toLocaleString()}</strong></td>
                        <td className="disc-num">{item.vus.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {selectedRow.gates.variantClass.sampleVariationIds.length > 0 && (
                  <div style={{ marginTop: 10 }}>
                    <div className="disc-meta-sub" style={{ marginBottom: 5 }}>Top sample ClinVar P/LP Variation IDs:</div>
                    <div className="disc-link-grid">
                      {selectedRow.gates.variantClass.sampleVariationIds.map(vid => (
                        <a
                          key={vid}
                          className="disc-ext-link disc-mono"
                          href={`https://www.ncbi.nlm.nih.gov/clinvar/variation/${encodeURIComponent(vid)}/`}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          VCV/ID {vid} ↗
                        </a>
                      ))}
                    </div>
                  </div>
                )}
              </section>

              {/* 5. ClinGen Dosage & gnomAD v4.1 Constraint Cards */}
              <section className="disc-drawer-section">
                <h3>ClinGen Dosage &amp; gnomAD v4.1 Constraint</h3>
                <p className="disc-meta-sub" style={{ margin: '0 0 8px' }}>
                  Constraint metrics provide evolutionary context only and never establish variant mechanism or therapeutic direction.
                </p>
                <div className="disc-constraint-grid">
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">ClinGen Haploinsufficiency (HI)</div>
                    <div className="disc-metric-card-val">{selectedRow.hiScore ?? '—'}</div>
                    <div className="disc-metric-card-sub">{dosageText(selectedRow.hiScore)}</div>
                  </div>
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">ClinGen Triplosensitivity (TS)</div>
                    <div className="disc-metric-card-val" style={{ color: selectedRow.tsScore === 3 ? '#be123c' : selectedRow.tsScore === 40 ? '#059669' : undefined }}>
                      {selectedRow.tsScore ?? '—'}
                    </div>
                    <div className="disc-metric-card-sub">{dosageText(selectedRow.tsScore)}</div>
                  </div>
                </div>
                <div className="disc-constraint-grid disc-constraint-grid--three">
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">gnomAD LOEUF</div>
                    <div className="disc-metric-card-val">
                      {selectedRow.gnomad?.loeuf != null ? selectedRow.gnomad.loeuf.toFixed(3) : '—'}
                    </div>
                  </div>
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">gnomAD pLI</div>
                    <div className="disc-metric-card-val">
                      {selectedRow.gnomad?.pli != null ? selectedRow.gnomad.pli.toFixed(3) : '—'}
                    </div>
                  </div>
                  <div className="disc-metric-card">
                    <div className="disc-metric-card-label">Missense Z</div>
                    <div className="disc-metric-card-val">
                      {selectedRow.gnomad?.misZ != null ? selectedRow.gnomad.misZ.toFixed(2) : '—'}
                    </div>
                  </div>
                </div>
                {selectedRow.diseases.length > 0 && (
                  <div style={{ marginTop: 6 }}>
                    <div className="disc-meta-sub" style={{ marginBottom: 4 }}>HPO Disease IDs ({selectedRow.diseases.length}):</div>
                    <div className="disc-link-grid">
                      {selectedRow.diseases.slice(0, 14).map(did => (
                        <span key={did} className="disc-disease-tag">{did}</span>
                      ))}
                      {selectedRow.diseases.length > 14 && (
                        <span className="disc-meta-sub">+{selectedRow.diseases.length - 14} more</span>
                      )}
                    </div>
                  </div>
                )}
              </section>

              {/* 6. Reciprocal Context-Preserving Links */}
              <section className="disc-drawer-section">
                <h3>Reciprocal Context-Preserving Links</h3>
                {!selectedRow.inPanel && (
                  <p className="disc-meta-sub" style={{ margin: '0 0 8px' }}>
                    {selectedRow.gene} is outside the 103-gene curated Evidence Workbench panel; gene explorer, benchmark, and external NCBI/ClinVar links remain available.
                  </p>
                )}
                <div className="disc-link-grid">
                  {buildReciprocalLinks(selectedRow, query).map(link => (
                    link.internal ? (
                      <Link key={link.label} className="disc-ext-link" to={link.to}>{link.label}</Link>
                    ) : (
                      <a
                        key={link.label}
                        className="disc-ext-link"
                        href={link.href}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {link.label}
                      </a>
                    )
                  ))}
                </div>
              </section>
            </div>
          )}
        </Drawer>

        <CustomFooter />
      </Layout>
    </ConfigProvider>
  );
}
