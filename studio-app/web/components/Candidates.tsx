'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {clock} from '@/lib/format';
import {Badge, Empty, Problem, Thumb} from './ui';
import Upload from './Upload';

function Card({c, reload}: {c: any; reload: () => void}) {
  const [open, setOpen] = useState(false);
  const [checked, setChecked] = useState(false);
  const [evidence, setEvidence] = useState('');
  const [grantedBy, setGrantedBy] = useState('');
  const [request, setRequest] = useState('');
  const action = useAction(reload);
  const allowed = c.rights.status === 'allowed';
  const permitted = !!c.permission?.confirmed_by;
  const pending = !!c.permission?.evidence && !permitted;
  const usable = allowed || permitted;
  return (
    <div className={`card ${c.status === 'rejected' ? 'opacity-40' : ''}`}>
      {open && c.preview_url
        ? <video src={c.preview_url} poster={c.thumbnail_url} controls autoPlay className="mb-3 aspect-video w-full rounded-lg bg-black" />
        : <button className="mb-3 block w-full cursor-pointer" onClick={() => setOpen(true)} disabled={!c.preview_url} aria-label="Preview"><Thumb src={c.thumbnail_url} className="aspect-video" /></button>}
      <p className="font-medium leading-snug">{c.title}</p>
      <p className="mb-2 text-xs text-muted">{c.provider.replace('_', ' ')} · {c.creator || 'creator not named'} · {clock(c.duration)}{c.height ? ` · ${c.height}p` : ''} · score {c.score}</p>
      <div className="mb-2 flex flex-wrap gap-1"><Badge value={c.rights.status} /><Badge value="muted" label={c.rights.license} />{c.status !== 'found' && <Badge value={c.status} />}</div>
      <p className="mb-2 text-sm text-muted">{c.reason}</p>
      {[...c.rights.restrictions, ...c.rights.warnings].map((w: string) => <p key={w} className="text-xs text-accent/80">• {w}</p>)}
      <p className="my-2 text-sm"><a className="link" href={c.source_url} target="_blank" rel="noreferrer">Open source page ↗</a></p>
      <Problem error={action.error} />
      {c.status === 'found' && (
        <div className="space-y-2 border-t border-line pt-3">
          {pending && <div className="rounded-lg border border-accent/40 bg-accent/10 p-3 text-xs">
            <p className="font-medium text-accent">{c.permission.recorded_by} recorded a permission. Check it before confirming.</p>
            <p className="mt-1">From {c.permission.granted_by}: {c.permission.evidence}</p>
            <button className="btn mt-2" disabled={!!action.busy} onClick={() => action.run('confirm', () => api(`/candidates/${c.id}/permission/confirm`, {method: 'POST'}))}>This is true: confirm permission</button>
          </div>}
          {c.downloads && !usable && !pending && <div className="space-y-2">
            <input className="input" value={grantedBy} onChange={e => setGrantedBy(e.target.value)} placeholder="Who agreed" aria-label="Who agreed" />
            <textarea className="input" rows={3} value={evidence} onChange={e => setEvidence(e.target.value)} placeholder="How and when they agreed, and on what conditions" aria-label="Permission evidence" />
            <button className="btn" disabled={grantedBy.trim().length < 2 || evidence.trim().length < 30 || !!action.busy}
              onClick={() => action.run('perm', () => api(`/candidates/${c.id}/permission`, {body: {granted_by: grantedBy, evidence}}))}>Record written permission</button>
          </div>}
          {c.downloads && usable && <>
            <label className="flex gap-2 text-xs"><input type="checkbox" checked={checked} onChange={e => setChecked(e.target.checked)} />
              I opened the source page. {allowed ? 'The uploader appears to hold the rights to license this.' : 'The creator has given me this permission.'}</label>
            <button className="btn btn-primary w-full" disabled={!checked || !!action.busy}
              onClick={() => action.run('approve', () => api(`/candidates/${c.id}/approve`, {body: {checked_source: checked}}))}>Approve and download</button>
          </>}
          {!c.downloads && <><p className="text-xs text-muted">This source does not allow downloading. Ask the creator for the file, then import it here.</p><Upload candidate={c} onDone={reload} /></>}
          <div className="flex gap-2">
            {(!allowed || !c.downloads) && <button className="btn" onClick={() => action.run('ask', async () => setRequest((await api(`/candidates/${c.id}/permission-request`)).text))}>Draft permission request</button>}
            <button className="btn btn-danger" onClick={() => action.run('reject', () => api(`/candidates/${c.id}/reject`, {method: 'POST'}))}>Reject</button>
          </div>
          {request && <textarea className="input" rows={8} readOnly value={request} onFocus={e => e.target.select()} />}
        </div>
      )}
    </div>
  );
}

export default function Candidates({items, reload}: {items: any[]; reload: () => void}) {
  if (!items.length) return <Empty title="No candidates yet">Search above. If nothing fits, try other words, add a source in Settings, or import a creator&apos;s file.</Empty>;
  return <div className="grid-cards">{items.map(c => <Card key={c.id} c={c} reload={reload} />)}</div>;
}
