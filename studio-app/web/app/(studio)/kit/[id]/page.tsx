'use client';
// One kit video: the player, one status and one button. A preview is small and quick (about a minute) and free.
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useCallback, useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {FORMAT_LABEL, type KitRender, beatLines, previewsOf, progressOf, statusOf} from '@/lib/kit';

export default function KitProjectPage() {
  const {id} = useParams<{id: string}>();
  const [p, setP] = useState<any>(null);
  const [loadError, setLoadError] = useState('');
  const [format, setFormat] = useState('landscape');
  const {busy, error, run} = useAction();
  const load = useCallback(() => api(`/kit/projects/${id}`).then(v => { setP(v); setLoadError(''); }).catch(e => setLoadError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);
  const working = !!p?.renders.some((r: KitRender) => r.status === 'queued' || r.status === 'running');
  useEffect(() => { if (!working) return; const t = setInterval(load, 2500); return () => clearInterval(t); }, [working, load]);
  if (!p) return <div className="stack"><div className="spread"><h1>Kit studio</h1><Link href="/kit" className="btn sm">All kit videos</Link></div>
    <ErrorBox error={loadError} />{loadError ? <p className="muted">Go back to the list and open the video again.</p> : <p className="muted">Loading…</p>}</div>;
  const status = statusOf(p.renders, p.version, format);
  const mine = previewsOf(p.renders, p.version, format);
  const latest = mine[0];
  const shown = mine.find(r => r.url);                    // the newest finished one stays on screen while the next is made
  const progress = latest && status.tone === 'busy' ? progressOf(latest) : null;
  const make = () => run('preview', async () => { await api(`/kit/projects/${id}/render`, {body: {kind: 'preview', formats: [format]}}); await load(); });
  return (
    <div className="stack" style={{maxWidth: 900, margin: '0 auto'}}>
      <div className="spread"><h1>{p.title}</h1><Link href="/kit" className="btn sm">All kit videos</Link></div>
      <p className="sub"><span className={`ep-status ${status.tone === 'ready' ? 'good' : status.tone === 'you' ? 'warn' : status.tone}`}>{status.text}</span> · {p.seconds + 2} s</p>
      <div className="card stack">
        <div role="radiogroup" aria-label="Shape" className="row">
          {p.formats.map((f: string) => <button key={f} type="button" role="radio" aria-checked={format === f} className={`btn sm${format === f ? ' primary' : ''}`}
            style={{borderRadius: 999}} onClick={() => setFormat(f)}>{FORMAT_LABEL[f] || f}</button>)}
        </div>
        <div style={{background: '#18141f', borderRadius: 8, display: 'grid', placeItems: 'center', aspectRatio: format === 'shorts' ? '9 / 16' : '16 / 9',
          maxHeight: '70vh', width: format === 'shorts' ? 'min(100%, 39vh)' : '100%', margin: '12px auto 0', overflow: 'hidden'}}>
          {shown ? <video key={shown.id} src={shown.url} controls playsInline preload="metadata" style={{width: '100%', height: '100%'}} />
            : <span className="small" style={{color: '#bbb', padding: 16, textAlign: 'center'}}>{progress ? progress.text : 'No preview yet'}</span>}
        </div>
        {progress ? <div aria-live="polite"><div className="progress"><div style={{width: `${Math.round(progress.done * 100)}%`}} /></div>
          <p className="small muted" style={{margin: '6px 0 0'}}>{progress.text}. A preview usually takes about a minute; you can leave this page.</p></div> : null}
        {latest?.status === 'failed' ? <p className="bad" style={{margin: 0}}>The preview did not finish. Press “Try again”; if it fails twice, send the Details below.</p> : null}
        <div className="row"><button className="btn primary" disabled={!!busy || status.tone === 'busy'} onClick={make}>{status.button}{status.tone === 'busy' ? '' : ' · Free'}</button>
          {shown ? <span className="small muted">Preview picture: small and 12 frames a second. The finished video is full size.</span> : null}</div>
        <ErrorBox error={error || loadError} />
      </div>
      <details className="card"><summary><b>What happens in it</b> <span className="muted small">{p.beats} parts</span></summary>
        <div className="stack small" style={{marginTop: 10}}>{beatLines(p.story).map(b => <div key={b.beat}>
          <b>{b.from}–{b.to} s</b>{b.panels.map(x => <div key={x.label}><span className="muted">{x.label}:</span> {x.does}</div>)}</div>)}</div>
      </details>
      <details className="card"><summary className="muted small">Details</summary>
        <div className="small muted mono" style={{marginTop: 8, wordBreak: 'break-word'}}>story version {p.version}
          {p.renders.map((r: KitRender) => <div key={r.id}>{r.kind} {r.format} v{r.version}: {r.status}{r.build_seconds ? ` in ${Math.round(r.build_seconds)} s` : ''}{r.error ? ` — ${r.error}` : ''}</div>)}</div>
      </details>
    </div>
  );
}
