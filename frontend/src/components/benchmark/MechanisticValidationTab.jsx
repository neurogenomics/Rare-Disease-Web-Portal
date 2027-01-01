/* eslint-disable react/prop-types */
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  MECHANISTIC_ATLAS_ORDER,
  MECHANISTIC_ATLAS_META,
  MECHANISM_CLASS_ORDER,
  MECHANISM_CLASS_META,
  CROSS_ATLAS_METRICS,
  LOGO_STATUS_LABELS,
  RESCUED_LINEAGE_STATUS_LABELS,
  formatPct,
  formatShift,
  formatPValue,
  formatOR,
  formatSmd,
  formatLineageLabel,
  formatOutcomeLabel,
  formatMappingLabel,
  getExecutiveTakeaways,
  getPillar1AtlasSummaries,
  getPillar1Cases,
  filterPillar1Cases,
  getPillar2ComparisonData,
  filterPillar2Assessments,
  getPillar3CoverageRows,
  getPillar3MatrixCells,
  getCrossAtlasPair,
  getPillar4CommonSupportMeta,
  getPillar4ForestRows,
  getPillar4FullVsCommonComparison,
  getPillar4BalanceSummary,
  validateCtgovFunnelLedger,
  getPillar5bDirectionalityAudit,
  getPillar5bCommonSupportMeta,
  getPillar5bForestRows,
  getPillar5aMultiEndpointData,
} from '../../lib/mechanisticBenchmarkModel.js';

function formatPClause(p, nPerms = 1000) {
  const formatted = formatPValue(p, nPerms);
  if (formatted === '—') return 'p = —';
  if (formatted.startsWith('≤')) return `p ${formatted}`;
  return `p = ${formatted}`;
}

function outcomeBadgeClass(outcome) {
  if (outcome === 'benefit') return 'bm-pill-tag is-green';
  if (outcome === 'harm') return 'bm-pill-tag is-danger';
  if (outcome === 'null' || outcome === 'mixed') return 'bm-pill-tag is-warn';
  if (outcome === 'surrogate') return 'bm-pill-tag is-blue';
  return 'bm-pill-tag';
}

function mappingBadgeClass(mapping) {
  if (mapping === 'direct') return 'bm-pill-tag is-purple';
  if (mapping === 'proxy') return 'bm-pill-tag is-blue';
  return 'bm-pill-tag';
}

function logoStatusBadgeClass(status) {
  if (status === 'evaluated') return 'bm-pill-tag is-green';
  if (status === 'insufficient_remaining_hpo_genes') return 'bm-pill-tag is-warn';
  return 'bm-pill-tag';
}

function heatmapFill(value, format, isDiagonal) {
  if (value == null || !Number.isFinite(Number(value))) return { bg: '#f8fafc', fg: '#64748b' };
  const num = Number(value);
  if (format === 'shift') {
    if (num >= 0.035) return { bg: '#4c1d95', fg: '#ffffff' };
    if (num >= 0.02) return { bg: '#6d28d9', fg: '#ffffff' };
    if (num >= 0.01) return { bg: '#8b5cf6', fg: '#ffffff' };
    if (num >= 0.002) return { bg: '#ddd6fe', fg: '#2e1065' };
    if (num > -0.002) return { bg: '#f1f5f9', fg: '#334155' };
    return { bg: isDiagonal ? '#fef3c7' : '#fee2e2', fg: isDiagonal ? '#92400e' : '#991b1b' };
  }
  // Odds Ratio scale
  if (num >= 1.5) return { bg: '#4c1d95', fg: '#ffffff' };
  if (num >= 1.3) return { bg: '#6d28d9', fg: '#ffffff' };
  if (num >= 1.15) return { bg: '#8b5cf6', fg: '#ffffff' };
  if (num >= 1.02) return { bg: '#ddd6fe', fg: '#2e1065' };
  if (num >= 0.99) return { bg: '#f1f5f9', fg: '#334155' };
  return { bg: isDiagonal ? '#fef3c7' : '#fee2e2', fg: isDiagonal ? '#92400e' : '#991b1b' };
}

/* =========================================================================
 * SVG Chart A: Pillar 1 Full-vs-LOGO Specificity & Rescued-Lineage Rank
 * ========================================================================= */
function Pillar1LogoChart({ cases, atlasLabel }) {
  const evaluated = useMemo(
    () => [...(cases || [])]
      .filter(c => c.isEvaluated)
      .sort((a, b) => {
        const ra = a.rescuedBestPercentile ?? -1;
        const rb = b.rescuedBestPercentile ?? -1;
        if (rb !== ra) return rb - ra;
        return (b.logoMeanSpecificityPct ?? -1) - (a.logoMeanSpecificityPct ?? -1);
      }),
    [cases],
  );

  if (!evaluated.length) {
    return <p className="bm-control-note">No evaluated LOGO cases in this atlas.</p>;
  }

  const rowH = 22;
  const padT = 36;
  const padB = 34;
  const padL = 196;
  const leftPlotW = 240;
  const midGap = 48;
  const rightPlotW = 240;
  const padR = 112;
  const W = padL + leftPlotW + midGap + rightPlotW + padR;
  const H = padT + evaluated.length * rowH + padB;

  const xLeft = v => padL + Math.max(0, Math.min(1, Number(v ?? 0))) * leftPlotW;
  const rightStart = padL + leftPlotW + midGap;
  const xRight = v => rightStart + Math.max(0, Math.min(1, Number(v ?? 0))) * rightPlotW;
  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <div className="bm-chart-legend-row">
        <span className="bm-chart-legend-title">
          Full vs. Zero-Leakage LOGO Target Specificity &amp; Rescued-Lineage Rank ({atlasLabel} · n={evaluated.length} evaluated cases)
        </span>
        <div className="bm-mech-legend-inline">
          <span><i className="bm-dot" style={{ background: '#94a3b8' }} />Full-set spec.</span>
          <span><i className="bm-dot" style={{ background: '#7c3aed' }} />LOGO spec.</span>
          <span><i className="bm-dot" style={{ background: '#15803d' }} />Rescued lineage in LOGO C<sub>t</sub></span>
          <span><i className="bm-dot" style={{ background: '#cbd5e1' }} />Profiled (not sig.)</span>
          <span><i className="bm-dot" style={{ background: '#d97706' }} />Lineage not profiled</span>
        </div>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="bm-svg-chart"
        role="img"
        aria-label={`Pillar 1 LOGO target specificity and rescued lineage percentile chart for ${atlasLabel}`}
      >
        {/* Panel headers */}
        <text x={padL + leftPlotW / 2} y={18} textAnchor="middle" className="bm-svg-cue" fontWeight="700">
          Target Specificity Percentile (Full ○ vs LOGO ●)
        </text>
        <text x={rightStart + rightPlotW / 2} y={18} textAnchor="middle" className="bm-svg-cue is-pos" fontWeight="700">
          Rescued Human Lineage Percentile &amp; LOGO Rank
        </text>

        {/* Alternating bands */}
        {evaluated.map((c, idx) => (
          <rect
            key={`band-${c.id}`}
            x={0}
            y={padT + idx * rowH}
            width={W}
            height={rowH}
            fill={idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
          />
        ))}

        {/* Gridlines for both panels */}
        {ticks.map(t => (
          <g key={`grid-${t}`}>
            <line
              x1={xLeft(t)}
              y1={padT}
              x2={xLeft(t)}
              y2={H - padB}
              stroke={t === 0.5 ? '#94a3b8' : '#e2e8f0'}
              strokeWidth={t === 0.5 ? '1.1' : '0.8'}
              strokeDasharray={t === 0.5 ? '4 3' : '2 3'}
            />
            <line
              x1={xRight(t)}
              y1={padT}
              x2={xRight(t)}
              y2={H - padB}
              stroke={t === 0.5 ? '#94a3b8' : '#e2e8f0'}
              strokeWidth={t === 0.5 ? '1.1' : '0.8'}
              strokeDasharray={t === 0.5 ? '4 3' : '2 3'}
            />
            <text x={xLeft(t)} y={H - 14} textAnchor="middle" className="bm-svg-tick">
              {Math.round(t * 100)}%
            </text>
            <text x={xRight(t)} y={H - 14} textAnchor="middle" className="bm-svg-tick">
              {Math.round(t * 100)}%
            </text>
          </g>
        ))}

        {/* Rows */}
        {evaluated.map((c, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const shortHpo = (c.hpoLabel || c.hpoId).length > 20
            ? `${(c.hpoLabel || c.hpoId).slice(0, 19)}…`
            : (c.hpoLabel || c.hpoId);
          const fullX = c.fullMeanSpecificityPct != null ? xLeft(c.fullMeanSpecificityPct) : null;
          const logoX = c.logoMeanSpecificityPct != null ? xLeft(c.logoMeanSpecificityPct) : null;
          const notProfiled = c.rescuedLineageStatus === 'lineage_not_profiled_in_atlas';
          const recovered = c.rescuedInLogoSigSet === true;
          const barW = c.rescuedBestPercentile != null ? Math.max(3, xRight(c.rescuedBestPercentile) - rightStart) : 0;

          return (
            <g key={c.id} className="bm-svg-row">
              <title>
                {c.targetGene} · {c.hpoLabel} ({c.hpoId}) | Removed from HPO: {(c.excludedOrRemovedGenes || []).join(', ') || 'none'} | Full: {formatPct(c.fullMeanSpecificityPct)} → LOGO: {formatPct(c.logoMeanSpecificityPct)} (Δ {formatShift(c.logoMinusFull)}) | Rescued lineage: {notProfiled ? 'Not profiled in atlas' : `${c.rescuedBestCell} (Rank #${c.rescuedBestRank}, ${formatPct(c.rescuedBestPercentile)}, ${recovered ? 'RECOVERED q<0.05' : 'not sig.'})`}
              </title>
              <text x={padL - 10} y={y + 3.5} textAnchor="end" className="bm-svg-row-lbl" fontSize="10.5">
                <tspan fontWeight="700">{c.targetGene}</tspan>{' '}
                <tspan className="bm-svg-row-n">{shortHpo}</tspan>
              </text>

              {/* Left dumbbell: Full vs LOGO */}
              {fullX != null && logoX != null && (
                <line
                  x1={fullX}
                  y1={y}
                  x2={logoX}
                  y2={y}
                  stroke="#94a3b8"
                  strokeWidth="1.6"
                />
              )}
              {fullX != null && (
                <circle cx={fullX} cy={y} r="3.6" fill="#ffffff" stroke="#64748b" strokeWidth="1.6" />
              )}
              {logoX != null && (
                <circle cx={logoX} cy={y} r="4.2" fill="#7c3aed" stroke="#ffffff" strokeWidth="1.1" />
              )}

              {/* Right bar: Rescued lineage percentile */}
              {notProfiled ? (
                <text x={rightStart + 6} y={y + 3.5} fontSize="10" fontWeight="600" fill="#b45309">
                  Lineage not profiled in atlas
                </text>
              ) : (
                <>
                  <rect
                    x={rightStart}
                    y={y - 6}
                    width={barW}
                    height={12}
                    rx="3"
                    fill={recovered ? '#15803d' : '#94a3b8'}
                    opacity={recovered ? '0.86' : '0.45'}
                  />
                  <text
                    x={rightStart + rightPlotW + 8}
                    y={y + 3.5}
                    className="bm-svg-val"
                    fontSize="10"
                    fill={recovered ? '#15803d' : '#475569'}
                    fontWeight={recovered ? '700' : '500'}
                  >
                    #{c.rescuedBestRank ?? '—'} · {formatPct(c.rescuedBestPercentile, 1)}{recovered ? ' ✓' : ''}
                  </text>
                </>
              )}
            </g>
          );
        })}

        <line x1={padL} y1={H - padB} x2={padL + leftPlotW} y2={H - padB} stroke="#cbd5e1" />
        <line x1={rightStart} y1={H - padB} x2={rightStart + rightPlotW} y2={H - padB} stroke="#cbd5e1" />
      </svg>
    </div>
  );
}

/* =========================================================================
 * SVG Chart B: Pillar 2 Blind Mechanism Partition Comparison (3 Atlases)
 * ========================================================================= */
