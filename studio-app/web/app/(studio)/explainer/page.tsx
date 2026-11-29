'use client';
// Explainer Shorts (code engine): every short starts from an idea. ChatGPT designs the story, the characters and the
// style for it; the code engine renders it for $0. The library (sets, characters, music, the ChatGPT prompt template)
// is one click away.
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {STATUS_LABEL} from '@/lib/explainer';
import {Empty, ErrorBox} from '@/components/ui';

export default function ExplainerList() {
  const router = useRouter();
  const [rows, setRows] = useState<any[] | null>(null);
  const [idea, setIdea] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { api('/explainer/shorts').then(setRows).catch(e => setError(e.message)); }, []);
  const start = async () => {
    setBusy(true); setError('');
    try { const s = await api('/explainer/shorts', {body: {idea}}); router.push(`/explainer/${s.id}`); }
    catch (e: any) { setError(e.message); setBusy(false); }
  };
  return (
    <>
      <div className="spread"><h1>Explainer Shorts</h1><Link className="btn" href="/explainer/library">Library: sets, characters, music, prompt</Link></div>
      <p className="sub">Type an idea. The dashboard writes the ChatGPT prompt; ChatGPT designs the story, the characters and the style;
        the code engine renders it on the studio's computer for $0.</p>
      <div className="card stack">
        <label className="field"><b>New short: your idea</b>
          <textarea value={idea} onChange={e => setIdea(e.target.value)} placeholder="e.g. people who save vs people who spend" />
        </label>
        <div className="row"><button className="btn primary" disabled={busy || idea.trim().length < 3} onClick={start}>
          {busy ? 'Creating…' : 'Create short and build the ChatGPT prompt'}</button></div>
      </div>
      <ErrorBox error={error} />
      <h2>Shorts</h2>
      {rows === null && !error ? <p className="muted">Loading…</p> : null}
      {rows && !rows.length ? <Empty>No shorts yet. Type an idea above.</Empty> : null}
      {rows && rows.length ? (
        <div className="card table-wrap"><table>
          <thead><tr><th>Short</th><th>Idea</th><th>Status</th><th>Updated</th></tr></thead>
          <tbody>{rows.map(r => (
            <tr key={r.id}><td><Link href={`/explainer/${r.id}`}>{r.title || `Short ${r.id}`}</Link></td>
              <td className="muted small">{r.idea}</td><td><span className="badge">{STATUS_LABEL[r.status] || r.status}</span></td>
              <td className="muted small">{r.updated_at ? new Date(r.updated_at).toLocaleString() : ''}</td></tr>))}
          </tbody></table></div>) : null}
    </>
  );
}
