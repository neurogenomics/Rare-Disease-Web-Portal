import { useEffect, useState } from 'react';

const pending = new Map();
export function requestJson(path) {
  if (!pending.has(path)) pending.set(path, fetch(path).then(res => {
    if (!res.ok) throw new Error('Missing snapshot');
    return res.json();
  }).catch(error => { pending.delete(path); throw error; }));
  return pending.get(path);
}

export function useCatalogue() {
  const [data, set] = useState({});
  useEffect(() => {
    let active = true;
    requestJson('/data/evidence/atlasSearch.json').then(result => {
      if (active) set(result);
    }).catch(() => { if (active) set({error: true}); });
    return () => { active = false; };
  }, []);
  return data;
}
