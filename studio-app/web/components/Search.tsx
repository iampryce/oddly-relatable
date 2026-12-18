'use client';
import {useState} from 'react';
import {useData} from '@/lib/hooks';

export default function Search({busy, onSearch, initial = ''}: {busy: boolean; initial?: string; onSearch: (queries: string[], providers: string[]) => void}) {
  const [query, setQuery] = useState(initial);
  const [off, setOff] = useState<string[]>([]);
  const settings = useData<any>('/settings');
  const providers = settings.data?.providers || [];
  return (
    <form className="card mb-4 space-y-3" onSubmit={e => { e.preventDefault(); onSearch(query.split(',').map(q => q.trim()).filter(Boolean), providers.filter((p: any) => p.configured && !off.includes(p.key)).map((p: any) => p.key)); }}>
      <div className="flex gap-2">
        <input className="input" value={query} onChange={e => setQuery(e.target.value)} placeholder="Short keywords, separated by commas: elderly man help, neighbours rescue" aria-label="Search words" />
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Searching…' : 'Search (free)'}</button>
      </div>
      <div className="flex flex-wrap gap-3 text-xs">
        {providers.map((p: any) => (
          <label key={p.key} className={`flex items-center gap-1.5 ${p.configured ? '' : 'text-muted'}`} title={p.note}>
            <input type="checkbox" disabled={!p.configured} checked={p.configured && !off.includes(p.key)} onChange={() => setOff(off.includes(p.key) ? off.filter(k => k !== p.key) : [...off, p.key])} />
            {p.name}{!p.configured && ' (awaiting key)'}
          </label>
        ))}
      </div>
    </form>
  );
}
