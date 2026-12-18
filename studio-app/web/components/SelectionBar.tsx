'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {Problem} from './ui';

/** The ticked clips, kept in view while the owner goes on looking, and downloaded together. */
export default function SelectionBar({items, remove, reload}: {items: any[]; remove: (id?: number) => void; reload: () => unknown}) {
  const [confirmed, setConfirmed] = useState('');     // the set of clips the box was ticked for
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!items.length) return null;
  const set = items.map(c => c.id).join();
  const download = async () => {
    setBusy(true); setError('');
    const failed: string[] = [];
    for (const c of items) {
      try { await api(`/candidates/${c.id}/approve`, {body: {checked_source: true}}); remove(c.id); }
      catch (e: any) { failed.push(`${c.title}: ${e.message}`); }
    }
    await reload();
    setError(failed.join(' · ')); setBusy(false);
  };
  return (
    <div className="card sticky bottom-3 z-20 mt-3 border-accent/60 shadow-lg" role="region" aria-label="Selected clips">
      <div className="mb-2 flex items-center justify-between gap-3">
        <p className="font-semibold">{items.length} selected</p>
        <button type="button" className="link tap text-sm" onClick={() => remove()} disabled={busy}>Clear</button>
      </div>
      <ul className="mb-2 max-h-32 overflow-y-auto text-sm">
        {items.map(c => <li key={c.id} className="flex items-center gap-3 py-0.5">
          <span className="min-w-0 flex-1 truncate">{c.title}</span>
          <a className="link tap shrink-0" href={c.source_url} target="_blank" rel="noreferrer">Original page ↗</a>
          <button type="button" className="tap shrink-0 text-muted hover:text-bad" aria-label={`Remove ${c.title}`} onClick={() => remove(c.id)} disabled={busy}>✕</button>
        </li>)}
      </ul>
      <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={confirmed === set} onChange={e => setConfirmed(e.target.checked ? set : '')} />
        I checked the original page of each. Each uploader seems to own the video, or the creator gave me permission.</label>
      <button type="button" className="btn btn-primary w-full sm:w-auto" disabled={confirmed !== set || busy} onClick={download}>
        {busy ? 'Adding…' : `Download ${items.length} clip${items.length > 1 ? 's' : ''}`}</button>
      <Problem error={error} />
    </div>
  );
}
