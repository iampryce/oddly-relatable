'use client';
// One Explainer Short: the idea, then the pose-sheet renderer (one path: copy the prompt, paste the answer, cast, music, preview, approve).
// The older story-review / cast / stills / render steps are no longer shown; their data stays on the short, nothing is deleted.
import Link from 'next/link';
import {useParams, useSearchParams} from 'next/navigation';
import {useCallback, useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {STATUS_LABEL, Short, fmtSeconds} from '@/lib/explainer';
import {ErrorBox} from '@/components/ui';
import {KitStory} from '@/components/KitStory';

export default function ExplainerShortPage() {
  const {id} = useParams<{id: string}>();
  const from = useSearchParams().get('from');
  const [s, setS] = useState<Short | null>(null);
  const [error, setError] = useState('');
  const [idea, setIdea] = useState('');
  const load = useCallback(async () => { const v = await api<Short>(`/explainer/shorts/${id}`); setS(v); return v; }, [id]);
  useEffect(() => { load().then(v => setIdea(v.idea)).catch(e => setError(e.message)); }, [load]);
  if (!s) return <>
    <div className="spread"><h1>Explainer short</h1><Link href="/explainer" className="btn sm">All shorts</Link></div>
    <ErrorBox error={error} />{error ? <p className="muted">This short could not be opened. Go back to the list and open it again, or start a new one.</p> : <p className="muted">Loading…</p>}</>;
  return <>
    <div className="spread"><h1>{s.title}</h1><Link href="/explainer" className="btn sm">All shorts</Link></div>
    <p className="sub"><span className="badge">{STATUS_LABEL[s.status] || s.status}</span>{s.seconds ? <> · {fmtSeconds(s.seconds)}</> : null}</p>
    <ErrorBox error={error} />
    <div className="stack">
      <section className="card stack" id="step-idea">
        <label className="field"><b>Idea</b><textarea value={idea} onChange={e => setIdea(e.target.value)} /></label>
        <div className="row"><button className="btn sm" disabled={idea === s.idea}
          onClick={() => api(`/explainer/shorts/${id}/idea`, {method: 'PUT', body: {idea}}).then(load).catch(e => setError(e.message))}>Save the idea</button></div>
      </section>
      <section className="card stack" id="step-kit"><KitStory idea={idea || s.idea} intake={from} shortId={id} channel={s.channel} onApproved={() => load().catch(() => {})} /></section>
    </div>
  </>;
}
