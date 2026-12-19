'use client';
import {useState} from 'react';
import {useData} from '@/lib/hooks';
import Brand, {brandName} from './Brand';
import SearchOptions from './SearchOptions';
import type {SearchSettings} from '@/lib/recency';

export default function Search({busy, onSearch, settings: chosen, onSettings, initial = ''}: {busy: boolean; initial?: string;
  settings: SearchSettings; onSettings: (change: Partial<SearchSettings>) => void; onSearch: (queries: string[], providers: string[]) => void}) {
  const [query, setQuery] = useState(initial);
  const [off, setOff] = useState<string[]>([]);
  const settings = useData<any>('/settings');
  const providers = settings.data?.providers || [];
  return (
    <form className="card mb-4 space-y-3" onSubmit={e => { e.preventDefault(); onSearch(query.split(',').map(q => q.trim()).filter(Boolean), providers.filter((p: any) => p.configured && !off.includes(p.key)).map((p: any) => p.key)); }}>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input className="input" value={query} onChange={e => setQuery(e.target.value)} placeholder="What should the footage show?" aria-label="Search words" />
        <button className="btn btn-primary shrink-0" disabled={busy}>{busy ? 'Searching…' : 'Search (free)'}</button>
      </div>
      <SearchOptions value={chosen} onChange={onSettings} />
      <div className="flex flex-wrap gap-2 text-sm">
        {providers.map((p: any) => (
          <label key={p.key} className={`flex cursor-pointer items-center min-h-11 gap-2 rounded-full border border-line px-3.5 md:min-h-9 ${p.configured ? '' : 'opacity-50'}`} title={p.note}>
            <input type="checkbox" disabled={!p.configured} checked={p.configured && !off.includes(p.key)} onChange={() => setOff(off.includes(p.key) ? off.filter(k => k !== p.key) : [...off, p.key])} />
            <Brand name={p.key} size={16} />{brandName(p.key)}{!p.configured && ' (not set up)'}
          </label>
        ))}
      </div>
    </form>
  );
}
