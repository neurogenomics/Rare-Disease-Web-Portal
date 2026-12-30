/* eslint-disable react/prop-types */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Drawer } from 'antd';
import CustomHeader from '../components/utilities/Header.jsx';
import CustomFooter from '../components/utilities/Footer.jsx';
import {
  BENCHMARK_TRAP_GENES,
  CLAIM_META,
  CLAIM_ORDER,
  SEVERITY_META,
  buildComparativeDossierMarkdown,
  buildPrioritisationAssetUrl,
  buildPrioritisationExportJson,
  buildPrioritisationShardUrl,
  conceptsToCsv,
  filterUnmetNeedRows,
  findControlStratumId,
  findShowcaseEntryByStratumId,
  formatClaimStatus,
  formatClinvarSummary,
  formatEndogenousRnaSummary,
  formatMechanismLabel,
  formatModalityLabel,
  formatOnsetWindow,
  formatOrphanetEpidemiology,
  formatSeverityLabel,
  formatTissueLabel,
  formatUpperTailStatus,
  getActionPeriodicTable,
  getCompetingConceptRows,
  getResearchPriorityData,
  getSeverityDistribution,
  getUnmetNeedKpis,
  inferShardKeyFromStratumId,
  normalizeUnmetNeedRow,
  parsePrioritiseParams,
  researchToCsv,
  serializePrioritiseParams,
  unmetNeedToCsv,
} from '../lib/prioritisationModel.js';
import '../styles/prioritisation.css';

const PAGE_SIZE = 30;
const jsonCache = new Map();

function fetchCachedJson(url) {
  if (!url) return Promise.reject(new Error('Invalid data URL'));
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

function triggerDownload(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/* =========================================================================
 * SVG Chart 1 (Tab 1): Severity x Actionability Distribution
 * ========================================================================= */
function SeverityDistributionChart({ rows, activeSeverity, onSelectSeverity }) {
  if (!rows?.length) return null;
  const maxCount = Math.max(...rows.map(r => r.count), 1);
  const rowH = 38;
  const padL = 112;
  const padR = 138;
  const padT = 22;
  const padB = 22;
  const W = 720;
  const H = padT + rows.length * rowH + padB;
  const plotW = W - padL - padR;

  return (
    <div className="pr-svg-wrap">
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <strong style={{ fontSize: 13 }}>Severity Tier Distribution (Click Bar to Filter · Never an Entry Gate)</strong>
        {activeSeverity !== 'all' && (
          <button type="button" className="pr-btn is-sm" onClick={() => onSelectSeverity('all')}>
            Reset Severity Filter
          </button>
        )}
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="pr-svg-chart"
        role="img"
        aria-label="Severity distribution across 16,583 rare disease strata showing moderate, mild, and unassessed strata preserved"
      >
        {rows.map((row, idx) => {
          const y = padT + idx * rowH;
          const barW = Math.max(4, (row.count / maxCount) * plotW);
          const isSelected = activeSeverity === row.key;
          return (
            <g
              key={row.key}
              className="pr-svg-bar-row"
              role="button"
              tabIndex={0}
              onClick={() => onSelectSeverity(isSelected ? 'all' : row.key)}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectSeverity(isSelected ? 'all' : row.key);
                }
              }}
              aria-label={`Filter by ${row.label} severity (${row.count.toLocaleString()} strata, ${row.pct.toFixed(1)}%)`}
            >
              <title>
                {row.label}: {row.count.toLocaleString()} strata ({row.pct.toFixed(1)}%){row.annotation ? ` — ${row.annotation}` : ''}
              </title>
              <rect
                x={0}
                y={y - 4}
                width={W}
                height={rowH - 4}
                rx="6"
                fill={isSelected ? '#f3efff' : idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
              />
              <text x={padL - 12} y={y + 16} textAnchor="end" fontSize="12" fontWeight={isSelected ? '700' : '600'} fill="#0f172a">
                {row.label}
              </text>
              <rect
                x={padL}
                y={y + 4}
                width={barW}
                height={18}
                rx="5"
                fill={row.color}
                opacity={activeSeverity === 'all' || isSelected ? '0.88' : '0.36'}
              />
              <text x={padL + barW + 8} y={y + 17} fontSize="11.5" fontWeight="700" fill="#0f172a">
                {row.count.toLocaleString()} ({row.pct.toFixed(1)}%)
              </text>
            </g>
          );
        })}
      </svg>
      <div className="pr-callout is-violet" style={{ marginTop: 10 }}>
        <strong>Why Severity Is an Outcome-Burden Attribute, Never an Entry Gate:</strong>{' '}
        Filtering on legacy HPO severity ≥ 2 drops proven gene therapies including <code>RPE65</code> (OMIM:613794 moderate retinal dystrophy) and <code>SERPING1</code>/<code>KLKB1</code> hereditary angioedema (HAE). All 5 tiers — including <strong>2,610 unassessed</strong> strata — remain fully preserved.
      </div>
    </div>
  );
}

/* =========================================================================
 * SVG Chart 2 (Tab 3): Technology-Unlock Aggregator Bar Chart
 * ========================================================================= */
