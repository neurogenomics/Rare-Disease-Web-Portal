/* eslint-disable react/prop-types */
import { Link, useLocation } from 'react-router-dom';
import '../../styles/prioritizeSubnav.css';

const SUBNAV_ITEMS = [
  {
    to: '/prioritize',
    label: 'Priority Atlas',
    shortDesc: '6-claim orthogonal',
    match: pathname => pathname === '/prioritize' || pathname === '/prioritize/',
  },
  {
    to: '/prioritize/census',
    label: 'Genome-Wide Census',
    shortDesc: '48 routes · all sources',
    match: pathname => pathname.startsWith('/prioritize/census'),
  },
  {
    to: '/prioritize/mechanisms',
    label: 'Mechanism Groups',
    shortDesc: 'Allele & dosage',
    match: pathname => pathname.startsWith('/prioritize/mechanisms'),
  },
  {
    to: '/prioritize/opportunities',
    label: 'UK DRI Neurodegeneration',
    shortDesc: 'Shortlist & myeloid',
    match: pathname => pathname.startsWith('/prioritize/opportunities'),
  },
];

export default function PrioritizeSubnav() {
  const { pathname } = useLocation();

  return (
    <nav className="pz-subnav" aria-label="Prioritisation workspace navigation">
      <div className="pz-subnav-track">
        {SUBNAV_ITEMS.map(item => {
          const active = item.match(pathname);
          return (
            <Link
              key={item.to}
              to={item.to}
              className={`pz-subnav-pill${active ? ' is-active' : ''}`}
              aria-current={active ? 'page' : undefined}
            >
              <span className="pz-subnav-label">{item.label}</span>
              <span className="pz-subnav-meta">{item.shortDesc}</span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