function Pillar2MechanismChart({ comparisonData, metricMode, nPerms = 1000 }) {
  const atlases = comparisonData?.atlases || [];
  if (!atlases.length) return null;

  const rows = [];
  for (const a of atlases) {
    for (const cls of a.classes) {
      let val = null;
      let ci = null;
      let pVal = null;
      if (metricMode === 'hubnessNull') {
        val = cls.hubnessNull?.meanShift ?? null;
        ci = cls.hubnessNull?.meanShiftCi95 ?? null;
        pVal = cls.hubnessNull?.pEnrich ?? null;
      } else if (metricMode === 'branchSwapNull') {
        val = cls.branchSwapNull?.meanShift ?? null;
        ci = cls.branchSwapNull?.meanShiftCi95 ?? null;
        pVal = cls.branchSwapNull?.pEnrich ?? null;
      } else {
        val = cls.observed?.meanSpecificityPct ?? null;
        ci = cls.observed?.meanSpecificityCi95 ?? null;
        pVal = null;
      }
      rows.push({
        id: `${a.atlasId}:${cls.classId}`,
        atlasId: a.atlasId,
        atlasCode: a.meta.code,
        classId: cls.classId,
        classShort: cls.classId === 'class_i_cell_autonomous'
          ? 'Class I (Cell-Autonomous)'
          : cls.classId === 'class_ii_remote_bypass'
            ? 'Class II (Remote / Bypass)'
            : 'Class III (Oncology / Other)',
        color: cls.meta.color,
        nUnits: cls.denominators?.evaluatedUnits ?? 0,
        nAssess: cls.evaluatedAssessmentCount ?? 0,
        curatedAssess: cls.curatedAssessmentCount ?? 0,
        val,
        ci,
        pVal,
      });
    }
  }

  const isShift = metricMode !== 'meanSpec';
  const refVal = isShift ? 0 : 0.5;
  const allVals = [refVal];
  rows.forEach(r => {
    if (r.val != null) allVals.push(r.val);
    if (Array.isArray(r.ci)) allVals.push(r.ci[0], r.ci[1]);
  });
  const xMin = isShift ? Math.min(...allVals, -0.06) - 0.02 : Math.max(0, Math.min(...allVals, 0.35) - 0.04);
  const xMax = isShift ? Math.max(...allVals, 0.22) + 0.02 : Math.min(1, Math.max(...allVals, 0.78) + 0.04);
  const span = Math.max(xMax - xMin, 0.1);

  const rowH = 30;
  const padL = 228;
  const padR = 176;
  const padT = 28;
  const padB = 34;
  const W = 820;
  const H = padT + rows.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const refX = xScale(refVal);
  const tickValues = isShift
    ? [xMin + span * 0.12, 0, xMax - span * 0.12]
    : [0.3, 0.5, 0.7, 0.85].filter(t => t >= xMin && t <= xMax);

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="bm-svg-chart"
        role="img"
        aria-label="Pillar 2 blind a priori mechanism partition comparison across three atlases"
      >
        <text x={Math.max(padL + 6, refX - 8)} y={padT - 10} textAnchor="end" className="bm-svg-cue">
          {isShift ? '← Below Null' : '← Below 50%'}
        </text>
        <text x={Math.min(W - padR - 6, refX + 8)} y={padT - 10} textAnchor="start" className="bm-svg-cue is-pos">
          {isShift ? 'Enriched vs Null →' : 'Above 50% →'}
        </text>

        {rows.map((r, idx) => (
          <g key={`bg-${r.id}`}>
            <rect
              x={0}
              y={padT + idx * rowH}
              width={W}
              height={rowH}
              fill={r.classId === 'class_iii_oncology_immune_other' ? '#f8fafc' : idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
            />
            {idx > 0 && idx % 3 === 0 && (
              <line x1={0} y1={padT + idx * rowH} x2={W} y2={padT + idx * rowH} stroke="#dfd8f3" strokeWidth="1.2" />
            )}
          </g>
        ))}

        {tickValues.map((tv, i) => (
          <line
            key={`g-${i}`}
            x1={xScale(tv)}
            y1={padT}
            x2={xScale(tv)}
            y2={H - padB}
            stroke={Math.abs(tv - refVal) < 1e-6 ? '#64748b' : '#e2e8f0'}
            strokeWidth={Math.abs(tv - refVal) < 1e-6 ? '1.4' : '0.9'}
            strokeDasharray={Math.abs(tv - refVal) < 1e-6 ? '4 3' : '2 3'}
          />
        ))}

        {rows.map((r, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const isEvaluated = r.val != null;
          const sig = isShift && r.pVal != null && r.pVal < 0.05;
          const cx = isEvaluated ? xScale(r.val) : refX;
          const loX = isEvaluated ? xScale(r.ci?.[0] ?? r.val) : refX;
          const hiX = isEvaluated ? xScale(r.ci?.[1] ?? r.val) : refX;

          return (
            <g key={r.id} className="bm-svg-row">
              <title>
                {r.atlasId} · {r.classShort}: {isEvaluated
                  ? `${isShift ? formatShift(r.val) : formatPct(r.val)} (95% CI ${isShift ? `${formatShift(r.ci?.[0], 1)} to ${formatShift(r.ci?.[1], 1)}` : `${formatPct(r.ci?.[0])} to ${formatPct(r.ci?.[1])}`}), ${r.nUnits} units across ${r.nAssess}/${r.curatedAssess} assessments`
                  : `0 evaluated rare-disease HPO units (${r.curatedAssess} oncology/immune/non-gene assessments)`}
              </title>
              <text x={padL - 12} y={y + 4} textAnchor="end" className="bm-svg-row-lbl" fontSize="11">
                <tspan fontWeight="700" fill={MECHANISTIC_ATLAS_META[r.atlasId].color}>{r.atlasCode}</tspan>{' '}
                <tspan>{r.classShort}</tspan>
              </text>

              {isEvaluated ? (
                <>
                  <line x1={loX} y1={y} x2={hiX} y2={y} stroke={r.color} strokeWidth="2.2" strokeLinecap="round" opacity="0.88" />
                  <line x1={loX} y1={y - 5} x2={loX} y2={y + 5} stroke={r.color} strokeWidth="1.6" />
                  <line x1={hiX} y1={y - 5} x2={hiX} y2={y + 5} stroke={r.color} strokeWidth="1.6" />
                  {sig && <circle cx={cx} cy={y} r="8" fill={r.color} opacity="0.16" />}
                  <circle cx={cx} cy={y} r={sig ? 5.2 : 4.4} fill={sig || !isShift ? r.color : '#ffffff'} stroke={r.color} strokeWidth="2.1" />
                  <text x={W - padR + 10} y={y + 4} className="bm-svg-val" fill="#0f172a" fontWeight={r.classId === 'class_i_cell_autonomous' ? '700' : '500'}>
                    {isShift ? formatShift(r.val) : formatPct(r.val)}
                    {isShift && r.pVal != null && (
                      <tspan className="bm-svg-row-n"> · {formatPClause(r.pVal, nPerms)}</tspan>
                    )}
                    {!isShift && <tspan className="bm-svg-row-n"> (n={r.nUnits})</tspan>}
                  </text>
                </>
              ) : (
                <>
                  <rect
                    x={padL + 4}
                    y={y - 9}
                    width={W - padL - padR - 8}
                    height={18}
                    rx="4"
                    fill="#f8fafc"
                  />
                  <text x={padL + 10} y={y + 4} fontSize="10.5" fill="#64748b" fontStyle="italic">
                    0/{r.curatedAssess} evaluated (oncology / viral / non-gene endpoints — no mapped HPO units)
                  </text>
                  <text x={W - padR + 10} y={y + 4} className="bm-svg-val" fill="#94a3b8">
                    — (n=0)
                  </text>
                </>
              )}
            </g>
          );
        })}

        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#cbd5e1" strokeWidth="1.1" />
        {tickValues.map((tv, i) => (
          <g key={`xt-${i}`}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#94a3b8" />
            <text x={xScale(tv)} y={H - 12} textAnchor="middle" className="bm-svg-tick">
              {isShift ? (tv === 0 ? '0.0 pp' : formatShift(tv, 1)) : formatPct(tv, 0)}
            </text>
          </g>
        ))}
        <text x={padL + plotW / 2} y={H - 1} textAnchor="middle" className="bm-svg-axis-title">
          {metricMode === 'hubnessNull'
            ? 'Δ Hubness vs 1,000 Matched Random Cell Sets (95% CI; filled dot p < 0.05)'
            : metricMode === 'branchSwapNull'
              ? 'Δ HPO-Branch vs 1,000 Within-Branch Swaps (95% CI; filled dot p < 0.05)'
              : 'Observed Mean Within-Gene Target Specificity Percentile (95% Bootstrap CI)'}
        </text>
      </svg>
    </div>
  );
}

/* =========================================================================
 * SVG Chart C: Pillar 3 Interactive 3x3 Cross-Atlas Transfer Heatmap
 * ========================================================================= */