function TechUnlockChart({ techUnlocks }) {
  if (!techUnlocks?.length) return null;
  const maxVal = Math.max(...techUnlocks.map(t => t.unlockedSevereNoApprovedCareStrataCount || 0), 1);
  const rowH = 48;
  const padL = 290;
  const padR = 148;
  const padT = 18;
  const padB = 22;
  const W = 820;
  const H = padT + techUnlocks.length * rowH + padB;
  const plotW = W - padL - padR;
  const colors = ['#7c3aed', '#4f46e5', '#0284c7', '#d97706', '#059669', '#be185d'];

  return (
    <div className="pr-svg-wrap">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="pr-svg-chart"
        role="img"
        aria-label="Technology-unlock aggregator showing exact severe strata with no approved care unlocked by six platform capabilities"
      >
        {techUnlocks.map((item, idx) => {
          const y = padT + idx * rowH;
          const count = item.unlockedSevereNoApprovedCareStrataCount || 0;
          const barW = Math.max(6, (count / maxVal) * plotW);
          const shortTitle = item.title.length > 42 ? `${item.title.slice(0, 41)}…` : item.title;
          return (
            <g key={item.unlockId}>
              <title>
                {item.title}: {count.toLocaleString()} severe strata w/o approved care across {item.unlockedUniqueGenesCount?.toLocaleString()} genes. Rule: {item.qualifyingRule}
              </title>
              <rect x={0} y={y - 2} width={W} height={rowH - 4} rx="6" fill={idx % 2 === 0 ? '#faf9ff' : '#ffffff'} />
              <text x={padL - 12} y={y + 18} textAnchor="end" fontSize="11.5" fontWeight="700" fill="#0f172a">
                {shortTitle}
              </text>
              <text x={padL - 12} y={y + 32} textAnchor="end" fontSize="10" fill="#64748b">
                e.g. {(item.exampleGenes || []).slice(0, 4).join(', ')}
              </text>
              <rect x={padL} y={y + 9} width={barW} height={20} rx="5" fill={colors[idx % colors.length]} opacity="0.88" />
              <text x={padL + barW + 8} y={y + 23} fontSize="11.5" fontWeight="700" fill="#0f172a">
                {count.toLocaleString()} strata · {item.unlockedUniqueGenesCount?.toLocaleString()} genes
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * SVG Chart 3 (Tab 3): Stage 4 Honest Retrospective Endpoint Audit
 * ========================================================================= */
function AblationBenchmarkChart({ ablation }) {
  const arms = ablation?.arms || [];
  if (!arms.length) return null;
  const totalObs = ablation?.evaluationPanels?.totalDirectObservations ?? 85;
  const missingDid = ablation?.evaluationPanels?.missingDiseaseIdCount ?? 0;
  const missingBenDid = ablation?.evaluationPanels?.missingDiseaseIdBenefitCount ?? 0;
  const rowH = 58;
  const padL = 264;
  const padR = 190;
  const padT = 30;
  const padB = 26;
  const W = 860;
  const H = padT + arms.length * rowH + padB;
  const plotW = W - padL - padR;

  const shortArmName = arm => {
    const map = {
      severity_only_screen: '(a) Legacy Severity >= 2 Gate',
      gene_level_pooled_screen: '(b) Gene-Level Pooled Screen',
      orthogonal_no_atlas: '(c) Orthogonal (No Atlas, OOS)',
      orthogonal_bulk_organ_proxy: '(d) Orthogonal + Bulk Organ (OOS)',
      orthogonal_three_atlas: '(e) Full Orthogonal + 3-Atlas (OOS)',
    };
    return map[arm.armId] || arm.label;
  };

  const fullArm = arms.find(a => a.armId === 'orthogonal_three_atlas') || arms[arms.length - 1];
  const adverseMatches = fullArm?.adverseOrNullDirectionMatches || [];

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="pr-svg-wrap">
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8, marginBottom: 8, fontSize: 11.5 }}>
          <strong>
            Computed Out-of-Sample Retrospective Audit Across All {totalObs} Direct Endpoint Observations (No Curated-Note Injection)
          </strong>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, color: '#475569' }}>
            <span><strong style={{ color: '#8b5cf6' }}>■</strong> Target + Platform Matched</span>
            <span><strong style={{ color: '#059669' }}>■</strong> Direction Supported (Benefit)</span>
            <span><strong style={{ color: '#b91c1c' }}>■</strong> Direction Supported (Non-Benefit / Harm)</span>
          </div>
        </div>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="pr-svg-chart"
          role="img"
          aria-label="Honest retrospective endpoint audit comparing target and platform matches, direction-supported benefit and non-benefit matches, and abstention across five arms"
        >
          {[0, 20, 40, 60, 85].map(tick => {
            const x = padL + (tick / Math.max(1, totalObs)) * plotW;
            return (
              <g key={tick}>
                <line
                  x1={x}
                  y1={padT}
                  x2={x}
                  y2={H - padB}
                  stroke={tick === 0 ? '#64748b' : '#e2e8f0'}
                  strokeDasharray={tick === 0 ? undefined : '2 3'}
                />
                <text x={x} y={H - 8} textAnchor="middle" fontSize="10.5" fill="#64748b">
                  {tick}/{totalObs}
                </text>
              </g>
            );
          })}

          {arms.map((arm, idx) => {
            const y = padT + idx * rowH;
            const tp = Number(arm.targetAndPlatformMatched ?? 0);
            const dirBen = Number(arm.directionSupportedBenefit ?? 0);
            const dirNonBen = Number(arm.directionSupportedNonBenefit ?? 0);
            const tpW = Math.max(2, (tp / Math.max(1, totalObs)) * plotW);
            const benW = dirBen > 0 ? Math.max(4, (dirBen / Math.max(1, totalObs)) * plotW) : 0;
            const nonBenW = dirNonBen > 0 ? Math.max(4, (dirNonBen / Math.max(1, totalObs)) * plotW) : 0;
            const isFull = arm.armId === 'orthogonal_three_atlas';
            return (
              <g key={arm.armId}>
                <title>
                  {arm.label}: target={arm.targetMatched}/{totalObs}, target+platform={tp}/{totalObs}, direction supported={arm.directionSupportedMatched} ({dirBen} benefit, {dirNonBen} non-benefit), all 6 claims={arm.allSixClaimsSupported}, abstention={(Number(arm.abstentionRate || 0) * 100).toFixed(1)}%, controls={arm.adversarialControlsPassed}/{arm.adversarialControlsTotal}
                </title>
                <rect
                  x={0}
                  y={y}
                  width={W}
                  height={rowH - 4}
                  rx="6"
                  fill={isFull ? '#f3efff' : idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
                />
                <text x={padL - 12} y={y + 21} textAnchor="end" fontSize="11.5" fontWeight={isFull ? '700' : '600'} fill="#0f172a">
                  {shortArmName(arm)}
                </text>
                <text x={padL - 12} y={y + 38} textAnchor="end" fontSize="10" fill="#64748b">
                  Controls {arm.adversarialControlsPassed}/{arm.adversarialControlsTotal} · Abstain {(Number(arm.abstentionRate || 0) * 100).toFixed(1)}%
                </text>

                {/* Top bar: target + platform matched */}
                <rect x={padL} y={y + 9} width={tpW} height={13} rx="3" fill={isFull ? '#6d28d9' : '#8b5cf6'} />
                <text x={padL + tpW + 6} y={y + 19.5} fontSize="10.5" fontWeight="700" fill="#3b0764">
                  {tp}/{totalObs} tgt+platform ({arm.targetMatched} tgt)
                </text>

                {/* Bottom stacked bar: direction-supported benefit + non-benefit/harm */}
                {benW > 0 && (
                  <rect x={padL} y={y + 28} width={benW} height={13} rx="3" fill="#059669" />
                )}
                {nonBenW > 0 && (
                  <rect x={padL + benW + 2} y={y + 28} width={nonBenW} height={13} rx="3" fill="#b91c1c" />
                )}
                <text x={padL + benW + nonBenW + 8} y={y + 38.5} fontSize="10.5" fontWeight="700" fill="#0f172a">
                  {dirBen} benefit · {dirNonBen} non-benefit · 0/{totalObs} all-6-claims
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Exact Audit Ledger Table */}
      <div className="pr-table-wrap">
        <table className="pr-table">
          <thead>
            <tr>
              <th>Evaluation Arm (Out-of-Sample · No Curated Notes)</th>
              <th className="num">Target</th>
              <th className="num">Target + Platform</th>
              <th className="num">Dir. Supported (Benefit)</th>
              <th className="num">Dir. Supported (Non-Benefit)</th>
              <th className="num">All 6 Claims</th>
              <th className="num">Abstention</th>
              <th className="num">14 Controls</th>
            </tr>
          </thead>
          <tbody>
            {arms.map(arm => (
              <tr key={arm.armId} className={arm.armId === 'orthogonal_three_atlas' ? 'is-selected' : ''}>
                <td>
                  <strong>{shortArmName(arm)}</strong>
                  <div className="pr-note">
                    {arm.armId === 'orthogonal_three_atlas'
                      ? `Class I 3-atlas: ${arm.classICellNominatedCount}/${arm.classIEvaluableBenefitCount} · Class II remote preserved: ${arm.classIIRemotePreservedCount}/${arm.classIIEvaluableBenefitCount}`
                      : arm.armId === 'orthogonal_bulk_organ_proxy'
                        ? `Computed HPO bulk-organ assignment: ${(Number(arm.bulkOrganAssignmentRate || 0) * 100).toFixed(1)}%`
                        : `Wrong-direction control failures: ${arm.wrongDirectionControlsCount}/${arm.adversarialControlsTotal}`}
                  </div>
                </td>
                <td className="num">{arm.targetMatched}/{totalObs}</td>
                <td className="num">{arm.targetAndPlatformMatched}/{totalObs}</td>
                <td className="num">{arm.directionSupportedBenefit}/{arm.benefitSubset?.total ?? 51}</td>
                <td className="num">{arm.directionSupportedNonBenefit}/{totalObs - (arm.benefitSubset?.total ?? 51)}</td>
                <td className="num"><strong>{arm.allSixClaimsSupported}/{totalObs}</strong></td>
                <td className="num">{arm.abstentionCount}/{arm.evaluableWithDiseaseId} ({(Number(arm.abstentionRate || 0) * 100).toFixed(1)}%)</td>
                <td className="num">{arm.adversarialControlsPassed}/{arm.adversarialControlsTotal}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Explicit Denominator & Adverse-Endpoint Parity Callout */}
      <div className="pr-callout is-warn">
        <strong>Retrospective Denominator &amp; Adverse-Endpoint Parity (Never 51/51 or 100% Recovery):</strong>{' '}
        All <strong>{totalObs}</strong> direct endpoint observations from <code>endpointEvidence.json</code> are evaluated
        (51 benefit, 13 mixed, 8 surrogate, 6 null, 6 unknown, 1 harm), including{' '}
        <strong>{missingDid}</strong> rows lacking disease IDs (<strong>{missingBenDid}</strong> among benefit rows) and{' '}
        <strong>0/{totalObs}</strong> satisfying all six independent claims automatically.
        {adverseMatches.length > 0 && (
          <div style={{ marginTop: 6 }}>
            <strong>Adverse / Null Endpoints Whose Direction Also Matched ({adverseMatches.length}):</strong>{' '}
            {adverseMatches.map(m => (
              <span key={m.endpointId}>
                <code>{m.assessmentId}</code> ({m.outcome}: {m.endpointDescription})
              </span>
            ))}
            {' '}— proving that mechanistic direction compatibility alone does NOT establish clinical safety or efficacy.
          </div>
        )}
      </div>
    </div>
  );
}

/* =========================================================================
 * Slide-Over Comparative Dossier Drawer (All 6 Structured Sections)
 * ========================================================================= */
function ComparativeDossierDrawer({ open, loading, error, entry, framework, onClose }) {
  const [expandedAction, setExpandedAction] = useState(null);

  useEffect(() => {
    setExpandedAction(null);
  }, [entry?.stratum?.stratumId]);

  const s = entry?.stratum || null;
  const concepts = useMemo(() => entry?.concepts || [], [entry]);
  const hazard = useMemo(() => (s ? formatUpperTailStatus(s.upperTailDosageHazard) : null), [s]);
  const epi = useMemo(() => (s ? formatOrphanetEpidemiology(s.orphanetEpidemiology) : null), [s]);
  const clinvar = useMemo(() => (s ? formatClinvarSummary(s.clinvarConditionCounts) : null), [s]);
  const rna = useMemo(() => (s ? formatEndogenousRnaSummary(s.rnaFeatures) : null), [s]);

  const handleExportMd = () => {
    if (!entry) return;
    const md = buildComparativeDossierMarkdown(entry, framework);
    triggerDownload(`dossier-${s.gene}-${s.diseaseId.replace(':', '_')}.md`, md, 'text/markdown;charset=utf-8');
  };

  const handleExportCsv = () => {
    if (!entry) return;
    const csv = conceptsToCsv([entry]);
    triggerDownload(`dossier-${s.gene}-${s.diseaseId.replace(':', '_')}.csv`, csv, 'text/csv;charset=utf-8');
  };

  const handleExportJson = () => {
    if (!entry) return;
    triggerDownload(
      `dossier-${s.gene}-${s.diseaseId.replace(':', '_')}.json`,
      JSON.stringify(entry, null, 2) + '\n',
      'application/json;charset=utf-8',
    );
  };

  const nextExperiments = useMemo(() => {
    const seen = new Set();
    const list = [];
    for (const c of concepts) {
      const key = `${c.nextDecidingClaim}:${c.nextDecidingUncertainty}`;
      if (!c.nextDecidingUncertainty || seen.has(key)) continue;
      seen.add(key);
      list.push({
        claim: CLAIM_META[c.nextDecidingClaim]?.label || c.nextDecidingClaim,
        uncertainty: c.nextDecidingUncertainty,
        actions: concepts
          .filter(x => x.nextDecidingUncertainty === c.nextDecidingUncertainty)
          .map(x => x.actionLabel),
      });
    }
    return list;
  }, [concepts]);

  return (
    <Drawer
      open={open}
      onClose={onClose}
      width={Math.min(860, typeof window !== 'undefined' ? window.innerWidth - 20 : 840)}
      title={
        s ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
              <span style={{ fontWeight: 700, fontSize: 16, color: '#0f172a' }}>{s.gene}</span>
              <span className="pr-pill is-violet">{s.diseaseId}</span>
              <span className={`pr-pill ${SEVERITY_META[s.severityProfile?.severityLabel]?.tone || 'is-unassessed'}`}>
                {formatSeverityLabel(s.severityProfile?.severityLabel)}
              </span>
              {s.mechanismConflict && <span className="pr-pill is-conflict">Conflict · Abstain</span>}
            </div>
            <span style={{ fontSize: 12, fontWeight: 400, color: '#475569' }}>
              {s.diseaseName}{s.subStratumLabel ? ` — ${s.subStratumLabel}` : ''}
            </span>
          </div>
        ) : (
          'Comparative Therapeutic Dossier'
        )
      }
      extra={
        s && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            <button type="button" className="pr-btn is-sm is-primary" onClick={handleExportMd}>
              Export MD
            </button>
            <button type="button" className="pr-btn is-sm" onClick={handleExportCsv}>
              CSV
            </button>
            <button type="button" className="pr-btn is-sm" onClick={handleExportJson}>
              JSON
            </button>
          </div>
        )
      }
      styles={{
        body: { background: '#f6f5fb', padding: '14px 16px' },
        header: { borderBottom: '1px solid #e5e0f4' },
      }}
    >
      {loading && (
        <div className="pr-callout is-slate" role="status">
          Loading full 11-action comparative dossier from genome-wide shard…
        </div>
      )}
      {error && (
        <div className="pr-callout is-danger" role="alert">
          <strong>Unable to load stratum dossier:</strong> {error}
        </div>
      )}

      {!loading && !error && s && (
        <div className="pr-drawer-sections">
          {/* 1. Mechanism, Inheritance, Substrate & Upper-Tail Scrutiny */}
          <section className="pr-drawer-block" aria-label="Mechanism and upper-tail scrutiny">
            <h3>
              <span>1. Mechanism, Inheritance, Substrate &amp; Upper-Tail Scrutiny</span>
              <span className={`pr-pill ${hazard.isFlagged ? 'is-warn' : 'is-unknown'}`}>
                {hazard.label}
              </span>
            </h3>
            <div className="pr-kv-grid" style={{ marginBottom: 10 }}>
              <div className="pr-kv-item">
                <span>Mechanism</span>
                <strong>{formatMechanismLabel(s.molecularMechanism)}</strong>
              </div>
              <div className="pr-kv-item">
                <span>Inheritance / Substrate</span>
                <strong>{s.inheritanceMode || '—'} · {String(s.intactAlleleSubstrate || 'unknown').replace(/_/g, ' ')}</strong>
              </div>
              <div className="pr-kv-item">
                <span>Onset / Tissue</span>
                <strong>{formatOnsetWindow(s.onsetWindow)} · {formatTissueLabel(s.primaryLesionTissue)}</strong>
              </div>
              <div className="pr-kv-item">
                <span>ClinGen HI / TS</span>
                <strong>HI={s.dosageAndConstraint?.clingenHI ?? '—'} · TS={s.dosageAndConstraint?.clingenTS ?? '—'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>Collins pHaplo / pTriplo</span>
                <strong>{s.dosageAndConstraint?.collinsPHaplo ?? '—'} / {s.dosageAndConstraint?.collinsPTriplo ?? '—'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>gnomAD LOEUF / misZ</span>
                <strong>{s.dosageAndConstraint?.gnomadLoeuf ?? '—'} / {s.dosageAndConstraint?.gnomadMisZ ?? '—'}</strong>
              </div>
            </div>
            <div className={`pr-callout ${hazard.isFlagged ? '' : 'is-slate'}`}>
              <strong>{hazard.curatedWarningId ? `Upper-Tail Warning (${hazard.curatedWarningId}):` : 'Upper-Tail Dosage Notice:'}</strong>{' '}
              {hazard.reason || hazard.notice}
              {' '}
              <span className="pr-note">
                (Evolutionary constraint LOEUF/pLI is context only — never infers haploinsufficiency.)
              </span>
            </div>
            {epi.lines.length > 0 && (
              <div className="pr-note" style={{ marginTop: 8 }}>
                <strong>Orphanet Epidemiology:</strong> {epi.lines.join(' · ')} — <em>{epi.notice}</em>
              </div>
            )}
          </section>

          {/* 2. Competing Actions x 6-Claim Non-Collapsed Ledger */}
          <section className="pr-drawer-block" aria-label="Competing actions six-claim ledger">
            <h3>
              <span>2. Competing Actions × 6-Claim Non-Collapsed Ledger ({concepts.length} Actions)</span>
              <span className="pr-note">Click any action row to inspect full claim rationales</span>
            </h3>
            <div className="pr-table-wrap">
              <table className="pr-table">
                <thead>
                  <tr>
                    <th>Therapeutic Action &amp; Target</th>
                    {CLAIM_ORDER.map(k => (
                      <th key={k} style={{ textAlign: 'center' }}>{CLAIM_META[k].shortLabel}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {concepts.map(c => {
                    const isExpanded = expandedAction === c.therapeuticAction;
                    return (
                      <tr
                        key={c.conceptId || c.therapeuticAction}
                        className={`is-clickable ${isExpanded ? 'is-selected' : ''}`}
                        onClick={() => setExpandedAction(isExpanded ? null : c.therapeuticAction)}
                      >
                        <td>
                          <strong>{c.actionLabel}</strong>
                          <div className="pr-note">
                            Target: <code>{c.targetGene}</code> ({c.targetRole}) · {formatModalityLabel(c.modalityPlatform)}
                          </div>
                        </td>
                        {CLAIM_ORDER.map(k => {
                          const st = formatClaimStatus(c.claims?.[k]?.status);
                          return (
                            <td key={k} style={{ textAlign: 'center' }}>
                              <span className={`pr-claim-cell ${st.tone}`} title={`${CLAIM_META[k].label}: ${st.label}`}>
                                {st.short}
                              </span>
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {expandedAction && (() => {
              const c = concepts.find(x => x.therapeuticAction === expandedAction);
              if (!c) return null;
              return (
                <div className="pr-callout is-slate" style={{ marginTop: 10 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <strong>{c.actionLabel} — Full 6-Claim Rationale ({c.targetGene}, {c.modalityPlatform})</strong>
                    <button type="button" className="pr-btn is-sm" onClick={() => setExpandedAction(null)}>Close</button>
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 4 }}>
                    {CLAIM_ORDER.map(k => {
                      const cl = c.claims?.[k];
                      const st = formatClaimStatus(cl?.status);
                      return (
                        <li key={k}>
                          <strong>{CLAIM_META[k].label}</strong>{' '}
                          <span className={`pr-pill ${st.tone}`}>{st.label}</span>:{' '}
                          {cl?.reason || 'Unassessed'}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              );
            })()}
          </section>

          {/* 3. Quantitative Endogenous RNA-Upregulation Panel */}
          <section className="pr-drawer-block" aria-label="Endogenous RNA upregulation features">
            <h3>
              <span>3. Quantitative Endogenous RNA-Upregulation Panel (GENCODE v47)</span>
              <span className="pr-pill is-info">{rna.maneTranscript || 'MANE unannotated'}</span>
            </h3>
            <div className="pr-kv-grid" style={{ marginBottom: 10 }}>
              <div className="pr-kv-item">
                <span>CDS / Exons</span>
                <strong>{rna.cdsLengthBp != null ? `${rna.cdsLengthBp.toLocaleString()} bp` : '—'} · {rna.exonCount ?? '—'} ex</strong>
              </div>
              <div className="pr-kv-item">
                <span>NMD / Retained Intron Isoforms</span>
                <strong>{rna.nmdIsoformCount ?? '—'} NMD · {rna.retainedIntronIsoformCount ?? '—'} RI</strong>
              </div>
              <div className="pr-kv-item">
                <span>5&apos;UTR / 3&apos;UTR Length</span>
                <strong>{rna.utr5LengthBp ?? '—'} bp / {rna.utr3LengthBp ?? '—'} bp</strong>
              </div>
              <div className="pr-kv-item">
                <span>5&apos;UTR uORFs (Complete / ATG)</span>
                <strong>{rna.uorfCompleteCount ?? '—'} / {rna.uorfAtgCount ?? '—'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>Overlapping Antisense (NAT)</span>
                <strong>{rna.overlappingAntisenseGenes.length ? rna.overlappingAntisenseGenes.join(', ') : 'None'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>NMD-Escape CDS Fraction</span>
                <strong>{rna.nmdEscapeCdsFraction != null ? `${(rna.nmdEscapeCdsFraction * 100).toFixed(1)}%` : '—'}</strong>
              </div>
            </div>
            <div className="pr-callout is-violet">
              <strong>Diverted-Precursor Splicing Ceiling (NMD / Poison-Exon Only):</strong> <code>{rna.diversionFormula}</code>
              <div className="pr-note" style={{ marginTop: 3 }}>{rna.notice}</div>
            </div>
          </section>

          {/* 4. Condition-Scoped ClinVar Variant Profile */}
          <section className="pr-drawer-block" aria-label="Condition-scoped ClinVar variant profile">
            <h3>
              <span>4. Condition-Scoped ClinVar Variant Profile</span>
              <span className="pr-pill is-warn">Variant Counts — NOT Patient Prevalence</span>
            </h3>
            <div className="pr-kv-grid" style={{ marginBottom: 8 }}>
              <div className="pr-kv-item">
                <span>P/LP Submissions</span>
                <strong>{clinvar.plpTotal != null ? clinvar.plpTotal.toLocaleString() : '—'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>P/LP (1-Star+)</span>
                <strong>{clinvar.plp1StarPlus != null ? clinvar.plp1StarPlus.toLocaleString() : '—'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>VUS / Conflicting</span>
                <strong>{clinvar.vusTotal ?? '—'} / {clinvar.conflictingTotal ?? '—'}</strong>
              </div>
            </div>
            {clinvar.classes.length > 0 && (
              <div className="pr-competing-chips" style={{ marginBottom: 8 }}>
                {clinvar.classes.map(cls => (
                  <span key={cls.key} className="pr-concept-chip">
                    {cls.label}: <strong>{cls.count.toLocaleString()}</strong>
                  </span>
                ))}
              </div>
            )}
            <p className="pr-note" style={{ margin: 0 }}>{clinvar.notice}</p>
          </section>

          {/* 5. 3-Atlas Cell-Type Chain & Compartment Prior */}
          <section className="pr-drawer-block" aria-label="Three-atlas cell-type chain and compartment prior">
            <h3>
              <span>5. 3-Atlas Cell-Type Chain &amp; Subcellular Compartment Prior</span>
              <Link to={`/gene?gene=${encodeURIComponent(s.gene)}`} className="pr-btn is-sm">
                Open Gene Explorer →
              </Link>
            </h3>
            <div className="pr-atlas-cards" style={{ marginBottom: 10 }}>
              {[
                ['DescartesHuman', 'Descartes Human (DH)'],
                ['HumanCellLandscape', 'Human Cell Landscape (HCL)'],
                ['CellWeaver_scBaseCount', 'CellWeaver scBaseCount (CW)'],
              ].map(([atlasId, label]) => {
                const blk = s.threeAtlasCells?.atlases?.[atlasId];
                const topCells = blk?.topSignificantCells || [];
                return (
                  <div key={atlasId} className="pr-atlas-card">
                    <h4>{label}</h4>
                    <div className="pr-note" style={{ marginBottom: 4 }}>
                      Matched HPOs: <strong>{blk?.matchedPhenotypeCount ?? 0}</strong>
                      {blk?.targetExprPctInTopSigCells != null && ` · Top-sig expr: ${blk.targetExprPctInTopSigCells}%`}
                    </div>
                    {topCells.length > 0 ? (
                      <ul style={{ margin: 0, paddingLeft: 16, display: 'grid', gap: 3 }}>
                        {topCells.slice(0, 3).map(cell => (
                          <li key={cell.cell}>
                            <strong>{String(cell.cell).replaceAll('_', ' ')}</strong>{' '}
                            <span className="pr-note">
                              (q={Number(cell.minQ).toExponential(1)}, expr {cell.targetExprPercentile ?? '—'}%)
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div className="pr-note">No significant cells in this atlas.</div>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="pr-callout is-slate">
              <strong>UniProt Compartment Prior:</strong>{' '}
              {s.compartmentPrior?.locations?.length
                ? s.compartmentPrior.locations.join(', ')
                : 'Unannotated'}{' '}
              <em>(hypothesis prior only — never certifies extracellular cross-correction).</em>
              <br />
              <strong>Class I / Class II Caveat:</strong> 3-atlas cell-type specificity informs cell-autonomous target-lineage coherence (Class I) and never penalizes remote-producer / bypass therapies (Class II) or certifies delivery/efficacy.
            </div>
          </section>

          {/* 6. Open Targets Care/Pipeline & Next Deciding Experiment */}
          <section className="pr-drawer-block" aria-label="Open Targets care status and next deciding experiments">
            <h3>
              <span>6. Open Targets Care Status &amp; Next Deciding Experiment</span>
              <span className={`pr-pill ${s.openTargetsCare?.hasApprovedDrugSameDisease ? 'is-green' : 'is-warn'}`}>
                {s.openTargetsCare?.hasApprovedDrugSameDisease ? 'Approved Drug Recorded' : 'No Approved Drug in OT 26.12'}
              </span>
            </h3>
            <div className="pr-kv-grid" style={{ marginBottom: 10 }}>
              <div className="pr-kv-item">
                <span>Approved (Same Disease)</span>
                <strong>
                  {s.openTargetsCare?.approvedDrugsSameDisease?.length
                    ? s.openTargetsCare.approvedDrugsSameDisease.slice(0, 3).join(', ')
                    : 'None recorded'}
                </strong>
              </div>
              <div className="pr-kv-item">
                <span>Max Clinical Stage</span>
                <strong>{s.openTargetsCare?.maxClinicalStage || 'None'}</strong>
              </div>
              <div className="pr-kv-item">
                <span>Terminated / Stopped Trials</span>
                <strong>{s.openTargetsCare?.terminatedTrialCount ?? 0}</strong>
              </div>
            </div>
            {nextExperiments.length > 0 && (
              <div style={{ marginBottom: 8 }}>
                <strong style={{ fontSize: 12.5 }}>Next Deciding Experiments Across Competing Actions:</strong>
                <ul style={{ margin: '5px 0 0', paddingLeft: 18, display: 'grid', gap: 4, fontSize: 12 }}>
                  {nextExperiments.slice(0, 5).map(exp => (
                    <li key={`${exp.claim}:${exp.uncertainty}`}>
                      <code>{exp.uncertainty}</code> ({exp.claim}) — gates{' '}
                      <span className="pr-note">{exp.actions.slice(0, 3).join(', ')}{exp.actions.length > 3 ? ` +${exp.actions.length - 3} more` : ''}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <p className="pr-note" style={{ margin: 0 }}>
              {s.openTargetsCare?.absenceOfTrialsDisclaimer || 'Absence of competing trials never automatically earns priority.'}
            </p>
          </section>
        </div>
      )}
    </Drawer>
  );
}

/* =========================================================================
 * MAIN PAGE: Therapeutic Prioritisation Atlas (/prioritize)
 * ========================================================================= */
export default function PrioritisationPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlState = useMemo(() => parsePrioritiseParams(searchParams), [searchParams]);

  const [framework, setFramework] = useState(null);
  const [fwError, setFwError] = useState(null);

  // Genome-wide index.json lazy state (16,583 strata across 6,417 genes)
  const [fullIndexRows, setFullIndexRows] = useState(null);
  const [indexLoading, setIndexLoading] = useState(false);

  // Tab 1 local filters
  const [t1Query, setT1Query] = useState(urlState.q);
  const [t1Severity, setT1Severity] = useState('all');
  const [t1Care, setT1Care] = useState('all');
  const [t1Mech, setT1Mech] = useState('all');
  const [t1UltraRare, setT1UltraRare] = useState(false);
  const [t1Sort, setT1Sort] = useState('severity');
  const [t1Page, setT1Page] = useState(1);

  // Tab 2 local filters
  const [t2Query, setT2Query] = useState('');
  const [t2Mech, setT2Mech] = useState('all');
  const [t2UpperTail, setT2UpperTail] = useState(false);

  // Slide-over Comparative Dossier Drawer state
  const [drawerEntry, setDrawerEntry] = useState(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState(null);

  useEffect(() => {
    document.title = 'Therapeutic Prioritisation Atlas · Rare Disease Celltyping Portal';
  }, []);

  // Load main prioritisationFramework.json on mount
  useEffect(() => {
    let active = true;
    fetchCachedJson('/data/evidence/prioritisationFramework.json')
      .then(data => {
        if (active) setFramework(data);
      })
      .catch(err => {
        if (active) setFwError(err.message || 'Failed to load prioritisationFramework.json');
      });
    return () => { active = false; };
  }, []);

  // Lazy-load genome-wide index.json (16,583 strata) in the background after framework loads
  useEffect(() => {
    if (!framework || fullIndexRows || indexLoading) return;
    let active = true;
    setIndexLoading(true);
    fetchCachedJson(buildPrioritisationAssetUrl('index.json'))
      .then(data => {
        if (active && Array.isArray(data?.rows)) {
          setFullIndexRows(data.rows.map(normalizeUnmetNeedRow));
        }
      })
      .catch(() => {
        // Gracefully remain on the 120 representative strata if index.json is unavailable
      })
      .finally(() => {
        if (active) setIndexLoading(false);
      });
    return () => { active = false; };
  }, [framework, fullIndexRows, indexLoading]);

  const updateUrl = useCallback(
    patch => {
      const next = {
        view: patch.view !== undefined ? patch.view : urlState.view,
        action: patch.action !== undefined ? patch.action : urlState.action,
        stratum: patch.stratum !== undefined ? patch.stratum : urlState.stratum,
        q: patch.q !== undefined ? patch.q : urlState.q,
      };
      setSearchParams(serializePrioritiseParams(next), { replace: false });
    },
    [urlState, setSearchParams],
  );

  // Hydrate Slide-Over Comparative Dossier Drawer from ?stratum=
  useEffect(() => {
    const sid = urlState.stratum;
    if (!sid) {
      setDrawerEntry(null);
      setDrawerLoading(false);
      setDrawerError(null);
      return;
    }
    if (!framework) return;

    const showcase = findShowcaseEntryByStratumId(framework, sid);
    if (showcase) {
      setDrawerEntry(showcase);
      setDrawerLoading(false);
      setDrawerError(null);
      return;
    }

    const shardKey = inferShardKeyFromStratumId(sid);
    const shardUrl = buildPrioritisationShardUrl(shardKey);
    if (!shardUrl) {
      setDrawerEntry(null);
      setDrawerError(`Unrecognized stratum identifier: ${sid}`);
      return;
    }

    let active = true;
    setDrawerLoading(true);
    setDrawerError(null);
    fetchCachedJson(shardUrl)
      .then(shard => {
        if (!active) return;
        const found = (shard?.entries || []).find(e => e?.stratum?.stratumId === sid);
        if (found) {
          setDrawerEntry(found);
        } else {
          setDrawerEntry(null);
          setDrawerError(`Stratum ${sid} not found in ${shardKey}.json`);
        }
      })
      .catch(err => {
        if (active) {
          setDrawerEntry(null);
          setDrawerError(err.message || `Failed to load ${shardKey}.json`);
        }
      })
      .finally(() => {
        if (active) setDrawerLoading(false);
      });
    return () => { active = false; };
  }, [urlState.stratum, framework]);

  const openStratum = useCallback(
    stratumId => {
      if (!stratumId) return;
      updateUrl({ stratum: stratumId });
    },
    [updateUrl],
  );

  const closeDrawer = useCallback(() => {
    updateUrl({ stratum: '' });
  }, [updateUrl]);

  // Derived data for Tab 1
  const kpis = useMemo(() => getUnmetNeedKpis(framework), [framework]);
  const severityRows = useMemo(() => getSeverityDistribution(framework), [framework]);
  const unmetNeedSourceRows = useMemo(() => {
    if (fullIndexRows) return fullIndexRows;
    return (framework?.unmetNeed?.topRepresentativeStrata || []).map(normalizeUnmetNeedRow);
  }, [fullIndexRows, framework]);

  const filteredUnmetRows = useMemo(
    () =>
      filterUnmetNeedRows(unmetNeedSourceRows, {
        q: t1Query,
        severity: t1Severity,
        careStatus: t1Care,
        mechanism: t1Mech,
        ultraRareOnly: t1UltraRare,
        sortBy: t1Sort,
        sortDir: t1Sort === 'gene' || t1Sort === 'disease' ? 'asc' : 'desc',
      }),
    [unmetNeedSourceRows, t1Query, t1Severity, t1Care, t1Mech, t1UltraRare, t1Sort],
  );

  const t1TotalPages = Math.max(1, Math.ceil(filteredUnmetRows.length / PAGE_SIZE));
  const t1SafePage = Math.min(t1Page, t1TotalPages);
  const t1VisibleRows = useMemo(
    () => filteredUnmetRows.slice((t1SafePage - 1) * PAGE_SIZE, t1SafePage * PAGE_SIZE),
    [filteredUnmetRows, t1SafePage],
  );

  // Derived data for Tab 2
  const periodicTable = useMemo(() => getActionPeriodicTable(framework), [framework]);
  const competingRows = useMemo(
    () =>
      getCompetingConceptRows(framework?.developmentConcepts || [], {
        actionId: urlState.action,
        q: t2Query,
        mechanism: t2Mech,
        upperTailOnly: t2UpperTail,
      }),
    [framework, urlState.action, t2Query, t2Mech, t2UpperTail],
  );

  // Genome-wide fallback matches in Tab 2 when searching a gene outside the 44 showcase strata
  const t2GenomeMatches = useMemo(() => {
    const q = t2Query.trim();
    if (!q || !fullIndexRows || competingRows.length > 0) return [];
    return filterUnmetNeedRows(fullIndexRows, { q, mechanism: t2Mech }).slice(0, 20);
  }, [t2Query, t2Mech, fullIndexRows, competingRows.length]);

  // Derived data for Tab 3
  const researchData = useMemo(() => getResearchPriorityData(framework), [framework]);

  // Header Export CSV / JSON handlers across all 3 views
  const handleExportCsv = () => {
    if (!framework) return;
    if (urlState.view === 'unmet-need') {
      triggerDownload(
        'prioritisation-unmet-need.csv',
        unmetNeedToCsv(filteredUnmetRows.slice(0, 2000)),
        'text/csv;charset=utf-8',
      );
    } else if (urlState.view === 'concepts') {
      triggerDownload(
        'prioritisation-competing-concepts.csv',
        conceptsToCsv(competingRows, urlState.action),
        'text/csv;charset=utf-8',
      );
    } else {
      triggerDownload(
        'prioritisation-research-and-tech-unlocks.csv',
        researchToCsv(framework),
        'text/csv;charset=utf-8',
      );
    }
  };

  const handleExportJson = () => {
    if (!framework) return;
    const payload = buildPrioritisationExportJson(framework, {
      view: urlState.view,
      action: urlState.action || null,
      stratum: urlState.stratum || null,
    });
    triggerDownload(
      `prioritisation-${urlState.view}.json`,
      JSON.stringify(payload, null, 2) + '\n',
      'application/json;charset=utf-8',
    );
  };

  const activeActionObj = useMemo(
    () => periodicTable.find(a => a.actionId === urlState.action) || null,
    [periodicTable, urlState.action],
  );

  return (
    <div className="pr-page">
      <CustomHeader activePageKey="prioritize" />
      <main className="pr-main">
        {/* Compact Cosmic Executive Header */}
        <header className="pr-exec-header">
          <div className="pr-exec-left">
            <div className="pr-exec-title-row">
              <span className="pr-kicker">Orthogonal 6-Claim Framework</span>
              <h1>Therapeutic Prioritisation Atlas</h1>
            </div>
            <p>
              Compare competing therapeutic actions side-by-side across 16,583 rare disease strata and 11 canonical actions (22 portal modalities) without composite scores, entry-gate severity drops, or fabricated patient prevalence percentages.
            </p>
          </div>
          <div className="pr-hero-actions">
            <Link to="/prioritize/census" className="pr-btn pr-btn-dark">
              Rare Disease Census →
            </Link>
            <button type="button" className="pr-btn pr-btn-dark" onClick={handleExportCsv} disabled={!framework}>
              Export CSV
            </button>
            <button type="button" className="pr-btn pr-btn-dark" onClick={handleExportJson} disabled={!framework}>
              Export JSON
            </button>
          </div>
        </header>

        {/* 3-Tab Switcher + Epistemic Disclosure Pill */}
        <div className="pr-nav-strip">
          <div className="pr-pill-tabs" role="tablist" aria-label="Prioritisation Atlas Views">
            <button
              type="button"
              role="tab"
              className="pr-pill-tab"
              aria-selected={urlState.view === 'unmet-need'}
              onClick={() => updateUrl({ view: 'unmet-need' })}
            >
              Unmet Need Atlas
              <span className="pr-tab-badge">16,583</span>
            </button>
            <button
              type="button"
              role="tab"
              className="pr-pill-tab"
              aria-selected={urlState.view === 'concepts'}
              onClick={() => updateUrl({ view: 'concepts' })}
            >
              Competing Concepts
              <span className="pr-tab-badge">11 × 22</span>
            </button>
            <button
              type="button"
              role="tab"
              className="pr-pill-tab"
              aria-selected={urlState.view === 'research'}
              onClick={() => updateUrl({ view: 'research' })}
            >
              Research &amp; Tech Unlocks
              <span className="pr-tab-badge">14/14</span>
            </button>
          </div>

          <details className="pr-disclosure-pill">
            <summary>
              <span className="pr-disc-dot" aria-hidden="true" />
              <span>Epistemic Guardrails: 6 independent claims · no composite score · unknown ≠ safe</span>
            </summary>
            <div className="pr-disclosure-body">
              <ul>
                {(framework?.metadata?.limitations || [
                  'No composite score or fabricated probability is computed; all six claims remain independent.',
                  'Missing evidence stays null/unknown and never certifies safety or boosts priority.',
                  'Legacy HPO severity is retained solely as an outcome-burden attribute and is never an entry gate.',
                ]).map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          </details>
        </div>

        {fwError && (
          <section className="pr-card" role="alert" aria-label="Local prioritisation release not built">
            <div className="pr-card-head" style={{ marginBottom: 8 }}>
              <div>
                <h2>Local Prioritisation Release Not Built</h2>
                <p>
                  <code>/data/evidence/prioritisationFramework.json</code> is a local research build output and is intentionally excluded from Git ({fwError}).
                </p>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                <Link to="/prioritize/census" className="pr-btn is-sm is-primary">
                  Open Rare Disease Census →
                </Link>
                <Link to="/discover" className="pr-btn is-sm">
                  Open Discovery →
                </Link>
              </div>
            </div>
            <div className="pr-callout is-slate">
              <strong>To generate and publish the local Therapeutic Prioritisation Atlas release:</strong>
              <pre style={{ margin: '8px 0 0', fontSize: 12, overflowX: 'auto' }}>
{`python3 scripts/fetch_prioritisation_sources.py --download
python3 scripts/fetch_prioritisation_sources.py --normalize
python3 scripts/build_therapeutic_framework.py
node scripts/publish_evidence_indexes.mjs`}
              </pre>
            </div>
          </section>
        )}
        {!framework && !fwError && (
          <div className="pr-callout is-slate" role="status">
            Loading Therapeutic Prioritisation Atlas (<code>prioritisationFramework.json</code>)…
          </div>
        )}

        {/* =================================================================
         * TAB 1: UNMET NEED ATLAS (?view=unmet-need)
         * ================================================================= */}
        {framework && urlState.view === 'unmet-need' && (
          <>
            <section className="pr-kpi-grid" aria-label="Unmet need executive metrics">
              {kpis.map(kpi => (
                <div key={kpi.id} className={`pr-kpi ${kpi.tone}`}>
                  <span className="pr-kpi-label">{kpi.label}</span>
                  <strong className="pr-kpi-val">{Number(kpi.value).toLocaleString()}</strong>
                  <span className="pr-kpi-sub">{kpi.sub}</span>
                </div>
              ))}
            </section>

            <section className="pr-chart-grid" aria-label="Severity and mechanism distribution">
              <SeverityDistributionChart
                rows={severityRows}
                activeSeverity={t1Severity}
                onSelectSeverity={sev => {
                  setT1Severity(sev);
                  setT1Page(1);
                }}
              />

              <div className="pr-card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div className="pr-card-head" style={{ marginBottom: 0 }}>
                  <div>
                    <h3>Mechanism &amp; Care Coverage</h3>
                    <p>Condition-scoped mechanisms across all 16,583 strata; unreviewed mechanisms stay explicitly <code>unknown</code>.</p>
                  </div>
                </div>
                <div className="pr-table-wrap">
                  <table className="pr-table">
                    <thead>
                      <tr>
                        <th>Molecular Mechanism</th>
                        <th className="num">Strata</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(framework.unmetNeed?.summary?.byMechanism || {})
                        .sort((a, b) => b[1] - a[1])
                        .map(([mech, count]) => (
                          <tr
                            key={mech}
                            className={`is-clickable ${t1Mech === mech ? 'is-selected' : ''}`}
                            onClick={() => {
                              setT1Mech(t1Mech === mech ? 'all' : mech);
                              setT1Page(1);
                            }}
                          >
                            <td><strong>{formatMechanismLabel(mech)}</strong></td>
                            <td className="num">{Number(count).toLocaleString()}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                <div className="pr-note">
                  Open Targets 26.12 care status: <strong>{(framework.unmetNeed?.summary?.byApprovedCareStatus?.no_approved_drug_in_ot ?? 0).toLocaleString()}</strong> strata with no approved drug · <strong>{(framework.unmetNeed?.summary?.byApprovedCareStatus?.approved_drug_present ?? 0).toLocaleString()}</strong> with an approved drug.
                </div>
              </div>
            </section>

            <section className="pr-card" aria-label="Genome-wide rare disease strata table">
              <div className="pr-card-head">
                <div>
                  <h2>Genome-Wide Rare Disease Unmet Need Table</h2>
                  <p>
                    Click any stratum row to open its full 11-action Comparative Dossier Drawer (lazy-loaded on demand from 26 A–Z gene shards).
                  </p>
                </div>
                <span className={`pr-pill ${fullIndexRows ? 'is-green' : 'is-info'}`}>
                  {fullIndexRows
                    ? `${fullIndexRows.length.toLocaleString()} genome-wide strata · 6,417 genes`
                    : indexLoading
                      ? 'Loading 16,583-stratum index…'
                      : '120 representative strata'}
                </span>
              </div>

              <div className="pr-filter-bar">
                <input
                  type="search"
                  placeholder="Search any of 6,417 genes or 11,077 diseases (e.g. SYNGAP1, CHD2, RPE65, OMIM:615369)…"
                  value={t1Query}
                  onChange={e => {
                    setT1Query(e.target.value);
                    setT1Page(1);
                  }}
                  aria-label="Search disease strata"
                />
                <select
                  value={t1Severity}
                  onChange={e => { setT1Severity(e.target.value); setT1Page(1); }}
                  aria-label="Filter by severity tier"
                >
                  <option value="all">Severity: All</option>
                  <option value="profound">Profound</option>
                  <option value="severe">Severe</option>
                  <option value="moderate">Moderate</option>
                  <option value="mild">Mild</option>
                  <option value="unassessed">Unassessed</option>
                </select>
                <select
                  value={t1Care}
                  onChange={e => { setT1Care(e.target.value); setT1Page(1); }}
                  aria-label="Filter by Open Targets care status"
                >
                  <option value="all">Care Status: All</option>
                  <option value="no_approved">No approved drug</option>
                  <option value="approved">Approved drug present</option>
                </select>
                <select
                  value={t1Mech}
                  onChange={e => { setT1Mech(e.target.value); setT1Page(1); }}
                  aria-label="Filter by mechanism"
                >
                  <option value="all">Mechanism: All</option>
                  <option value="haploinsufficiency">Haploinsufficiency</option>
                  <option value="loss_of_function">Loss of function</option>
                  <option value="gain_of_function">Gain of function</option>
                  <option value="dominant_negative">Dominant negative</option>
                  <option value="toxic_gain_of_function">Toxic GoF</option>
                  <option value="dosage_gain">Dosage gain</option>
                  <option value="conflicting">Conflicting</option>
                  <option value="unknown">Unknown</option>
                </select>
                <button
                  type="button"
                  className="pr-toggle-chip"
                  aria-pressed={t1UltraRare}
                  onClick={() => { setT1UltraRare(v => !v); setT1Page(1); }}
                >
                  Protected Ultra-Rare
                </button>
                <select
                  value={t1Sort}
                  onChange={e => setT1Sort(e.target.value)}
                  aria-label="Sort unmet need table"
                >
                  <option value="severity">Sort: Severity</option>
                  <option value="clinvar">Sort: ClinVar Submissions</option>
                  <option value="gene">Sort: Gene (A–Z)</option>
                  <option value="disease">Sort: Disease (A–Z)</option>
                </select>
              </div>

              <div className="pr-table-wrap">
                <table className="pr-table">
                  <thead>
                    <tr>
                      <th>Gene &amp; Disease Stratum</th>
                      <th>Mechanism</th>
                      <th>Severity</th>
                      <th>Onset / Window</th>
                      <th>Orphanet Prevalence Range</th>
                      <th>Ultra-Rare Track</th>
                      <th>Open Targets Care</th>
                      <th className="num">ClinVar P/LP*</th>
                    </tr>
                  </thead>
                  <tbody>
                    {t1VisibleRows.map(row => (
                      <tr
                        key={row.stratumId}
                        className={`is-clickable ${urlState.stratum === row.stratumId ? 'is-selected' : ''}`}
                        onClick={() => openStratum(row.stratumId)}
                      >
                        <td>
                          <strong>{row.gene}</strong>{' '}
                          <span className="pr-mono">{row.diseaseId}</span>
                          <div className="pr-note">{row.diseaseName}</div>
                        </td>
                        <td>
                          <span className={`pr-pill ${row.mechanismConflict ? 'is-conflict' : row.molecularMechanism === 'unknown' ? 'is-unknown' : 'is-violet'}`}>
                            {formatMechanismLabel(row.molecularMechanism)}
                          </span>
                          {row.upperTailStatus === 'upper_tail_scrutiny' && (
                            <div style={{ marginTop: 3 }}>
                              <span className="pr-pill is-warn">Upper-Tail Scrutiny</span>
                            </div>
                          )}
                        </td>
                        <td>
                          <span className={`pr-pill ${SEVERITY_META[row.severityKey]?.tone || 'is-unassessed'}`}>
                            {row.severityLabel}
                          </span>
                        </td>
                        <td>{formatOnsetWindow(row.onsetWindow)}</td>
                        <td>{row.epidemiologySummary}</td>
                        <td>
                          {row.protectedUltraRareTrack ? (
                            <span className="pr-pill is-green">Protected</span>
                          ) : (
                            <span className="pr-note">—</span>
                          )}
                        </td>
                        <td>
                          <span className={`pr-pill ${row.hasApprovedDrug ? 'is-green' : 'is-unknown'}`}>
                            {row.hasApprovedDrug ? 'Approved drug' : 'No approved drug'}
                          </span>
                        </td>
                        <td className="num">
                          {row.clinvarPlpVariantSubmissions != null ? row.clinvarPlpVariantSubmissions.toLocaleString() : '—'}
                        </td>
                      </tr>
                    ))}
                    {!t1VisibleRows.length && (
                      <tr>
                        <td colSpan={8}>No disease strata match the current filters.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div className="pr-pagination">
                <span>
                  Showing <strong>{filteredUnmetRows.length ? (t1SafePage - 1) * PAGE_SIZE + 1 : 0}</strong>–<strong>{Math.min(t1SafePage * PAGE_SIZE, filteredUnmetRows.length)}</strong> of <strong>{filteredUnmetRows.length.toLocaleString()}</strong> strata · <em>*ClinVar P/LP = variant submission count, NOT unique patient prevalence.</em>
                </span>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  <button
                    type="button"
                    className="pr-btn is-sm"
                    disabled={t1SafePage <= 1}
                    onClick={() => setT1Page(p => Math.max(1, p - 1))}
                  >
                    Prev
                  </button>
                  <span>Page {t1SafePage} / {t1TotalPages}</span>
                  <button
                    type="button"
                    className="pr-btn is-sm"
                    disabled={t1SafePage >= t1TotalPages}
                    onClick={() => setT1Page(p => Math.min(t1TotalPages, p + 1))}
                  >
                    Next
                  </button>
                </div>
              </div>
            </section>
          </>
        )}

        {/* =================================================================
         * TAB 2: COMPETING THERAPEUTIC CONCEPTS (?view=concepts)
         * ================================================================= */}
        {framework && urlState.view === 'concepts' && (
          <>
            <section className="pr-card" aria-label="Eleven-action periodic table of rare disease therapeutics">
              <div className="pr-card-head">
                <div>
                  <h2>11-Action Periodic Table of Rare Disease Therapeutics (22 Portal Modalities)</h2>
                  <p>
                    Click any action card to prioritize and inspect it in the table below — <strong>all competing modalities always stay visible side-by-side</strong>. Counts reflect reviewed strata only (never fabricated global patient prevalence %).
                  </p>
                </div>
                {urlState.action && (
                  <button type="button" className="pr-btn is-sm" onClick={() => updateUrl({ action: '' })}>
                    Clear Action Focus ({activeActionObj?.label || urlState.action})
                  </button>
                )}
              </div>

              <div className="pr-periodic-grid">
                {periodicTable.map(action => {
                  const isActive = urlState.action === action.actionId;
                  const c = action.counts;
                  return (
                    <button
                      key={action.actionId}
                      type="button"
                      className={`pr-action-card ${isActive ? 'is-active' : ''}`}
                      aria-pressed={isActive}
                      onClick={() => updateUrl({ action: isActive ? '' : action.actionId })}
                    >
                      <div className="pr-action-top">
                        <span className="pr-action-title">{action.label}</span>
                        <span className="pr-pill is-violet">{action.directionLabel}</span>
                      </div>
                      <div className="pr-action-mods">
                        {action.modalityDetails.map(m => (
                          <span key={m.id} className="pr-mod-chip" title={m.id}>
                            {m.label}
                          </span>
                        ))}
                      </div>
                      <div className="pr-action-counts">
                        <span>Sup <strong>{(c.directionSupported ?? 0).toLocaleString()}</strong></span>
                        <span>Con <strong>{(c.directionContradicted ?? 0).toLocaleString()}</strong></span>
                        <span>Cfl <strong>{(c.directionConflict ?? 0).toLocaleString()}</strong></span>
                        <span>Unk <strong>{(c.directionUnknown ?? 0).toLocaleString()}</strong></span>
                        {c.upperTailScrutinyFlagged > 0 && (
                          <span>UT-Flag <strong>{c.upperTailScrutinyFlagged.toLocaleString()}</strong></span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>

              {activeActionObj && (
                <div className="pr-callout is-violet" style={{ marginTop: 12 }}>
                  <strong>Focused Action — {activeActionObj.label}:</strong> {activeActionObj.decidingEvidence}
                  <div className="pr-note" style={{ marginTop: 3 }}>
                    {activeActionObj.counts.patientPercentDisclaimer}
                  </div>
                </div>
              )}
            </section>

            <section className="pr-card" aria-label="Competing therapeutic modalities side-by-side table">
              <div className="pr-card-head">
                <div>
                  <h2>Competing Modalities Side-by-Side ({competingRows.length} Rich Benchmark &amp; Showcase Strata)</h2>
                  <p>
                    Every stratum displays all competing therapeutic options together so single-platform bias is structurally impossible. Click any row to open its full Comparative Dossier Drawer.
                  </p>
                </div>
              </div>

              <div className="pr-trap-strip" role="group" aria-label="Quick benchmark trap filters">
                <span className="pr-note" style={{ fontWeight: 700, marginRight: 4 }}>Benchmark traps:</span>
                {BENCHMARK_TRAP_GENES.map(gene => {
                  const active = t2Query.trim().toUpperCase() === gene;
                  return (
                    <button
                      key={gene}
                      type="button"
                      className={`pr-trap-chip ${active ? 'is-active' : ''}`}
                      onClick={() => setT2Query(active ? '' : gene)}
                    >
                      {gene}
                    </button>
                  );
                })}
              </div>

              <div className="pr-filter-bar">
                <input
                  type="search"
                  placeholder="Filter showcase strata or search any of 6,417 genes (e.g. SYNGAP1, SCN2A, CHD2, NR4A2)…"
                  value={t2Query}
                  onChange={e => setT2Query(e.target.value)}
                  aria-label="Filter competing concept strata"
                />
                <select value={t2Mech} onChange={e => setT2Mech(e.target.value)} aria-label="Filter concepts by mechanism">
                  <option value="all">Mechanism: All</option>
                  <option value="haploinsufficiency">Haploinsufficiency</option>
                  <option value="loss_of_function">Loss of function</option>
                  <option value="gain_of_function">Gain of function</option>
                  <option value="toxic_gain_of_function">Toxic GoF</option>
                  <option value="dosage_gain">Dosage gain</option>
                  <option value="conflicting">Conflicting</option>
                  <option value="unknown">Unknown</option>
                </select>
                <button
                  type="button"
                  className="pr-toggle-chip"
                  aria-pressed={t2UpperTail}
                  onClick={() => setT2UpperTail(v => !v)}
                >
                  Upper-Tail Scrutiny Flagged
                </button>
              </div>

              <div className="pr-table-wrap">
                <table className="pr-table">
                  <thead>
                    <tr>
                      <th>Stratum &amp; Mechanism</th>
                      <th>Upper-Tail &amp; CDS</th>
                      <th>Competing Therapeutic Actions (Side-by-Side · Non-Collapsed)</th>
                      <th>Dossier</th>
                    </tr>
                  </thead>
                  <tbody>
                    {competingRows.map(row => {
                      const s = row.stratum;
                      const ut = formatUpperTailStatus(s.upperTailDosageHazard);
                      const highlightedConcepts = [
                        ...row.summary.supported,
                        ...row.summary.conflict,
                        ...(row.focusedConcept && !['supported', 'conflict'].includes(row.focusedConcept.claims?.direction_dosage?.status)
                          ? [row.focusedConcept]
                          : []),
                        ...row.summary.contradicted.slice(0, 3),
                      ];
                      const uniqueShown = [];
                      const seenIds = new Set();
                      for (const c of highlightedConcepts) {
                        if (!seenIds.has(c.therapeuticAction)) {
                          seenIds.add(c.therapeuticAction);
                          uniqueShown.push(c);
                        }
                      }
                      const unknownCount = row.summary.unknown.length;

                      return (
                        <tr
                          key={s.stratumId}
                          className={`is-clickable ${urlState.stratum === s.stratumId ? 'is-selected' : ''}`}
                          onClick={() => openStratum(s.stratumId)}
                        >
                          <td>
                            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 5 }}>
                              <strong>{s.gene}</strong>
                              <span className="pr-mono">{s.diseaseId}</span>
                              <span className={`pr-pill ${s.mechanismConflict ? 'is-conflict' : 'is-violet'}`}>
                                {formatMechanismLabel(s.molecularMechanism)}
                              </span>
                            </div>
                            <div className="pr-note">
                              {s.diseaseName}
                              {s.subStratumLabel ? ` — ${s.subStratumLabel}` : ''}
                            </div>
                          </td>
                          <td>
                            <span className={`pr-pill ${ut.isFlagged ? 'is-warn' : 'is-unknown'}`}>
                              {ut.isFlagged ? `UT Flag (pTriplo ${ut.collinsPTriplo ?? '—'})` : 'Unflagged'}
                            </span>
                            <div className="pr-note" style={{ marginTop: 3 }}>
                              CDS: {s.rnaFeatures?.cdsLengthBp != null ? `${s.rnaFeatures.cdsLengthBp.toLocaleString()} bp` : '—'}
                            </div>
                          </td>
                          <td>
                            <div className="pr-competing-chips">
                              {uniqueShown.map(c => {
                                const st = formatClaimStatus(c.claims?.direction_dosage?.status);
                                const isFocused = urlState.action === c.therapeuticAction;
                                return (
                                  <span
                                    key={c.therapeuticAction}
                                    className={`pr-concept-chip ${st.tone} ${isFocused ? 'is-focused' : ''}`}
                                    title={`${c.actionLabel} (${c.modalityPlatform}) — Direction/Dosage: ${st.label}`}
                                  >
                                    <span>{st.short}</span>
                                    <span>{c.actionLabel}</span>
                                  </span>
                                );
                              })}
                              {unknownCount > 0 && (
                                <span className="pr-concept-chip">
                                  +{unknownCount} unknown (unassessed)
                                </span>
                              )}
                            </div>
                          </td>
                          <td>
                            <button
                              type="button"
                              className="pr-btn is-sm"
                              onClick={e => {
                                e.stopPropagation();
                                openStratum(s.stratumId);
                              }}
                            >
                              Inspect →
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                    {!competingRows.length && t2GenomeMatches.length > 0 && t2GenomeMatches.map(row => (
                      <tr
                        key={row.stratumId}
                        className="is-clickable"
                        onClick={() => openStratum(row.stratumId)}
                      >
                        <td>
                          <strong>{row.gene}</strong> <span className="pr-mono">{row.diseaseId}</span>
                          <div className="pr-note">{row.diseaseName} (genome-wide shard match)</div>
                        </td>
                        <td>
                          <span className="pr-pill is-info">{formatMechanismLabel(row.molecularMechanism)}</span>
                        </td>
                        <td>
                          <span className="pr-note">
                            Click to lazy-load all 11 competing actions from <code>{row.shardKey}.json</code>
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="pr-btn is-sm"
                            onClick={e => {
                              e.stopPropagation();
                              openStratum(row.stratumId);
                            }}
                          >
                            Load Dossier →
                          </button>
                        </td>
                      </tr>
                    ))}
                    {!competingRows.length && !t2GenomeMatches.length && (
                      <tr>
                        <td colSpan={4}>No matching strata found. Try clearing filters or selecting a benchmark trap chip above.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}

        {/* =================================================================
         * TAB 3: RESEARCH PRIORITIES & TECH-UNLOCK FRONTIER (?view=research)
         * ================================================================= */}
        {framework && urlState.view === 'research' && (
          <>
            {/* VOI Experiment Queue */}
            <section className="pr-card" aria-label="Value of information experiment queue">
              <div className="pr-card-head">
                <div>
                  <h2>Value-of-Information (VOI) Experiment Queue</h2>
                  <p>
                    Missing measurements ranked by exact count of stalled severe / high-burden rare disease strata (without approved drugs) whose therapeutic decision could flip.
                  </p>
                </div>
                <span className="pr-pill is-violet">{researchData.voiQueue.length} Ranked Bottlenecks</span>
              </div>
              <div className="pr-voi-grid">
                {researchData.voiQueue.map((item, idx) => (
                  <article key={item.voiId} className="pr-voi-card">
                    <div className="pr-voi-head">
                      <h3>#{idx + 1} · {item.title}</h3>
                      <span className="pr-pill is-danger">
                        {(item.blockedHighBurdenNoApprovedCareCount ?? 0).toLocaleString()} high-burden
                      </span>
                    </div>
                    <p className="pr-note" style={{ margin: 0 }}>{item.measurement}</p>
                    <div className="pr-note">
                      Total stalled strata: <strong>{(item.blockedAllStrataCount ?? 0).toLocaleString()}</strong> · Example genes:{' '}
                      {(item.exampleHighBurdenGenes || []).slice(0, 6).map((g, i) => (
                        <span key={g}>{i > 0 ? ', ' : ''}<code>{g}</code></span>
                      ))}
                    </div>
                    <div className="pr-voi-flips">
                      <div><strong>If positive:</strong> {item.decisionIfPositive}</div>
                      <div><strong>If negative:</strong> {item.decisionIfNegative}</div>
                      <div><strong>If indeterminate:</strong> {item.decisionIfIndeterminate}</div>
                    </div>
                  </article>
                ))}
              </div>
            </section>

            {/* Technology-Unlock Aggregator Bar Chart */}
            <section className="pr-card" aria-label="Technology unlock frontier bar chart">
              <div className="pr-card-head">
                <div>
                  <h2>Technology-Unlock Frontier Aggregator</h2>
                  <p>
                    Exact severe disease strata (without Open Targets approved drugs) unlocked if each platform capability achieves human clinical proof-of-concept.
                  </p>
                </div>
                <span className="pr-pill is-info">{researchData.techUnlocks.length} Platform Capabilities</span>
              </div>
              <TechUnlockChart techUnlocks={researchData.techUnlocks} />
            </section>

            {/* 14/14 Live Adversarial Falsification Scorecard */}
            <section className="pr-card" aria-label="Adversarial falsification scorecard">
              <div className="pr-card-head">
                <div>
                  <h2>Adversarial Falsification Scorecard ({researchData.scorecard.coreControlsPassed}/{researchData.scorecard.coreControlsTotal} Core Controls Passed)</h2>
                  <p>
                    Every control tests a concrete failure mode (severity drop, TS=0 false safety, cross-disease pooling, LOEUF confusion, missing intact allele). Click any control to inspect its live Comparative Dossier Drawer.
                  </p>
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  <span className="pr-pill is-green">
                    {researchData.scorecard.coreControlsPassed}/{researchData.scorecard.coreControlsTotal} PASS ✓
                  </span>
                  <span className="pr-pill is-violet">
                    Modalities: {researchData.scorecard.modalityAlignment?.frameworkModalityCount}/{researchData.scorecard.modalityAlignment?.jsModalityCount} Exact
                  </span>
                </div>
              </div>

              <div className="pr-controls-grid">
                {(researchData.scorecard.controls || []).map(ctrl => {
                  const targetSid = findControlStratumId(framework, ctrl);
                  return (
                    <button
                      key={ctrl.controlNumber}
                      type="button"
                      className="pr-control-card"
                      onClick={() => targetSid && openStratum(targetSid)}
                    >
                      <div className="pr-control-top">
                        <strong style={{ fontSize: 13 }}>#{ctrl.controlNumber} · {ctrl.control}</strong>
                        <span className="pr-pill is-green">{ctrl.status} ✓</span>
                      </div>
                      <div className="pr-note" style={{ color: '#0f172a', fontWeight: 600 }}>
                        Blocks: {ctrl.failureModeBlocked}
                      </div>
                      <div className="pr-note">{ctrl.scenario}</div>
                      <div className="pr-note" style={{ fontSize: 11 }}>{ctrl.evidence}</div>
                    </button>
                  );
                })}
                {researchData.scorecard.paralogCheck && (
                  <button
                    type="button"
                    className="pr-control-card"
                    onClick={() => {
                      const sid = findControlStratumId(framework, researchData.scorecard.paralogCheck);
                      if (sid) openStratum(sid);
                    }}
                  >
                    <div className="pr-control-top">
                      <strong style={{ fontSize: 13 }}>Paralog Check · {researchData.scorecard.paralogCheck.control}</strong>
                      <span className="pr-pill is-green">{researchData.scorecard.paralogCheck.status} ✓</span>
                    </div>
                    <div className="pr-note" style={{ color: '#0f172a', fontWeight: 600 }}>
                      Verifies paralog target separation (SMN2 splice rescue for biallelic SMN1 deletion)
                    </div>
                    <div className="pr-note">{researchData.scorecard.paralogCheck.scenario}</div>
                    <div className="pr-note" style={{ fontSize: 11 }}>{researchData.scorecard.paralogCheck.evidence}</div>
                  </button>
                )}
              </div>
            </section>

            {/* Stage 4 Honest Retrospective Endpoint Audit */}
            <section className="pr-card" aria-label="Stage 4 honest retrospective endpoint audit">
              <div className="pr-card-head">
                <div>
                  <h2>Stage 4 · Out-of-Sample Retrospective Endpoint Audit (5 Arms · All 85 Direct Observations)</h2>
                  <p>
                    Computed directly against generated strata and concepts without curated-note injection across all 85 direct endpoint observations (benefit, mixed, surrogate, null, unknown, harm), keeping missing disease IDs and adverse-endpoint matches visible.
                  </p>
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  <Link to="/prioritize/census" className="pr-btn is-sm">
                    Rare Disease Census →
                  </Link>
                  <Link to="/benchmark?tab=mechanistic" className="pr-btn is-sm">
                    View 5-Pillar Benchmark →
                  </Link>
                </div>
              </div>

              <AblationBenchmarkChart ablation={researchData.ablation} />

              <div className="pr-callout is-slate" style={{ marginTop: 12 }}>
                <strong>Honest Retrospective Audit Caveat:</strong> {researchData.ablation.honestCaveat}
              </div>
            </section>
          </>
        )}
      </main>

      <ComparativeDossierDrawer
        open={Boolean(urlState.stratum)}
        loading={drawerLoading}
        error={drawerError}
        entry={drawerEntry}
        framework={framework}
        onClose={closeDrawer}
      />

      <CustomFooter />
    </div>
  );
}
