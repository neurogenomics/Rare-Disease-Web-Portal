import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import CustomHeader from '../components/utilities/Header.jsx';
import CustomFooter from '../components/utilities/Footer.jsx';
import '../styles/portal-home.css';

const pillars = [
  ['01', 'Discover', 'Query 5,285 HPO genes across single-cell atlases, ClinVar variant classes, MANE CDS cargo budgets and ClinGen dosage gates.', '/discover'],
  ['02', 'Benchmark', 'Inspect status-blind therapeutic enrichment and prospective temporal/GenCC/burden VUS prior validation against matched nulls.', '/benchmark'],
  ['03', 'Evidence', 'Trace reviewed interventions, trial endpoints, ClinVar alleles and 22 modality requirement ledgers with missing evidence kept visible.', '/evidence'],
  ['04', 'Biological Explorers', 'Explore signed phenotype–cell associations, exact atlas cell profiles and gene specificity across DescartesHuman and HCL.', '/phenotype'],
];
export default function PortalHome(){
  useEffect(()=>{document.title='Rare Disease Celltyping Portal · Home';},[]);
  return <div className="rd-home">
    <CustomHeader activePageKey="home" />
    <main>
      <section className="rd-hero"><div className="rd-kicker">Rare Disease Celltyping &amp; Evidence Workbench</div>
        <h1>From phenotype and cell type to therapeutic evidence</h1>
        <p>Connect rare-disease phenotypes, genes, variants and single-cell atlas associations to genome-wide discovery queries, status-blind empirical benchmarks, and clinical interventions. See what each connection establishes, where it breaks, and what remains unknown.</p>
        <div className="rd-actions">
          <Link className="rd-primary" to="/discover">Genome-wide discovery <span>↗</span></Link>
          <Link to="/benchmark">Therapy &amp; VUS benchmark →</Link>
          <Link to="/evidence">Curated evidence workbench →</Link>
          <Link to="/phenotype">Phenotype explorer →</Link>
        </div>
      </section>
      <section className="rd-chain" aria-label="Core workbench pillars">{pillars.map(([n,title,description,url])=><Link key={n} to={url}><span className="rd-step">{n}</span><h2>{title}<span>↗</span></h2><p>{description}</p></Link>)}</section>
      <section className="rd-questions"><div className="rd-question-intro"><div className="rd-kicker">Example evidence questions</div><h2>Clinical benefit is one part of the mechanism</h2><p>An effective treatment may act in a predicted cell, replace a missing protein from another tissue, or compensate through a different pathway. The workbench separates discovery hypotheses, empirical validation and clinical outcomes.</p></div>
        <div className="rd-example-list">
          <Link to="/discover?hpo=HP%3A0001250&atlas=DescartesHuman&cell=Excitatory_neurons&modality=aav-addition&vclass=plof"><span>Genome-wide discovery</span><h3>Which seizure genes fit single-AAV replacement in excitatory neurons?</h3><p>5,285 HPO genes · MANE CDS cargo gate · ClinGen dosage safety</p><b>Run discovery query →</b></Link>
          <Link to="/benchmark?tab=vus-prior"><span>Prospective validation</span><h3>Do predicted cell types enrich for unseen post-freeze disease genes and VUS proxies?</h3><p>Temporal HPO hold-out · GenCC dose-response &amp; negative control · Expression-unbiased burden cohorts</p><b>Inspect validation results →</b></Link>
          <Link to="/evidence?therapy=patisiran-attr"><span>Indirect action</span><h3>Can liver-directed RNA lowering improve neuropathy?</h3><p>Patisiran · TTR · peripheral nerve phenotype</p><b>Inspect the chain →</b></Link>
        </div>
      </section>
      <section className="rd-tools" aria-label="Additional explorers and methods">
        <Link to="/celltype"><h3>Cell-type explorer ↗</h3><p>Inspect exact atlas cell profiles and every signed HPO phenotype association (q &lt; 0.05) across both atlases.</p></Link>
        <Link to="/gene"><h3>Gene explorer ↗</h3><p>Inspect cell-type expression specificity across DescartesHuman and HumanCellLandscape alongside HPO links.</p></Link>
        <Link to="/variants"><h3>Variants, in context ↗</h3><p>ClinVar assertions, reference coordinates, canonical exons and explicit limits on phenotype attribution.</p></Link>
        <Link to="/evidence?tab=methods"><h3>Methods &amp; coverage ↗</h3><p>Inspect source dates, review coverage and the difference between association and causal rescue.</p></Link>
      </section>
    </main>
      <section className="rd-home-notice" aria-label="Research scope"><p>Research evidence exploration. Rankings describe evidence and compatibility requirements, not individual treatment recommendations.</p><nav aria-label="More about the portal"><Link to="/about">About</Link><Link to="/publications">Publications</Link><Link to="/severity">Phenotype severity</Link><a href="https://github.com/neurogenomics/Rare-Disease-Web-Portal" target="_blank" rel="noreferrer">Source code ↗</a></nav></section>
    <CustomFooter />
  </div>;
}