function Pillar3CrossAtlasHeatmap({ cells, metricKey, selectedPairKey, onSelectPair, nPerms = 1000 }) {
  const metricMeta = CROSS_ATLAS_METRICS.find(m => m.id === metricKey) || CROSS_ATLAS_METRICS[0];
  const cellW = 148;
  const cellH = 88;
  const padL = 136;
  const padT = 56;
  const padR = 16;
  const padB = 24;
  const W = padL + 3 * cellW + padR;
  const H = padT + 3 * cellH + padB;

  return (
    <div className="bm-svg-wrap">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="bm-svg-chart"
        role="img"
        aria-label={`3 by 3 Cross-Atlas Transfer Heatmap showing ${metricMeta.label}`}
      >
        {/* Axis titles */}
        <text x={padL + (3 * cellW) / 2} y={16} textAnchor="middle" fontSize="11" fontWeight="700" fill="#475569">
          TARGET ATLAS B (Specificity Matrix Sᴮ — Strictly Isolated) →
        </text>
        <text
          x={18}
          y={padT + (3 * cellH) / 2}
          textAnchor="middle"
          fontSize="11"
          fontWeight="700"
          fill="#475569"
          transform={`rotate(-90 18 ${padT + (3 * cellH) / 2})`}
        >
          SOURCE ATLAS A (Cell Sets Cₜᴬ)
        </text>

        {/* Column headers (Target Atlas B) */}
        {MECHANISTIC_ATLAS_ORDER.map((atlasId, cIdx) => {
          const meta = MECHANISTIC_ATLAS_META[atlasId];
          const cx = padL + cIdx * cellW + cellW / 2;
          return (
            <text key={`col-${atlasId}`} x={cx} y={39} textAnchor="middle" fontSize="12" fontWeight="700" fill="#0f172a">
              {meta.compactLabel} ({meta.code})
            </text>
          );
        })}

        {/* Row headers (Source Atlas A) */}
        {MECHANISTIC_ATLAS_ORDER.map((atlasId, rIdx) => {
          const meta = MECHANISTIC_ATLAS_META[atlasId];
          const cy = padT + rIdx * cellH + cellH / 2;
          return (
            <text key={`row-${atlasId}`} x={padL - 12} y={cy + 4} textAnchor="end" fontSize="12" fontWeight="700" fill="#0f172a">
              {meta.compactLabel} ({meta.code})
            </text>
          );
        })}

        {/* 3x3 cells */}
        {cells.map(cell => {
          const x = padL + cell.colIndex * cellW + 4;
          const y = padT + cell.rowIndex * cellH + 4;
          const w = cellW - 8;
          const h = cellH - 8;
          const pairKey = `${cell.sourceAtlas}->${cell.targetAtlas}`;
          const isSelected = pairKey === selectedPairKey;
          const colors = heatmapFill(cell.value, cell.format, cell.isDiagonal);
          const displayVal = cell.format === 'shift' ? formatShift(cell.value, 2) : formatOR(cell.value);
          const isSig = cell.pVal != null && cell.pVal < 0.05;
          const isCwSelf = cell.sourceAtlas === 'CellWeaver_scBaseCount' && cell.targetAtlas === 'CellWeaver_scBaseCount';

          return (
            <g
              key={pairKey}
              role="button"
              tabIndex={0}
              className="bm-svg-interactive"
              style={{ cursor: 'pointer' }}
              onClick={() => onSelectPair(cell.sourceAtlas, cell.targetAtlas)}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectPair(cell.sourceAtlas, cell.targetAtlas);
                }
              }}
              aria-label={`${cell.sourceAtlas} to ${cell.targetAtlas}: ${metricMeta.label} ${displayVal}`}
            >
              <title>
                {cell.sourceAtlas} → {cell.targetAtlas} ({cell.isDiagonal ? 'Diagonal self-projection' : 'Off-diagonal transfer'}): {metricMeta.label} = {displayVal}, p = {formatPValue(cell.pVal, nPerms)}, n = {cell.evaluatedUnits?.toLocaleString()} units, median projected target cells = {cell.medianProjectedTargetCells}
              </title>
              <rect
                x={x}
                y={y}
                width={w}
                height={h}
                rx="10"
                fill={colors.bg}
                stroke={isSelected ? '#0f172a' : cell.isDiagonal ? '#a78bfa' : '#e2e8f0'}
                strokeWidth={isSelected ? '2.8' : cell.isDiagonal ? '1.6' : '1'}
                strokeDasharray={cell.isDiagonal && !isSelected ? '4 2' : undefined}
              />
              {cell.isDiagonal && (
                <text x={x + w - 8} y={y + 15} textAnchor="end" fontSize="9.5" fontWeight="700" fill={colors.fg} opacity="0.85">
                  {isCwSelf ? 'DIAG · DILUTED' : 'DIAG'}
                </text>
              )}
              <text x={x + w / 2} y={y + 38} textAnchor="middle" fontSize="16" fontWeight="800" fill={colors.fg} className="bm-svg-num">
                {displayVal}{isSig ? ' *' : ''}
              </text>
              <text x={x + w / 2} y={y + 56} textAnchor="middle" fontSize="10" fill={colors.fg} opacity="0.9" className="bm-svg-num">
                {formatPClause(cell.pVal, nPerms)} · n={(cell.evaluatedUnits || 0).toLocaleString()}
              </text>
              <text x={x + w / 2} y={y + 70} textAnchor="middle" fontSize="9.5" fill={colors.fg} opacity="0.82" className="bm-svg-num">
                med {cell.medianProjectedTargetCells != null ? Math.round(cell.medianProjectedTargetCells) : '—'} proj. cells
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * SVG Chart D: Shared Matched vs Unmatched Forest Plot (Pillars 4 & 5b)
 * ========================================================================= */
function MatchedOutcomesForestPlot({ rows, ariaLabel, axisTitle, nPerms = 1000 }) {
  const plottable = (rows || []).filter(r => r.estimate != null && Number.isFinite(Number(r.estimate)));
  if (!plottable.length) {
    return <p className="bm-control-note">No matched estimates available.</p>;
  }

  const allVals = [0];
  plottable.forEach(r => {
    allVals.push(r.estimate);
    if (Array.isArray(r.ci95) && r.ci95.length === 2) {
      allVals.push(r.ci95[0], r.ci95[1]);
    }
  });
  const xMin = Math.min(...allVals, -0.05) - 0.015;
  const xMax = Math.max(...allVals, 0.09) + 0.015;
  const span = Math.max(xMax - xMin, 0.1);

  const rowH = 31;
  const padL = 200;
  const padR = 200;
  const padT = 26;
  const padB = 34;
  const W = 820;
  const H = padT + plottable.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const tickValues = [xMin + span * 0.1, 0, xMax - span * 0.1];

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label={ariaLabel}>
        <text x={Math.max(padL + 6, zeroX - 8)} y={padT - 10} textAnchor="end" className="bm-svg-cue">
          ← Arm 0 Higher
        </text>
        <text x={Math.min(W - padR - 6, zeroX + 8)} y={padT - 10} textAnchor="start" className="bm-svg-cue is-pos">
          Arm 1 Higher →
        </text>

        {plottable.map((r, idx) => (
          <g key={`band-${r.id}`}>
            <rect
              x={0}
              y={padT + idx * rowH}
              width={W}
              height={rowH}
              fill={r.tier === 'matched3' ? '#f5f3ff' : idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
            />
            {idx > 0 && idx % 3 === 0 && (
              <line x1={0} y1={padT + idx * rowH} x2={W} y2={padT + idx * rowH} stroke="#dfd8f3" strokeWidth="1.2" />
            )}
          </g>
        ))}

        {tickValues.map((tv, i) => (
          <line
            key={`grid-${i}`}
            x1={xScale(tv)}
            y1={padT}
            x2={xScale(tv)}
            y2={H - padB}
            stroke={tv === 0 ? '#475569' : '#e2e8f0'}
            strokeWidth={tv === 0 ? '1.5' : '0.9'}
            strokeDasharray={tv === 0 ? '4 3' : '2 3'}
          />
        ))}

        {plottable.map((r, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const cx = xScale(r.estimate);
          const loX = xScale(r.ci95?.[0] ?? r.estimate);
          const hiX = xScale(r.ci95?.[1] ?? r.estimate);
          const sig = r.pTwoSided != null && r.pTwoSided < 0.05;
          const color = !sig
            ? '#64748b'
            : r.estimate >= 0
              ? '#15803d'
              : '#b91c1c';
          return (
            <g key={r.id} className="bm-svg-row">
              <title>
                {r.label} (Arm 1 n={r.nArm1}, Arm 0 n={r.nArm0}): Δ {formatShift(r.estimate)} [95% CI {formatShift(r.ci95?.[0], 1)} to {formatShift(r.ci95?.[1], 1)}], 2-sided {formatPClause(r.pTwoSided, nPerms)}, OR={formatOR(r.orVal, r.orCi95)}
              </title>
              <text x={padL - 12} y={y + 4} textAnchor="end" className="bm-svg-row-lbl" fontWeight={r.tier === 'matched3' ? '700' : '500'}>
                <tspan fill={MECHANISTIC_ATLAS_META[r.atlasId].color} fontWeight="700">{r.atlasCode}</tspan>{' '}
                <tspan>{r.tier === 'raw' ? 'Raw Unmatched' : r.tier === 'matched2' ? '2-Way Matched' : '3-Way Matched'}</tspan>
              </text>
              <line x1={loX} y1={y} x2={hiX} y2={y} stroke={color} strokeWidth="2.2" strokeLinecap="round" opacity="0.88" />
              <line x1={loX} y1={y - 5} x2={loX} y2={y + 5} stroke={color} strokeWidth="1.6" />
              <line x1={hiX} y1={y - 5} x2={hiX} y2={y + 5} stroke={color} strokeWidth="1.6" />
              {sig && <circle cx={cx} cy={y} r="8" fill={color} opacity="0.16" />}
              <circle
                cx={cx}
                cy={y}
                r={r.tier === 'matched3' ? 5.2 : 4.2}
                fill={sig ? color : '#ffffff'}
                stroke={color}
                strokeWidth="2.2"
              />
              <text x={W - padR + 10} y={y + 4} className="bm-svg-val" fill={sig ? '#0f172a' : '#475569'} fontWeight={r.tier === 'matched3' ? '700' : '500'}>
                {formatShift(r.estimate)}
                <tspan className="bm-svg-row-n"> · {formatPClause(r.pTwoSided, nPerms)} · OR {formatOR(r.orVal)}</tspan>
              </text>
            </g>
          );
        })}

        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#cbd5e1" strokeWidth="1.1" />
        {tickValues.map((tv, i) => (
          <g key={`xt-${i}`}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#94a3b8" />
            <text x={xScale(tv)} y={H - 12} textAnchor="middle" className="bm-svg-tick">
              {tv === 0 ? '0.0 pp' : formatShift(tv, 1)}
            </text>
          </g>
        ))}
        <text x={padL + plotW / 2} y={H - 1} textAnchor="middle" className="bm-svg-axis-title">
          {axisTitle}
        </text>
      </svg>
    </div>
  );
}

/* =========================================================================
 * SVG Chart E: Pillar 5b CT.gov Funnel & Exact Stacked Rejection Ledger
 * ========================================================================= */
function CtgovFunnelAndLedgerSvg({ ledger }) {
  if (!ledger || !ledger.totalPrimaryOutcomes) return null;

  const steps = [
    { label: 'Candidate NCTs', count: ledger.candidateNcts, color: '#0f172a' },
    { label: 'hasResults = true', count: ledger.fetchedHasResultsTrials, color: '#312e81' },
    { label: 'PRIMARY Outcomes', count: ledger.totalPrimaryOutcomes, color: '#5b21b6' },
    { label: 'Mapped Single HPO', count: ledger.mappedSingleHpo, color: '#15803d' },
    { label: 'Adjudicated Units', count: ledger.deduplicatedAdjudicatedUnits, color: '#7c3aed' },
  ];

  const W = 820;
  const H = 205;
  const stepW = 144;
  const gap = 16;
  const startX = (W - (steps.length * stepW + (steps.length - 1) * gap)) / 2;
  const barX = 24;
  const barW = W - 48;
  const barY = 114;
  const barH = 26;

  let cursorX = barX;
  const segRects = ledger.segments.map(seg => {
    const w = (seg.pct / 100) * barW;
    const rect = { ...seg, x: cursorX, w };
    cursorX += w;
    return rect;
  });

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <div className="bm-chart-legend-row">
        <span className="bm-chart-legend-title">
          ClinicalTrials.gov Primary-Endpoint Funnel &amp; Exact Rejection Ledger
        </span>
        <span className={`bm-pill-tag ${ledger.valid ? 'is-green' : 'is-danger'}`}>
          Exact Partition Check: {ledger.mappedSingleHpo.toLocaleString()} + {ledger.rejectedSum.toLocaleString()} = {ledger.totalPrimaryOutcomes.toLocaleString()} {ledger.valid ? '✓' : '✗'}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="bm-svg-chart"
        role="img"
        aria-label="ClinicalTrials.gov primary endpoint funnel and exact stacked rejection ledger"
      >
        {/* Top funnel steps */}
        {steps.map((s, idx) => {
          const x = startX + idx * (stepW + gap);
          const y = 14;
          return (
            <g key={s.label}>
              <rect x={x} y={y} width={stepW} height={58} rx="10" fill={s.color} />
              <text x={x + stepW / 2} y={y + 24} textAnchor="middle" fontSize="16" fontWeight="800" fill="#ffffff" className="bm-svg-num">
                {s.count.toLocaleString()}
              </text>
              <text x={x + stepW / 2} y={y + 44} textAnchor="middle" fontSize="10.5" fontWeight="600" fill="#e2e8f0">
                {s.label}
              </text>
              {idx < steps.length - 1 && (
                <text x={x + stepW + gap / 2} y={y + 34} textAnchor="middle" fontSize="14" fontWeight="700" fill="#7c3aed">
                  →
                </text>
              )}
            </g>
          );
        })}

        {/* Stacked Rejection Ledger label */}
        <text x={barX} y={102} fontSize="11" fontWeight="700" fill="#334155">
          Exact Partition of {ledger.totalPrimaryOutcomes.toLocaleString()} PRIMARY Outcomes (100.0% accounted):
        </text>

        {/* Stacked horizontal bar */}
        <clipPath id="bm-ctgov-bar-clip">
          <rect x={barX} y={barY} width={barW} height={barH} rx="7" />
        </clipPath>
        <g clipPath="url(#bm-ctgov-bar-clip)">
          {segRects.map(seg => (
            <g key={seg.key}>
              <title>{seg.label}: {seg.count.toLocaleString()} ({seg.pct.toFixed(1)}%)</title>
              <rect x={seg.x} y={barY} width={Math.max(1, seg.w)} height={barH} fill={seg.color} />
              {seg.w > 54 && (
                <text
                  x={seg.x + seg.w / 2}
                  y={barY + 17}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight="700"
                  fill="#ffffff"
                  className="bm-svg-num"
                >
                  {seg.pct.toFixed(1)}%
                </text>
              )}
            </g>
          ))}
        </g>

        {/* Legend row under bar */}
        {segRects.map((seg, idx) => {
          const col = idx % 3;
          const row = Math.floor(idx / 3);
          const lx = barX + col * 260;
          const ly = 162 + row * 22;
          return (
            <g key={`leg-${seg.key}`}>
              <rect x={lx} y={ly - 9} width="10" height="10" rx="2.5" fill={seg.color} />
              <text x={lx + 16} y={ly} fontSize="11" fill="#0f172a" className="bm-svg-num">
                <tspan fontWeight="700">{seg.label}:</tspan> {seg.count.toLocaleString()} ({seg.pct.toFixed(1)}%)
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * MAIN TAB 4 COMPONENT: MechanisticValidationTab
 * ========================================================================= */
export default function MechanisticValidationTab({
  mechData,
  mechError,
  atlas,
  onAtlasChange,
  nullKind,
  onNullKindChange,
  crossAtlasMetric,
  onCrossAtlasMetricChange,
}) {
  // Pillar 1 filter state
  const [p1Query, setP1Query] = useState('');
  const [p1Status, setP1Status] = useState('all');
  const [p1Recovery, setP1Recovery] = useState('all');
  const [p1Sort, setP1Sort] = useState('logoMeanSpecificityPct');

  // Pillar 2 filter & chart metric state
  const [p2Metric, setP2Metric] = useState('hubnessNull');
  const [p2Class, setP2Class] = useState('all');
  const [p2Query, setP2Query] = useState('');

  // Pillar 3 selected pair state
  const [selectedPair, setSelectedPair] = useState({
    source: 'HumanCellLandscape',
    target: 'DescartesHuman',
  });

  // Pillar 4 & 5b Common Support toggles
  const [p4Scope, setP4Scope] = useState('full');
  const [p5bScope, setP5bScope] = useState('full');

  // Pillar 5a filter state
  const [p5aQuery, setP5aQuery] = useState('');
  const [p5aOutcomeFilter, setP5aOutcomeFilter] = useState('all');

  const takeaways = useMemo(() => getExecutiveTakeaways(mechData), [mechData]);
  const p1Summaries = useMemo(() => getPillar1AtlasSummaries(mechData), [mechData]);
  const p1Cases = useMemo(() => getPillar1Cases(mechData, atlas), [mechData, atlas]);
  const p1Filtered = useMemo(
    () => filterPillar1Cases(p1Cases, { q: p1Query, status: p1Status, recovery: p1Recovery, sortBy: p1Sort, sortDir: 'desc' }),
    [p1Cases, p1Query, p1Status, p1Recovery, p1Sort],
  );

  const p2Data = useMemo(() => getPillar2ComparisonData(mechData), [mechData]);
  const p2ActiveAtlas = useMemo(
    () => p2Data.atlases.find(a => a.atlasId === atlas) || p2Data.atlases[0] || null,
    [p2Data, atlas],
  );
  const p2Assessments = useMemo(
    () => filterPillar2Assessments(mechData, { atlas, mechanismClass: p2Class, q: p2Query }),
    [mechData, atlas, p2Class, p2Query],
  );

  const p3Coverage = useMemo(() => getPillar3CoverageRows(mechData), [mechData]);
  const p3Cells = useMemo(() => getPillar3MatrixCells(mechData, crossAtlasMetric), [mechData, crossAtlasMetric]);
  const activePairObj = useMemo(
    () => getCrossAtlasPair(mechData, selectedPair.source, selectedPair.target),
    [mechData, selectedPair],
  );

  const p4CommonMeta = useMemo(() => getPillar4CommonSupportMeta(mechData), [mechData]);
  const p4Comparison = useMemo(() => getPillar4FullVsCommonComparison(mechData), [mechData]);
  const p4ForestRows = useMemo(
    () => getPillar4ForestRows(mechData, { commonSupport: p4Scope === 'common' }),
    [mechData, p4Scope],
  );
  const p4Balance = useMemo(() => getPillar4BalanceSummary(mechData), [mechData]);
  const p4ActiveBalance = useMemo(
    () => p4Balance.find(b => b.atlasId === atlas) || p4Balance[0] || null,
    [p4Balance, atlas],
  );

  const ctgovLedger = useMemo(
    () => validateCtgovFunnelLedger(mechData?.pillar5Endpoints?.ctgov),
    [mechData],
  );
  const p5bAudit = useMemo(() => getPillar5bDirectionalityAudit(mechData), [mechData]);
  const p5bCommonMeta = useMemo(() => getPillar5bCommonSupportMeta(mechData), [mechData]);
  const p5bForestRows = useMemo(
    () => getPillar5bForestRows(mechData, { commonSupport: p5bScope === 'common' }),
    [mechData, p5bScope],
  );
  const p5aData = useMemo(() => getPillar5aMultiEndpointData(mechData, atlas), [mechData, atlas]);
  const p5aFilteredAssessments = useMemo(() => {
    const q = p5aQuery.trim().toLowerCase();
    return (p5aData.assessments || []).filter(item => {
      if (p5aOutcomeFilter !== 'all' && !(item.distinctOutcomes || []).includes(p5aOutcomeFilter)) return false;
      if (q) {
        const hay = [
          item.assessmentId,
          item.therapyName,
          item.disease,
          ...(item.therapeuticTargets || []),
          ...(item.endpoints || []).flatMap(ep => [ep.endpoint, ep.hpoId, ep.hpoLabel, ep.mapping, ep.outcome]),
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [p5aData, p5aQuery, p5aOutcomeFilter]);

  if (mechError) {
    return (
      <div className="bm-status-banner" role="alert">
        <strong>Unable to load 5-pillar mechanistic benchmark snapshot:</strong> {mechError}
      </div>
    );
  }
  if (!mechData) {
    return (
      <div className="bm-status-banner" role="status">
        Loading 5-pillar causal &amp; mechanistic benchmark snapshot (<code>mechanisticBenchmark.json</code>)…
      </div>
    );
  }

  const nPerms = mechData.nPermutations || 1000;
  const activeAtlasMeta = MECHANISTIC_ATLAS_META[atlas] || MECHANISTIC_ATLAS_META.DescartesHuman;
  const dhOls = mechData.pillar1Logo?.atlases?.DescartesHuman?.olsConcordance;
  const hclOls = mechData.pillar1Logo?.atlases?.HumanCellLandscape?.olsConcordance;
  const cwOls = mechData.pillar1Logo?.atlases?.CellWeaver_scBaseCount?.olsConcordance;
  const driftHpos = dhOls?.upstreamAssetDriftHpos || [];

  const jumpTo = id => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <>
      {/* Unified Control Toolbar + Quick Pillar Navigation */}
      <section className="bm-toolbar" aria-label="Causal and mechanistic benchmark controls">
        <div className="bm-toolbar-row">
          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Active Atlas</span>
            <div className="bm-segmented" role="group" aria-label="Select active atlas for tables and LOGO chart">
              {MECHANISTIC_ATLAS_ORDER.map(id => (
                <button
                  key={id}
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={atlas === id}
                  onClick={() => onAtlasChange(id)}
                >
                  {MECHANISTIC_ATLAS_META[id].compactLabel}
                </button>
              ))}
            </div>
          </div>

          <span className="bm-toolbar-divider" aria-hidden="true" />

          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Null</span>
            <div className="bm-segmented" role="group" aria-label="Select primary null comparison">
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={nullKind === 'hubnessNull'}
                onClick={() => onNullKindChange('hubnessNull')}
              >
                Δ Hubness
              </button>
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={nullKind === 'branchSwapNull'}
                onClick={() => onNullKindChange('branchSwapNull')}
              >
                Δ HPO-Branch
              </button>
            </div>
          </div>

          <span className="bm-toolbar-divider" aria-hidden="true" />

          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Jump</span>
            <div className="bm-mech-jump-pills">
              {[
                ['mech-p1', 'P1 · LOGO'],
                ['mech-p2', 'P2 · Mechanism'],
                ['mech-p3', 'P3 · 3×3 Transfer'],
                ['mech-p4', 'P4 · Matched'],
                ['mech-p5', 'P5 · Endpoints'],
              ].map(([id, label]) => (
                <button key={id} type="button" className="bm-jump-chip" onClick={() => jumpTo(id)}>
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="bm-toolbar-meta">
          <span>
            Preregistered protocol: <code>{mechData.methodsDocPath}</code> (commit <code>{String(mechData.methodsCommitSha || '').slice(0, 8)}</code>) · Zero post-hoc reclassification
          </span>
          <span>
            Gates: OLS Concordance <strong>{mechData.gates?.pillar1OlsConcordance1e10 ? '✓' : '✗'}</strong> · Lineage Coverage ≥50% <strong>{mechData.gates?.pillar3LineageCoverageGe50Pct ? '✓' : '✗'}</strong> · Seed <code>{mechData.seed}</code> · {nPerms.toLocaleString()} perms
          </span>
        </div>
      </section>

      {/* Executive 5-Pillar Takeaway Strip */}
      <section className="bm-takeaway-strip" aria-label="Five-pillar executive summary">
        {takeaways.map(item => (
          <button
            key={item.id}
            type="button"
            className={`bm-takeaway-tile ${item.tone}`}
            onClick={() => jumpTo(`mech-p${item.id.split('-')[1]}`)}
          >
            <div className="bm-takeaway-top">
              <span className="bm-takeaway-kicker">{item.pillar}</span>
              <span className={`bm-takeaway-verdict ${item.tone}`}>{item.verdict}</span>
            </div>
            <strong className="bm-takeaway-headline">{item.headline}</strong>
            <span className="bm-takeaway-detail">{item.detail}</span>
          </button>
        ))}
      </section>

      {/* =====================================================================
       * PILLAR 1: LOGO Monogenic Cell-Autonomous Validation
       * ===================================================================== */}
      <section id="mech-p1" className="bm-card" aria-label="Pillar 1 LOGO monogenic cell-autonomous validation">
        <div className="bm-card-head">
          <div>
            <h2>Pillar 1 · Leave-One-Gene-Out (LOGO) Monogenic Cell-Autonomous Validation</h2>
            <p>
              Removes the target gene, causal disease gene, and all prespecified paralogs/complex subunits (e.g. <code>SMN1+SMN2+GEMIN*</code>, <code>DMD+UTRN+DGC</code>, <code>BCL11A+HBB</code>) from both the HPO vector and regression universe before re-running exact standardized OLS and global BH FDR across all cell types.
            </p>
          </div>
          <span className="bm-pill-tag is-green">
            Zero-Leakage OLS · {mechData.pillar1Logo?.uniqueClassITargetHpoPairs} Class I (Gene, HPO) Pairs
          </span>
        </div>

        {/* 3-Atlas Side-by-Side KPI Cards */}
        <div className="bm-mech-3col">
          {p1Summaries.map(s => {
            const isSelected = s.atlasId === atlas;
            const activeNull = s.logo?.[nullKind] || s.logo?.hubnessNull;
            const altNull = nullKind === 'hubnessNull' ? s.logo?.branchSwapNull : s.logo?.hubnessNull;
            return (
              <div
                key={s.atlasId}
                role="button"
                tabIndex={0}
                aria-pressed={isSelected}
                className={`bm-compare-card ${isSelected ? 'is-active' : ''}`}
                onClick={() => onAtlasChange(s.atlasId)}
                onKeyDown={e => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onAtlasChange(s.atlasId);
                  }
                }}
              >
                <div className="bm-compare-top">
                  <div className="bm-compare-titles">
                    <span className="bm-compare-kicker">{s.meta.shortLabel}</span>
                    <span className="bm-pill-tag is-green">
                      {s.recovery?.recoveredInLogoSigSetCount}/{s.recovery?.profiledInAtlasCount} Rescued ({formatPct(s.recovery?.recoveryRateAmongProfiled)})
                    </span>
                  </div>
                  {isSelected && <span className="bm-active-dot">Active</span>}
                </div>
                <div className="bm-mech-p1-metrics">
                  <div>
                    <span>LOGO {nullKind === 'hubnessNull' ? 'Δ Hub' : 'Δ Branch'}</span>
                    <strong className="is-pos">{formatShift(activeNull?.meanShift)}</strong>
                    <small>{formatPClause(activeNull?.pEnrich, nPerms)}</small>
                  </div>
                  <div>
                    <span>LOGO Mean Spec.</span>
                    <strong>{formatPct(s.logo?.observed?.meanSpecificityPct)}</strong>
                    <small>LOGO−Full {formatShift(s.logoVsFullDelta?.meanLogoMinusFull)}</small>
                  </div>
                  <div>
                    <span>Top-10% OR</span>
                    <strong>{formatOR(activeNull?.topCellTopDecileOR)}</strong>
                    <small>{nullKind === 'hubnessNull' ? 'Δ Branch' : 'Δ Hub'} {formatShift(altNull?.meanShift, 1)}</small>
                  </div>
                  <div>
                    <span>Rescued Rank</span>
                    <strong>#{s.recovery?.medianBestRank != null ? Number(s.recovery.medianBestRank).toFixed(1) : '—'}</strong>
                    <small>Med {formatPct(s.recovery?.medianBestPercentile, 1)}</small>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* OLS Concordance & 4-HPO Upstream Drift Note */}
        <div className="bm-inline-callout bm-callout-slate" role="note" style={{ marginTop: 14 }}>
          <strong>OLS Exact-Concordance Audit:</strong>{' '}
          <code>CellWeaver_scBaseCount</code> matches stored OLS within <code>1e-10</code> on{' '}
          <strong>{cwOls?.exactMatchWithin1e10Hpos}/{cwOls?.checkedHpos}</strong> HPOs (max diff{' '}
          <code>{cwOls?.maxAbsEstimateDiff != null ? Number(cwOls.maxAbsEstimateDiff).toExponential(2) : '—'}</code>).{' '}
          <code>DescartesHuman</code> (<strong>{dhOls?.exactMatchWithin1e10Hpos}/{dhOls?.checkedHpos}</strong> exact, median diff{' '}
          <code>{dhOls?.medianAbsEstimateDiff != null ? Number(dhOls.medianAbsEstimateDiff).toExponential(2) : '—'}</code>) and{' '}
          <code>HumanCellLandscape</code> (<strong>{hclOls?.exactMatchWithin1e10Hpos}/{hclOls?.checkedHpos}</strong> exact, median diff{' '}
          <code>{hclOls?.medianAbsEstimateDiff != null ? Number(hclOls.medianAbsEstimateDiff).toExponential(2) : '—'}</code>) show known{' '}
          <code>≤ 0.009</code> upstream <code>MSTExplorer v0.1.10 hpo_matrix.rds</code> severity-weight drift on 4 HPOs:{' '}
          {driftHpos.map((d, idx) => (
            <span key={d.hpoId}>
              {idx > 0 ? ', ' : ''}
              <code>{d.hpoId}</code> (Δ≤{Number(d.maxAbsEstimateDiff).toFixed(4)})
            </span>
          ))}.
        </div>

        {/* Interactive SVG Full-vs-LOGO Specificity & Rescued-Lineage Rank Chart */}
        <Pillar1LogoChart cases={p1Cases} atlasLabel={activeAtlasMeta.shortLabel} />

        {/* Filterable / Searchable Per-Case LOGO Table */}
        <div className="bm-filter-bar">
          <input
            type="search"
            placeholder="Filter LOGO cases by gene, HPO, disease, cell, or excluded paralog (e.g. SMN1, SMN2, CFTR)…"
            value={p1Query}
            onChange={e => setP1Query(e.target.value)}
            aria-label="Filter Pillar 1 LOGO cases"
          />
          <select value={p1Status} onChange={e => setP1Status(e.target.value)} aria-label="Filter LOGO status">
            <option value="all">Status: All ({p1Cases.length})</option>
            <option value="evaluated">Evaluated (LOGO)</option>
            <option value="insufficient_remaining_hpo_genes">Insufficient remaining genes (&lt;4)</option>
            <option value="target_not_in_hpo_gene_set">Target not in HPO set</option>
            <option value="target_not_in_atlas">Target absent from atlas</option>
            <option value="hpo_not_tested_in_atlas">HPO not tested in atlas</option>
          </select>
          <select value={p1Recovery} onChange={e => setP1Recovery(e.target.value)} aria-label="Filter rescued lineage recovery">
            <option value="all">Rescued Lineage: All</option>
            <option value="recovered">Recovered in LOGO C_t (q &lt; 0.05)</option>
            <option value="profiled_not_sig">Profiled, not significant</option>
            <option value="not_profiled">Lineage not profiled in atlas</option>
          </select>
          <select value={p1Sort} onChange={e => setP1Sort(e.target.value)} aria-label="Sort Pillar 1 LOGO table">
            <option value="logoMeanSpecificityPct">Sort: LOGO Specificity %</option>
            <option value="rescuedBestPercentile">Sort: Rescued Lineage %</option>
            <option value="targetGene">Sort: Target Gene</option>
            <option value="hpoId">Sort: HPO ID</option>
          </select>
          <span className="bm-control-note">
            Showing {p1Filtered.length} of {p1Cases.length} ({activeAtlasMeta.compactLabel})
          </span>
        </div>

        <div className="bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th>Target &amp; Disease</th>
                <th>HPO Phenotype</th>
                <th>Excluded / Removed Paralogs</th>
                <th>Status</th>
                <th className="num">Full → LOGO Spec. (Δ)</th>
                <th>Rescued Human Lineage &amp; LOGO Rank</th>
              </tr>
            </thead>
            <tbody>
              {p1Filtered.map(c => (
                <tr key={c.id}>
                  <td>
                    <Link to={`/evidence?tab=variants&gene=${encodeURIComponent(c.targetGene)}`}>
                      <strong>{c.targetGene}</strong>
                    </Link>
                    <div className="bm-control-note">{c.diseaseName}</div>
                  </td>
                  <td>
                    <Link to={`/phenotype?hpo=${encodeURIComponent(c.hpoId)}&jump=${encodeURIComponent(c.hpoId)}&atlas=${encodeURIComponent(atlas)}&db_type=${encodeURIComponent(atlas)}`}>
                      {c.hpoLabel}
                    </Link>
                    <div className="bm-control-note">
                      <code>{c.hpoId}</code>
                      {c.nPosFull != null && ` · n_genes ${c.nPosFull}${c.nPosLogo != null ? ` → ${c.nPosLogo}` : ''}`}
                    </div>
                  </td>
                  <td>
                    {c.excludedOrRemovedGenes.length > 0 ? (
                      <div className="bm-paralog-list">
                        {c.excludedOrRemovedGenes.map(g => (
                          <code key={g} className="bm-gene-chip">{g}</code>
                        ))}
                      </div>
                    ) : (
                      <span className="bm-control-note">—</span>
                    )}
                    <div className="bm-control-note">
                      {c.isEvaluated ? 'Removed from HPO + background' : 'Prespecified exclusion set'}
                    </div>
                  </td>
                  <td>
                    <span className={logoStatusBadgeClass(c.status)}>
                      {LOGO_STATUS_LABELS[c.status] || c.status}
                    </span>
                  </td>
                  <td className="num">
                    {c.isEvaluated ? (
                      <>
                        <strong>{formatPct(c.logoMeanSpecificityPct)}</strong>
                        <div className="bm-control-note">
                          Full {formatPct(c.fullMeanSpecificityPct)} ({formatShift(c.logoMinusFull)})
                        </div>
                      </>
                    ) : (
                      <span className="bm-control-note">—</span>
                    )}
                  </td>
                  <td>
                    {c.isEvaluated ? (
                      c.rescuedLineageStatus === 'lineage_not_profiled_in_atlas' ? (
                        <span className="bm-pill-tag is-warn">
                          {RESCUED_LINEAGE_STATUS_LABELS.lineage_not_profiled_in_atlas}
                        </span>
                      ) : (
                        <>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center' }}>
                            <span className={c.rescuedInLogoSigSet ? 'bm-pill-tag is-green' : 'bm-pill-tag'}>
                              {c.rescuedInLogoSigSet ? 'Recovered ✓' : 'Not sig.'}
                            </span>
                            <strong>Rank #{c.rescuedBestRank ?? '—'}</strong>
                            <span className="bm-control-note">({formatPct(c.rescuedBestPercentile, 1)})</span>
                          </div>
                          <div className="bm-control-note">
                            {c.rescuedBestCell ? c.rescuedBestCell.replaceAll('_', ' ') : '—'}
                            {c.rescuedLineages?.length > 0 && ` · [${c.rescuedLineages.map(formatLineageLabel).join(', ')}]`}
                          </div>
                        </>
                      )
                    ) : (
                      <span className="bm-control-note">—</span>
                    )}
                  </td>
                </tr>
              ))}
              {!p1Filtered.length && (
                <tr>
                  <td colSpan={6}>No LOGO cases match the current filters.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* =====================================================================
       * PILLAR 2: Blind A Priori Mechanism Partition (86/86)
       * ===================================================================== */}
      <section id="mech-p2" className="bm-card" aria-label="Pillar 2 blind a priori mechanism partition">
        <div className="bm-card-head">
          <div>
            <h2>Pillar 2 · Blind <em>A Priori</em> Mechanism Partition ({p2Data.totalAssessments}/86 Assessments)</h2>
            <p>
              All 86 curated assessments classified strictly from pharmacology and anatomical site of action before computing atlas scores: <strong>Class I Cell-Autonomous (n={p2Data.partitionCounts.class_i_cell_autonomous})</strong> vs <strong>Class II Remote Sink / Cross-Correction / Bypass (n={p2Data.partitionCounts.class_ii_remote_bypass})</strong> vs <strong>Class III Oncology / Immune / Non-Gene (n={p2Data.partitionCounts.class_iii_oncology_immune_other})</strong>.
            </p>
          </div>
          <div className="bm-segmented" role="group" aria-label="Select Pillar 2 chart metric">
            {[
              ['hubnessNull', 'Δ Hub'],
              ['branchSwapNull', 'Δ Branch'],
              ['meanSpec', 'Mean Spec. %'],
            ].map(([id, label]) => (
              <button
                key={id}
                type="button"
                className="bm-seg-btn"
                aria-pressed={p2Metric === id}
                onClick={() => setP2Metric(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <Pillar2MechanismChart comparisonData={p2Data} metricMode={p2Metric} nPerms={nPerms} />

        {/* Class I vs Class II Statistical Contrast Table across all 3 Atlases */}
        <div className="bm-table-wrap" style={{ marginBottom: 14 }}>
          <table className="bm-table">
            <thead>
              <tr>
                <th>Atlas</th>
                <th className="num">Unit-Level Δ (I − II) &amp; 95% CI</th>
                <th className="num">Unit MW p / 10k-Perm p</th>
                <th className="num">Assessment-Clustered Δ (I − II)</th>
                <th className="num">Cluster MW p / 10k-Perm p</th>
                <th className="num">Class I vs Hepatic Sink Δ (Perm p)</th>
              </tr>
            </thead>
            <tbody>
              {p2Data.atlases.map(a => {
                const u = a.contrast?.unitLevel;
                const cl = a.contrast?.assessmentClustered;
                const hep = a.contrast?.classIVsHepaticSinkAssessmentClustered;
                return (
                  <tr key={a.atlasId} className={a.atlasId === atlas ? 'bm-row-highlight' : ''}>
                    <td>
                      <strong style={{ color: a.meta.color }}>{a.meta.shortLabel}</strong>
                      <div className="bm-control-note">
                        Units: {u?.n1} vs {u?.n2} · Assess: {cl?.n1} vs {cl?.n2}
                      </div>
                    </td>
                    <td className="num">
                      <strong className="bm-text-pos">{formatShift(u?.meanDiff)}</strong>{' '}
                      <span className="bm-control-note">
                        ({formatShift(u?.meanDiffCi95?.[0], 1)}..{formatShift(u?.meanDiffCi95?.[1], 1)})
                      </span>
                    </td>
                    <td className="num">
                      {formatPValue(u?.mannWhitneyP, 100000)} / <strong>{formatPValue(u?.permPValueTwoSided, u?.nPermutations || 10000)}</strong>
                    </td>
                    <td className="num">
                      <strong>{formatShift(cl?.meanDiff)}</strong>{' '}
                      <span className="bm-control-note">
                        ({formatShift(cl?.meanDiffCi95?.[0], 1)}..{formatShift(cl?.meanDiffCi95?.[1], 1)})
                      </span>
                    </td>
                    <td className="num">
                      {formatPValue(cl?.mannWhitneyP, 100000)} / <strong>{formatPValue(cl?.permPValueTwoSided, cl?.nPermutations || 10000)}</strong>
                    </td>
                    <td className="num">
                      {formatShift(hep?.meanDiff)} ({formatPValue(hep?.permPValueTwoSided, hep?.nPermutations || 10000)})
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Class II Sub-classes for Active Atlas */}
        {p2ActiveAtlas?.subclasses?.length > 0 && (
          <div className="bm-mech-subclasses">
            {p2ActiveAtlas.subclasses.map(sc => (
              <div key={sc.subId} className="bm-mech-sub-card">
                <span className="bm-kpi-label">{sc.label}</span>
                <strong>{formatPct(sc.observed?.meanSpecificityPct)}</strong>
                <span className="bm-control-note">
                  {activeAtlasMeta.code}: {sc.denominators?.evaluatedUnits ?? 0} units ({sc.evaluatedAssessmentCount}/{sc.curatedAssessmentCount} assess.)
                  {sc.hubnessNull?.meanShift != null ? ` · Δ Hub ${formatShift(sc.hubnessNull.meanShift, 1)}` : ''}
                </span>
              </div>
            ))}
          </div>
        )}

        {/* Searchable 86-Assessment Mechanism Table */}
        <div className="bm-subsection">
          <div className="bm-dim-tabs" role="group" aria-label="Filter assessments by mechanism class">
            <button
              type="button"
              className="bm-dim-btn"
              aria-pressed={p2Class === 'all'}
              onClick={() => setP2Class('all')}
            >
              All ({p2Data.totalAssessments})
            </button>
            {MECHANISM_CLASS_ORDER.map(clsId => (
              <button
                key={clsId}
                type="button"
                className="bm-dim-btn"
                aria-pressed={p2Class === clsId}
                onClick={() => setP2Class(clsId)}
              >
                {MECHANISM_CLASS_META[clsId].shortLabel} ({p2Data.partitionCounts[clsId] ?? 0})
              </button>
            ))}
          </div>

          <div className="bm-filter-bar">
            <input
              type="search"
              placeholder="Search 86 curated assessments by therapy, gene, disease, modality, or rationale…"
              value={p2Query}
              onChange={e => setP2Query(e.target.value)}
              aria-label="Search Pillar 2 mechanism assessments"
            />
            <span className="bm-control-note">
              Showing {p2Assessments.length} of {p2Data.totalAssessments} assessments
            </span>
          </div>

          <div className="bm-table-wrap bm-table-scroll-md">
            <table className="bm-table">
              <thead>
                <tr>
                  <th>Therapy &amp; Disease</th>
                  <th>Target(s)</th>
                  <th>Blind Class &amp; Sub-class</th>
                  <th>Biological Rationale (Blind to Scores)</th>
                  <th className="num">DH Spec.</th>
                  <th className="num">HCL Spec.</th>
                  <th className="num">CW Spec.</th>
                </tr>
              </thead>
              <tbody>
                {p2Assessments.map(item => {
                  const clsMeta = MECHANISM_CLASS_META[item.mechanismClass] || {};
                  return (
                    <tr key={item.assessmentId}>
                      <td>
                        <Link to={`/evidence?therapy=${encodeURIComponent(item.assessmentId)}`}>
                          <strong>{item.therapyName}</strong>
                        </Link>
                        <div className="bm-control-note">{item.disease}</div>
                      </td>
                      <td>
                        {item.therapeuticTargets?.length > 0 ? (
                          item.therapeuticTargets.map((g, i) => (
                            <span key={g}>
                              {i > 0 ? ', ' : ''}
                              <Link to={`/evidence?tab=variants&gene=${encodeURIComponent(g)}`}>{g}</Link>
                            </span>
                          ))
                        ) : (
                          <span className="bm-control-note">None / unknown</span>
                        )}
                      </td>
                      <td>
                        <span className={`bm-pill-tag ${clsMeta.badgeClass || ''}`}>{clsMeta.shortLabel || item.mechanismClass}</span>
                        <div className="bm-control-note" style={{ marginTop: 3 }}>
                          {String(item.subClass || '').replace(/_/g, ' ')}
                        </div>
                      </td>
                      <td>{item.rationale}</td>
                      {MECHANISTIC_ATLAS_ORDER.map(aid => {
                        const st = item.atlases?.[aid];
                        return (
                          <td key={aid} className="num">
                            {st?.meanSpecificityPct != null ? (
                              <>
                                <strong>{formatPct(st.meanSpecificityPct)}</strong>
                                <div className="bm-control-note">{st.evaluatedUnits}/{st.totalUnits}</div>
                              </>
                            ) : (
                              <span className="bm-control-note">— ({st?.evaluatedUnits ?? 0}/{st?.totalUnits ?? 0})</span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
                {!p2Assessments.length && (
                  <tr>
                    <td colSpan={7}>No curated assessments match the current filter.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* =====================================================================
       * PILLAR 3: 3x3 Cross-Atlas Transfer Heatmap
       * ===================================================================== */}
      <section id="mech-p3" className="bm-card" aria-label="Pillar 3 cross-atlas transfer heatmap">
        <div className="bm-card-head">
          <div>
            <h2>Pillar 3 · 3×3 Cross-Atlas Transfer Evaluation (25 Canonical Lineages)</h2>
            <p>
              Significant cell sets <em>C<sub>t</sub><sup>(A)</sup></em> from Source Atlas A are mapped independently into 25 canonical lineages, projected onto Target Atlas B, and scored strictly in Atlas B&apos;s specificity matrix <em>S<sup>(B)</sup></em> across {(mechData.pillar3CrossAtlasTransfer?.nonCircularInputUnits || 0).toLocaleString()} non-circular Tier B-Direct units.
            </p>
          </div>
          <div className="bm-segmented" role="group" aria-label="Select cross-atlas heatmap metric">
            {CROSS_ATLAS_METRICS.map(m => (
              <button
                key={m.id}
                type="button"
                className="bm-seg-btn"
                aria-pressed={crossAtlasMetric === m.id}
                onClick={() => onCrossAtlasMetricChange(m.id)}
              >
                {m.shortLabel}
              </button>
            ))}
          </div>
        </div>

        {/* Coverage Badges */}
        <div className="bm-mech-coverage-strip">
          {p3Coverage.map(cov => (
            <div key={cov.atlasId} className="bm-cov-badge">
              <strong style={{ color: cov.meta.color }}>{cov.meta.code}</strong>
              <span>
                <strong>{cov.cellCoveragePct.toFixed(1)}%</strong> cells ({cov.mappedCells}/{cov.totalCells})
              </span>
              <span className="bm-control-note">
                · {cov.significantCellCoveragePct.toFixed(1)}% sig rows · {cov.lineagesRepresented}/25 lineages
              </span>
            </div>
          ))}
        </div>

        {/* 3x3 Interactive Heatmap + Selected-Pair Detail Card */}
        <div className="bm-mech-heatmap-layout">
          <div className="bm-chart-frame" style={{ marginBottom: 0 }}>
            <Pillar3CrossAtlasHeatmap
              cells={p3Cells}
              metricKey={crossAtlasMetric}
              selectedPairKey={`${selectedPair.source}->${selectedPair.target}`}
              onSelectPair={(source, target) => setSelectedPair({ source, target })}
              nPerms={nPerms}
            />
          </div>

          {activePairObj && (
            <aside className="bm-pair-detail" aria-label="Selected cross-atlas pair details">
              <div className="bm-pair-detail-head">
                <div>
                  <span className="bm-kpi-label">Selected Transfer Pair</span>
                  <h3>
                    {MECHANISTIC_ATLAS_META[activePairObj.sourceAtlas]?.compactLabel} → {MECHANISTIC_ATLAS_META[activePairObj.targetAtlas]?.compactLabel}
                  </h3>
                </div>
                <span className={`bm-pill-tag ${activePairObj.isDiagonal ? 'is-purple' : 'is-blue'}`}>
                  {activePairObj.isDiagonal ? 'Diagonal (Self-Projected)' : 'Off-Diagonal Transfer'}
                </span>
              </div>

              <div className="bm-pair-kv-grid">
                <div>
                  <span>Observed Mean Spec.</span>
                  <strong>{formatPct(activePairObj.observed?.meanSpecificityPct)}</strong>
                  <small>CI {formatPct(activePairObj.observed?.meanSpecificityCi95?.[0])}–{formatPct(activePairObj.observed?.meanSpecificityCi95?.[1])}</small>
                </div>
                <div>
                  <span>Δ Hubness (95% CI)</span>
                  <strong className={(activePairObj.hubnessNull?.meanShift ?? 0) >= 0 ? 'bm-text-pos' : 'bm-text-neg'}>
                    {formatShift(activePairObj.hubnessNull?.meanShift)}
                  </strong>
                  <small>{formatPClause(activePairObj.hubnessNull?.pEnrich, nPerms)}</small>
                </div>
                <div>
                  <span>Δ HPO-Branch (95% CI)</span>
                  <strong className={(activePairObj.branchSwapNull?.meanShift ?? 0) >= 0 ? 'bm-text-pos' : 'bm-text-neg'}>
                    {formatShift(activePairObj.branchSwapNull?.meanShift)}
                  </strong>
                  <small>{formatPClause(activePairObj.branchSwapNull?.pEnrich, nPerms)}</small>
                </div>
                <div>
                  <span>Set Top-10% OR</span>
                  <strong>{formatOR(activePairObj.hubnessNull?.setTopDecileOR, activePairObj.hubnessNull?.setTopDecileORCi95)}</strong>
                  <small>{formatPClause(activePairObj.hubnessNull?.setTopDecileP, nPerms)}</small>
                </div>
                <div>
                  <span>Top-Lineage OR</span>
                  <strong>{formatOR(activePairObj.hubnessNull?.topLineageTopDecileOR, activePairObj.hubnessNull?.topLineageTopDecileORCi95)}</strong>
                  <small>{formatPClause(activePairObj.hubnessNull?.topLineageTopDecileP, nPerms)}</small>
                </div>
                <div>
                  <span>Lineage-Equal Δ Hub</span>
                  <strong>{formatShift(activePairObj.hubnessNull?.lineageEqualMeanShift)}</strong>
                  <small>{formatPClause(activePairObj.hubnessNull?.lineageEqualPEnrich, nPerms)}</small>
                </div>
              </div>

              <div className="bm-pair-footer">
                <span>
                  Evaluated: <strong>{(activePairObj.denominators?.evaluatedUnits || 0).toLocaleString()}</strong> / {(activePairObj.denominators?.totalInputUnits || 0).toLocaleString()} units
                </span>
                <span>
                  Median projected target set: <strong>{Math.round(activePairObj.observed?.medianProjectedTargetCells ?? 0).toLocaleString()}</strong> cells ({activePairObj.observed?.medianProjectedLineages ?? '—'} lineages)
                </span>
              </div>
            </aside>
          )}
        </div>

        {/* Amber Methodological Callout on CW Coarse-Lineage Dilution */}
        <div className="bm-inline-callout" role="note" style={{ marginTop: 14, marginBottom: 0 }}>
          <strong>Methodological Caveat — Why <code>CW → CW</code> Set Shift Dilutes Under 25-Lineage Projection:</strong>{' '}
          Collapsing <code>CellWeaver_scBaseCount</code>&apos;s 1,226 fine <code>organ × cell</code> populations into 25 coarse tissue-agnostic canonical lineages inflates median projected target sets to{' '}
          <strong>816 / 1,226 populations (66.6% of the entire atlas)</strong>, washing out the set-averaged mean shift (<code>CW → CW Δ Hub = -0.43 pp</code>, <code>Set OR = 0.97</code>). In contrast, restricting to the single highest-significance projected lineage preserves positive enrichment (<code>Top-Lineage OR = 1.35, p ≤ 0.0010</code>), and fine-population native scoring in Tab 1 avoids this coarse-projection artifact.
        </div>
      </section>

      {/* =====================================================================
       * PILLAR 4: Modality- & Decade-Matched Approved vs Efficacy_Futility
       * ===================================================================== */}
      <section id="mech-p4" className="bm-card" aria-label="Pillar 4 modality and decade matched outcomes">
        <div className="bm-card-head">
          <div>
            <h2>Pillar 4 · Modality-, Decade-, and Branch-Matched <code>Approved</code> vs <code>Efficacy_Futility</code></h2>
            <p>
              Tests whether higher cell-type specificity separates FDA/EMA-approved drugs from efficacy/futility terminations after exact stratification on <code>drugType × decade × top-level HPO branch</code> (inverse-variance weighted Δ and Mantel–Haenszel top-10% OR).
            </p>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
            {p4CommonMeta && (
              <div className="bm-segmented" role="group" aria-label="Select Pillar 4 sample support">
                <button
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={p4Scope === 'full'}
                  onClick={() => setP4Scope('full')}
                >
                  Full Atlas
                </button>
                <button
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={p4Scope === 'common'}
                  onClick={() => setP4Scope('common')}
                >
                  3-Atlas Common Support ({p4CommonMeta.commonUnitCount.toLocaleString()})
                </button>
              </div>
            )}
            <span className="bm-pill-tag is-warn">Honest Result: No Consistent Global Lift</span>
          </div>
        </div>

        {/* Exact 3-Atlas Common Support vs Full Atlas Comparison Panel */}
        {p4CommonMeta && p4Comparison.length > 0 && (
          <div className="bm-inline-callout bm-callout-slate" role="note" style={{ marginBottom: 14 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <strong>
                Exact 3-Atlas Common Support ({p4CommonMeta.commonUnitCount.toLocaleString()} Identical Units:{' '}
                {(p4CommonMeta.commonArmCounts.Approved ?? 0).toLocaleString()} Approved vs{' '}
                {(p4CommonMeta.commonArmCounts.Efficacy_Futility ?? 0).toLocaleString()} Efficacy_Futility)
              </strong>
              <span className="bm-pill-tag is-blue">
                3-Way Sign Check: {p4CommonMeta.signAgreement?.matchedModalityDecadeBranch?.summary || 'Mixed signs'}
              </span>
            </div>
            <p style={{ margin: '0 0 8px', fontSize: 12.5 }}>
              Restricting all three atlases to the exact intersection of <strong>{p4CommonMeta.commonUnitCount.toLocaleString()}</strong> evaluable <code>(molecule, target, HPO)</code> units eliminates sample-coverage differences (DH {p4CommonMeta.perAtlasEvaluableUnitCounts?.DescartesHuman?.toLocaleString()} · HCL {p4CommonMeta.perAtlasEvaluableUnitCounts?.HumanCellLandscape?.toLocaleString()} · CW {p4CommonMeta.perAtlasEvaluableUnitCounts?.CellWeaver_scBaseCount?.toLocaleString()}). Under identical units, <strong>HCL attenuates from +5.46 pp → +2.90 pp</strong> while <strong>CellWeaver remains −2.32 pp</strong>, confirming cross-atlas divergence is biological/structural rather than sample-selection drift.
            </p>
            <div className="bm-table-wrap" style={{ marginBottom: 0 }}>
              <table className="bm-table">
                <thead>
                  <tr>
                    <th>Atlas (3-Way Matched)</th>
                    <th className="num">Full Atlas Δ (p)</th>
                    <th className="num">Common Support Δ (p)</th>
                    <th className="num">Shift (Common − Full)</th>
                    <th className="num">MH OR (Full → Common)</th>
                  </tr>
                </thead>
                <tbody>
                  {p4Comparison.map(row => (
                    <tr key={row.atlasId}>
                      <td><strong style={{ color: row.meta.color }}>{row.meta.shortLabel}</strong></td>
                      <td className="num">
                        <strong>{formatShift(row.fullDiff)}</strong>{' '}
                        <span className="bm-control-note">({formatPClause(row.fullP, nPerms)})</span>
                      </td>
                      <td className="num">
                        <strong>{formatShift(row.commonDiff)}</strong>{' '}
                        <span className="bm-control-note">({formatPClause(row.commonP, nPerms)})</span>
                      </td>
                      <td className="num">{formatShift(row.attenuation)}</td>
                      <td className="num">{formatOR(row.fullOr)} → <strong>{formatOR(row.commonOr)}</strong></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Pre-Match vs Post-Match SMD Balance Strip */}
        <div className="bm-mech-3col" style={{ marginBottom: 14 }}>
          {p4Balance.map(b => (
            <div key={b.atlasId} className={`bm-balance-card ${b.atlasId === atlas ? 'is-active' : ''}`}>
              <div className="bm-balance-top">
                <strong style={{ color: b.meta.color }}>{b.meta.shortLabel}</strong>
                <span className="bm-pill-tag is-green">Exact Balance ✓</span>
              </div>
              <div className="bm-balance-smd">
                <div>
                  <span>Pre-Match Max |SMD|</span>
                  <strong className="bm-text-neg">{formatSmd(b.smdBefore3Way)}</strong>
                </div>
                <span className="bm-smd-arrow">→</span>
                <div>
                  <span>Post-Match Max |SMD|</span>
                  <strong className="bm-text-pos">{formatSmd(b.smdAfter3Way)}</strong>
                </div>
              </div>
              <div className="bm-control-note">
                3-way strata: <strong>{b.overlap3Way?.matchedStrataCount}</strong>/{b.overlap3Way?.totalStrataObserved} matched · Retained: {b.overlap3Way?.retainedArm1Pct?.toFixed(1)}% Arm 1, {b.overlap3Way?.retainedArm0Pct?.toFixed(1)}% Arm 0 · Excluded dual-label: {b.excludedBothApprovedAndFutility}
              </div>
            </div>
          ))}
        </div>

        {/* Publication-Grade SVG Forest Plot (Raw vs 2-Way vs 3-Way across 3 Atlases) */}
        <MatchedOutcomesForestPlot
          rows={p4ForestRows}
          ariaLabel={`Pillar 4 forest plot (${p4Scope === 'common' ? '3-atlas common support' : 'full atlas'}) comparing raw, 2-way matched, and 3-way matched Approved versus Efficacy Futility differences across three atlases`}
          axisTitle={`${p4Scope === 'common' ? `Common Support (${p4CommonMeta?.commonUnitCount?.toLocaleString() ?? 4143} units) · ` : ''}Approved (Arm 1) − Efficacy_Futility (Arm 0) Specificity Difference (pp, 95% CI; filled dot 2-sided p < 0.05)`}
          nPerms={nPerms}
        />

        {/* Retained Counts & Strata Summary Table */}
        <div className="bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th>Atlas &amp; Matching Tier</th>
                <th className="num">Arm 1 (Approved)</th>
                <th className="num">Arm 0 (Futility)</th>
                <th className="num">Matched Strata</th>
                <th className="num">Max |SMD|</th>
                <th className="num">Diff Δ (95% CI)</th>
                <th className="num">2-Sided p</th>
                <th className="num">OR / MH OR (95% CI)</th>
              </tr>
            </thead>
            <tbody>
              {p4ForestRows.map(r => (
                <tr key={r.id} className={r.tier === 'matched3' ? 'bm-row-highlight' : ''}>
                  <td>
                    <strong style={{ color: MECHANISTIC_ATLAS_META[r.atlasId].color }}>{r.atlasCode}</strong> · {r.tierLabel}
                  </td>
                  <td className="num">
                    {r.nArm1?.toLocaleString() ?? '—'}
                    {r.retainedArm1Pct != null && r.tier !== 'raw' && (
                      <span className="bm-control-note"> ({r.retainedArm1Pct.toFixed(1)}%)</span>
                    )}
                  </td>
                  <td className="num">
                    {r.nArm0?.toLocaleString() ?? '—'}
                    {r.retainedArm0Pct != null && r.tier !== 'raw' && (
                      <span className="bm-control-note"> ({r.retainedArm0Pct.toFixed(1)}%)</span>
                    )}
                  </td>
                  <td className="num">
                    {r.matchedStrataCount != null ? `${r.matchedStrataCount} / ${r.totalStrataObserved}` : 'Unstratified'}
                  </td>
                  <td className="num">
                    {r.tier === 'raw' ? formatSmd(r.smdBefore) : `${formatSmd(r.smdBefore)} → ${formatSmd(r.smdAfter)}`}
                  </td>
                  <td className="num">
                    <strong>{formatShift(r.estimate)}</strong>{' '}
                    <span className="bm-control-note">
                      ({formatShift(r.ci95?.[0], 1)}..{formatShift(r.ci95?.[1], 1)})
                    </span>
                  </td>
                  <td className="num">{formatPValue(r.pTwoSided, nPerms)}</td>
                  <td className="num">{formatOR(r.orVal, r.orCi95)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Expandable Active-Atlas Top Matched Strata */}
        {p4ActiveBalance?.topMatchedStrata3Way?.length > 0 && (
          <details className="bm-vus-provenance-details">
            <summary>
              Inspect top {p4ActiveBalance.topMatchedStrata3Way.length} matched 3-way strata for {activeAtlasMeta.shortLabel} (ordered by harmonic weight)
            </summary>
            <div className="bm-table-wrap" style={{ marginTop: 10 }}>
              <table className="bm-table">
                <thead>
                  <tr>
                    <th>Modality (drugType)</th>
                    <th>Decade</th>
                    <th>Top-Level HPO Branch</th>
                    <th className="num">Arm 1 / Arm 0</th>
                    <th className="num">Harmonic Wt</th>
                    <th className="num">Mean Arm 1 vs Arm 0</th>
                    <th className="num">Stratum Δ</th>
                  </tr>
                </thead>
                <tbody>
                  {p4ActiveBalance.topMatchedStrata3Way.map((st, idx) => (
                    <tr key={idx}>
                      <td><strong>{st.stratum?.drugType}</strong></td>
                      <td>{st.stratum?.decade}</td>
                      <td>{st.stratum?.hpoBranch}</td>
                      <td className="num">{st.nArm1} / {st.nArm0}</td>
                      <td className="num">{Number(st.harmonicWeight).toFixed(2)}</td>
                      <td className="num">{formatPct(st.meanArm1)} vs {formatPct(st.meanArm0)}</td>
                      <td className="num">{formatShift(st.diff)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
      </section>

      {/* =====================================================================
       * PILLAR 5: CT.gov Posted Primary Endpoints (5b) & Multi-Endpoint (5a)
       * ===================================================================== */}
      <section id="mech-p5" className="bm-card" aria-label="Pillar 5 ClinicalTrials.gov primary endpoints and curated multi-endpoint contrasts">
        <div className="bm-card-head">
          <div>
            <h2>Pillar 5 · Posted ClinicalTrials.gov Primary Endpoints (5b) &amp; Curated Multi-Endpoint Contrasts (5a)</h2>
            <p>
              Replaces indication-level approval status with actual endpoint-level clinical results: (5b) automated strict single-HPO mapping &amp; p-value adjudication across all posted CT.gov primary outcomes, and (5a) within-disease multi-endpoint contrasts preserving all 7 outcome states and mapping provenance.
            </p>
          </div>
          <span className="bm-pill-tag is-warn">Honest Null / Underpowered Disclosure</span>
        </div>

        {/* PART 5b: CT.gov Funnel & Stacked Rejection Ledger */}
        <CtgovFunnelAndLedgerSvg ledger={ctgovLedger} />

        {/* CT.gov v2 Directionality Audit Panel */}
        {p5bAudit && (
          <div className="bm-inline-callout bm-callout-slate" role="note">
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <strong>CT.gov v2 Directionality Audit (v1 → v2 Re-Adjudication of Primary Endpoints)</strong>
              <span className="bm-pill-tag is-purple">
                Strict Superiority Direction Required · Zero Ambiguous Arm-Role Promotion
              </span>
            </div>
            <div className="bm-mech-p1-metrics" style={{ marginBottom: 10 }}>
              <div>
                <span>v1 Primary_Positive</span>
                <strong>{p5bAudit.allPrimary.v1PrimaryPositiveTotal.toLocaleString()}</strong>
                <small>All PRIMARY outcomes</small>
              </div>
              <div>
                <span>v2 Verified Positive</span>
                <strong className="is-pos">{p5bAudit.allPrimary.v2PrimaryPositive.toLocaleString()}</strong>
                <small>Favors experimental arm (mapped: {p5bAudit.mappedSingleHpo.v2PrimaryPositive})</small>
              </div>
              <div>
                <span>v2 Comparator Favored</span>
                <strong className="bm-text-neg">{p5bAudit.allPrimary.v2PrimaryComparatorFavoredFromV1Pos.toLocaleString()}</strong>
                <small>{p5bAudit.allPrimary.v2PrimaryComparatorFavoredTotal} total incl. {p5bAudit.allPrimary.v2ComparatorFavoredWithNullArm} w/ null arm</small>
              </div>
              <div>
                <span>v2 Direction Unclear</span>
                <strong>{p5bAudit.allPrimary.v2UnadjudicatedDirectionUnclearFromV1Pos.toLocaleString()}</strong>
                <small>Unadjudicated (mapped: {p5bAudit.mappedSingleHpo.v2UnadjudicatedDirectionUnclearFromV1Pos})</small>
              </div>
            </div>
            <p style={{ margin: '0 0 6px', fontSize: 12.5 }}>
              <strong>Pillar 5b Adjudication Accounting ({ctgovLedger.deduplicatedAdjudicatedUnits.toLocaleString()} Units):</strong>{' '}
              Of {ctgovLedger.mappedSingleHpo.toLocaleString()} single-HPO primary outcomes ({ctgovLedger.trialsWithMappedSingleHpoAndAdjudicatedPValue.toLocaleString()} trials with direction-verified p-values), deduplicating to <code>(molecule, target, HPO)</code> yields{' '}
              <strong>{ctgovLedger.deduplicatedAdjudicatedUnits.toLocaleString()}</strong> adjudicated units (Arm 0 includes{' '}
              <strong>{p5bAudit.arm0SubtypeCounts.Primary_Null ?? 0}</strong> <code>Primary_Null</code> +{' '}
              <strong>{p5bAudit.comparatorFavoredUnits}</strong> comparator-favored units; explicitly excluding{' '}
              <code>{ctgovLedger.excludedConflictingPosNullUnits.toLocaleString()}</code> conflicting pos/null,{' '}
              <code>{ctgovLedger.excludedDirectionUnclearOnlyUnits.toLocaleString()}</code> direction-unclear-only, and{' '}
              <code>{ctgovLedger.excludedUnadjudicatedOnlyUnits.toLocaleString()}</code> unadjudicated-only units).
            </p>
            {p5bAudit.topUnclearReasons.length > 0 && (
              <div className="bm-control-note">
                Top direction-unclear causes:{' '}
                {p5bAudit.topUnclearReasons.slice(0, 4).map((r, idx) => (
                  <span key={r.key}>
                    {idx > 0 ? ' · ' : ''}
                    <code>{r.label}</code> ({r.count.toLocaleString()})
                  </span>
                ))}.
              </div>
            )}
          </div>
        )}

        {/* Pillar 5b Full Atlas vs Exact 3-Atlas Common Support Toggle + Strip */}
        {p5bCommonMeta && (
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 10 }}>
            <div className="bm-segmented" role="group" aria-label="Select Pillar 5b sample support">
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={p5bScope === 'full'}
                onClick={() => setP5bScope('full')}
              >
                Full Atlas ({ctgovLedger.deduplicatedAdjudicatedUnits} Units)
              </button>
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={p5bScope === 'common'}
                onClick={() => setP5bScope('common')}
              >
                3-Atlas Common Support ({p5bCommonMeta.commonUnitCount} Units: {p5bCommonMeta.commonArmCounts.Primary_Positive} Pos / {p5bCommonMeta.commonArmCounts.Primary_Null} Non-Pos)
              </button>
            </div>
            <span className="bm-pill-tag is-blue">
              Common Support 3-Way: {p5bCommonMeta.signAgreement?.matchedModalityDecadeBranch?.summary || 'Mixed signs'} · 2-Way: {p5bCommonMeta.signAgreement?.matchedModalityDecade?.summary || '—'}
            </span>
          </div>
        )}

        <MatchedOutcomesForestPlot
          rows={p5bForestRows}
          ariaLabel={`Pillar 5b ClinicalTrials.gov (${p5bScope === 'common' ? '327-unit 3-atlas common support' : 'full atlas'}) Primary Positive versus Non-Positive raw and matched forest plot across three atlases`}
          axisTitle={`${p5bScope === 'common' ? `Common Support (${p5bCommonMeta?.commonUnitCount ?? 327} units: ${p5bCommonMeta?.commonArmCounts?.Primary_Positive ?? 152} Pos vs ${p5bCommonMeta?.commonArmCounts?.Primary_Null ?? 175} Non-Pos) · ` : ''}CT.gov v2 Primary_Positive (Arm 1) − Non-Positive (Arm 0) Specificity Difference (pp, 95% CI)`}
          nPerms={nPerms}
        />

        {/* PART 5a: Curated Within-Disease Multi-Endpoint Contrasts */}
        <div className="bm-subsection">
          <div className="bm-card-head" style={{ marginBottom: 10 }}>
            <div>
              <h3>Pillar 5a · Curated Within-Disease Multi-Endpoint Contrasts ({p5aData.multiOutcomeAssessmentCount} Multi-Outcome Assessments)</h3>
              <p>
                Within-drug comparisons across {p5aData.totalEndpointResults} curated endpoint results ({p5aData.totalAssessments} assessments). Outcomes (<code>benefit</code>, <code>surrogate</code>, <code>mixed</code>, <code>null</code>, <code>harm</code>, <code>not_measured</code>, <code>unknown</code>) and mapping levels (<code>direct</code>, <code>proxy</code>, <code>unmapped</code>) are never collapsed.
              </p>
            </div>
            <span className="bm-pill-tag is-warn">
              Underpowered: n={p5aData.atlasSummary?.benefitVsNullHarmDistinctHpo?.nPairedAssessments ?? 0} Benefit vs Null/Harm Pairs
            </span>
          </div>

          {/* Paired Contrast Summary Strip */}
          {p5aData.atlasSummary && (
            <div className="bm-vus-trend-bar">
              <div>
                <span>Benefit vs Null/Harm ({activeAtlasMeta.code})</span>
                <strong>
                  n={p5aData.atlasSummary.benefitVsNullHarmDistinctHpo?.nPairedAssessments ?? 0} · Δ {formatShift(p5aData.atlasSummary.benefitVsNullHarmDistinctHpo?.meanDelta)} ({formatPClause(p5aData.atlasSummary.benefitVsNullHarmDistinctHpo?.signFlipPTwoSided, nPerms)})
                </strong>
              </div>
              <div>
                <span>Benefit vs Any Non-Benefit ({activeAtlasMeta.code})</span>
                <strong>
                  n={p5aData.atlasSummary.benefitVsAnyNonBenefitDistinctHpo?.nPairedAssessments ?? 0} · Δ {formatShift(p5aData.atlasSummary.benefitVsAnyNonBenefitDistinctHpo?.meanDelta)} ({formatPClause(p5aData.atlasSummary.benefitVsAnyNonBenefitDistinctHpo?.signFlipPTwoSided, nPerms)})
                </strong>
              </div>
              <div>
                <span>Direct-Mapping Only ({activeAtlasMeta.code})</span>
                <strong>
                  n={p5aData.atlasSummary.directMappingOnlyBenefitVsNonBenefit?.nPairedAssessments ?? 0} · Δ {formatShift(p5aData.atlasSummary.directMappingOnlyBenefitVsNonBenefit?.meanDelta)}
                </strong>
              </div>
            </div>
          )}

          {/* Non-Collapsed 7 Outcomes x 3 Mappings Table */}
          <div className="bm-table-wrap" style={{ marginBottom: 14 }}>
            <table className="bm-table">
              <thead>
                <tr>
                  <th>Endpoint Outcome (Uncollapsed)</th>
                  <th className="num">Direct</th>
                  <th className="num">Proxy</th>
                  <th className="num">Unmapped</th>
                  <th className="num">Total</th>
                  <th className="num">{activeAtlasMeta.code} Mean (All Eval)</th>
                  <th className="num">{activeAtlasMeta.code} Mean (Direct)</th>
                  <th className="num">{activeAtlasMeta.code} Mean (Proxy)</th>
                </tr>
              </thead>
              <tbody>
                {p5aData.outcomeMatrix.map(row => (
                  <tr key={row.outcome}>
                    <td>
                      <span className={outcomeBadgeClass(row.outcome)}>{row.label}</span>
                    </td>
                    <td className="num">{row.direct}</td>
                    <td className="num">{row.proxy}</td>
                    <td className="num">{row.unmapped}</td>
                    <td className="num"><strong>{row.total}</strong></td>
                    <td className="num">
                      {formatPct(row.meanAll)} <span className="bm-control-note">(n={row.evaluatedAll})</span>
                    </td>
                    <td className="num">
                      {formatPct(row.meanDirect)} <span className="bm-control-note">(n={row.evaluatedDirect})</span>
                    </td>
                    <td className="num">
                      {formatPct(row.meanProxy)} <span className="bm-control-note">(n={row.evaluatedProxy})</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* 25 Multi-Outcome Assessments Breakdown Table */}
          <div className="bm-filter-bar">
            <input
              type="search"
              placeholder="Search 25 multi-outcome assessments by therapy, target, HPO, or endpoint…"
              value={p5aQuery}
              onChange={e => setP5aQuery(e.target.value)}
              aria-label="Search curated multi-outcome assessments"
            />
            <select
              value={p5aOutcomeFilter}
              onChange={e => setP5aOutcomeFilter(e.target.value)}
              aria-label="Filter multi-outcome assessments by outcome state"
            >
              <option value="all">Contains Outcome: All ({p5aData.multiOutcomeAssessmentCount})</option>
              <option value="benefit">Benefit</option>
              <option value="null">Null</option>
              <option value="harm">Harm</option>
              <option value="mixed">Mixed</option>
              <option value="surrogate">Surrogate</option>
              <option value="not_measured">Not measured</option>
              <option value="unknown">Unknown</option>
            </select>
            <span className="bm-control-note">
              Showing {p5aFilteredAssessments.length} of {p5aData.multiOutcomeAssessmentCount} multi-outcome assessments
            </span>
          </div>

          <div className="bm-table-wrap bm-table-scroll-md">
            <table className="bm-table">
              <thead>
                <tr>
                  <th>Assessment &amp; Target</th>
                  <th>Endpoints (Outcome × Mapping × {activeAtlasMeta.code} Spec.)</th>
                  <th className="num">Δ Benefit − Non-Benefit</th>
                  <th className="num">Δ Benefit − Null/Harm</th>
                  <th className="num">Δ Direct Only</th>
                </tr>
              </thead>
              <tbody>
                {p5aFilteredAssessments.map(item => {
                  const contrast = item.withinAssessmentContrast?.[atlas] || {};
                  return (
                    <tr key={item.assessmentId}>
                      <td>
                        <Link to={`/evidence?therapy=${encodeURIComponent(item.assessmentId)}`}>
                          <strong>{item.therapyName}</strong>
                        </Link>
                        <div className="bm-control-note">
                          {item.therapeuticTargets?.length > 0 ? item.therapeuticTargets.join(', ') : 'No gene target'} · {item.disease}
                        </div>
                      </td>
                      <td>
                        <ul className="bm-ep-mini-list">
                          {(item.endpoints || []).map(ep => {
                            const st = ep.atlases?.[atlas];
                            return (
                              <li key={ep.resultId}>
                                <span className={outcomeBadgeClass(ep.outcome)}>{formatOutcomeLabel(ep.outcome)}</span>{' '}
                                <span className={mappingBadgeClass(ep.mapping)}>{formatMappingLabel(ep.mapping)}</span>{' '}
                                <span>{ep.endpoint}</span>
                                {ep.hpoId && (
                                  <>
                                    {' '}
                                    (<code>{ep.hpoId}</code>)
                                  </>
                                )}
                                {' — '}
                                <strong>{st?.evaluated ? formatPct(st.meanSpecificityPct) : '—'}</strong>
                              </li>
                            );
                          })}
                        </ul>
                      </td>
                      <td className="num">{formatShift(contrast.deltaBenefitMinusNonBenefit)}</td>
                      <td className="num">{formatShift(contrast.deltaBenefitMinusNullHarm)}</td>
                      <td className="num">{formatShift(contrast.deltaDirectOnly)}</td>
                    </tr>
                  );
                })}
                {!p5aFilteredAssessments.length && (
                  <tr>
                    <td colSpan={5}>No multi-outcome assessments match the current filter.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Provenance & Determinism Footer Card */}
      <section className="bm-card" aria-label="Mechanistic benchmark provenance">
        <div className="bm-card-head">
          <div>
            <h2>Provenance, Determinism &amp; Epistemic Scope</h2>
            <p>
              All 5 pillars were executed deterministically under preregistered specifications without post-hoc reclassification. Strong LOGO rescue and Class I ≫ Class II separation validate biological target-lineage coherence for cell-autonomous rare diseases, while Pillar 4 and Pillar 5b honestly report null/mixed global clinical trial outcome separation.
            </p>
          </div>
        </div>
        <div className="bm-provenance">
          <span>Schema: <code>{mechData.schemaVersion}</code></span>
          <span>Protocol: <code>{mechData.methodsDocPath}@{String(mechData.methodsCommitSha || '').slice(0, 8)}</code></span>
          <span>Artifact SHA-256: <code>{String(mechData.contentSha256 || '').slice(0, 16)}…</code></span>
          <span>HPO Release: <code>{mechData.provenance?.hpoVersion}</code></span>
          <span>CT.gov Snapshot SHA-256: <code>{String(mechData.provenance?.ctgovSource?.sha256 || '').slice(0, 16)}…</code></span>
          <span>Master Seed: <code>{mechData.seed}</code></span>
        </div>
      </section>
    </>
  );
}
