/* eslint-disable react/prop-types */
import { Link, useLocation } from 'react-router-dom';
import { Radio } from 'antd';
import { sources } from '../lib/atlasComparison';
import { biologicalContext, buildExplorerHref } from '../lib/evidenceNavigation';
import CellAtlasInfo from './info/CellAtlasInfo';
import CellAtlasSelectionInfo from './info/CellAtlasSelectionInfo';
import '../styles/comparison.css';

export default function ExplorerSidebar({atlas, onChange, atlasRef, children}) {
  const {pathname, search} = useLocation();
  const params = biologicalContext(search);
  params.set('atlas', atlas);
  const selection = new URLSearchParams(search).get('jump');
  if (selection) params.set(pathname === '/phenotype' ? 'hpo' : 'cell', selection);
  function destination(kind) {
    const key = kind === 'phenotype' ? 'hpo' : 'cell';
    return buildExplorerHref(kind, params.get(key), params) || '/' + kind + '?' + new URLSearchParams([...params, ['db_type', atlas]]);
  }
  return <aside className="portal-sidebar" aria-label="Search and filters">
    <nav className="explorer-modes" aria-label="Explore by">
      <Link aria-current={pathname === '/phenotype' ? 'page' : undefined} to={destination('phenotype')}>Phenotype</Link>
      <Link aria-current={pathname === '/celltype' ? 'page' : undefined} to={destination('celltype')}>Cell type</Link>
    </nav>
    <details className="explorer-filters" open={!selection || !window.matchMedia('(max-width: 1050px)').matches}>
      <summary>Search and change atlas</summary>
      <div ref={atlasRef} className="mb-4">
        <h2 className="font-semibold mb-2">Cell atlases <CellAtlasInfo /></h2>
        <Radio.Group className="portal-atlas-options" buttonStyle="solid" value={atlas} onChange={onChange}>
          {sources.map(source => <Radio.Button className="portal-atlas-option" key={source} value={source}>
            <CellAtlasSelectionInfo atlasName={source} />
          </Radio.Button>)}
        </Radio.Group>
      </div>
      {children}
    </details>
  </aside>;
}
