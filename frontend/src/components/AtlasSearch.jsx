/* eslint-disable react/prop-types */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Select } from 'antd';
import { matches, phenotypeHref } from '../lib/atlasComparison';
import '../styles/comparison.css';

export default function AtlasSearch({catalogue}) {
  const navigate = useNavigate();
  const [text, set] = useState('');
  if (catalogue.error) return <p role="alert">Phenotype catalogue unavailable. Reload to retry.</p>;
  const options = matches(catalogue.items || [], text).slice(0, 50);
  return <Select showSearch aria-label="Search phenotypes" size="large" className="atlas-search"
    placeholder="Search by phenotype or HPO ID" loading={!catalogue.items}
    filterOption={false} onSearch={set} value={null}
    onChange={id => { set(''); navigate(phenotypeHref(id)); }}
    options={options.map(({id,label}) => ({value:id,label:label+' · '+id}))}
    notFoundContent={catalogue.items ? 'No active clinical term found' : 'Loading phenotypes…'} />;
}
