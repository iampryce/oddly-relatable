'use client';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {clock, when} from '@/lib/format';
import {Badge, Problem} from './ui';

export default function Asset({a, reload, projectId}: {a: any; reload: () => void; projectId?: number}) {
  const action = useAction(reload);
  const v = a.analysis?.vision;
  const r = a.rights;
  return (
    <div className="card">
      {a.kind === 'footage'
        ? <video src={a.url} poster={a.thumbnail} controls preload="none" className="mb-3 aspect-video w-full rounded-lg bg-black" />
        : <audio src={a.url} controls preload="none" className="mb-3 w-full" />}
      <p className="font-medium leading-snug">#{a.id} {a.title}</p>
      <p className="mb-2 text-xs text-muted">{a.kind} · {clock(a.duration)}{a.width ? ` · ${a.width}×${a.height}` : ''}</p>
      {r && <details className="mb-2 text-sm">
        <summary className="cursor-pointer"><Badge value={r.status} /> {a.origin === 'original' ? 'Made by you' : r.license_name}</summary>
        <dl className="mt-2 space-y-1 text-xs text-muted">
          <p>Creator: {r.creator || '—'}</p>
          {r.source_url && <p><a className="link" href={r.source_url} target="_blank" rel="noreferrer">Original source ↗</a></p>}
          <p>Commercial use: {r.commercial_use ? 'yes' : 'no'} · Editing: {r.modification ? 'yes' : 'no'}{r.share_alike ? ' · share-alike' : ''}</p>
          {r.attribution && <p>Credit: {r.attribution}</p>}{r.restrictions && <p>{r.restrictions}</p>}{r.evidence && <p>Evidence: {r.evidence}</p>}
          <p>Recorded by {r.confirmed_by}, {when(r.created_at)}</p>
        </dl>
      </details>}
      {v && <details className="mb-2 text-sm"><summary className="cursor-pointer">What Claude saw</summary>
        <p className="mt-2">{v.summary}</p>
        {v.moments.map((m: any, i: number) => <p key={i} className="text-xs text-muted">{clock(m.start)}–{clock(m.end)} {m.visible}</p>)}
        {!!v.not_established.length && <p className="mt-2 text-xs text-accent">Not established: {v.not_established.join('; ')}</p>}
        {!!v.concerns.length && <p className="text-xs text-bad">Check: {v.concerns.join('; ')}</p>}
      </details>}
      <Problem error={action.error} />
      <div className="flex flex-wrap gap-2">
        {a.kind === 'footage' && !v && <button className="btn" disabled={!!action.busy} onClick={() => action.run('an', () => api(`/assets/${a.id}/analyze${projectId ? `?project_id=${projectId}` : ''}`, {method: 'POST'}))}>Measure shots and speech</button>}
        {r && r.status !== 'revoked' && <button className="btn btn-danger" onClick={() => { const reason = prompt('Why are the rights withdrawn?'); if (reason) action.run('rev', () => api(`/assets/${a.id}/revoke`, {body: {reason}})); }}>Withdraw rights</button>}
      </div>
    </div>
  );
}
