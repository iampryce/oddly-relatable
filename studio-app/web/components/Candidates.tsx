'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {clock} from '@/lib/format';
import Brand, {brandName} from './Brand';
import {Badge, Empty, Problem, Thumb} from './ui';
import Upload from './Upload';
import {selectable} from '@/lib/picking';
import {dateText, popularityText} from '@/lib/recency';

export type Picking = {ids: number[]; toggle: (id: number) => void};

function Card({c, reload, picks}: {c: any; reload: () => void; picks?: Picking}) {
  const [open, setOpen] = useState(false);
  const [checked, setChecked] = useState(false);
  const [picking, setPicking] = useState(false);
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
      {c.provider === 'dailymotion'     // its player refuses to be shown here, so the picture opens their page
        ? <a className="mb-3 block" href={c.source_url} target="_blank" rel="noreferrer" aria-label="Watch on Dailymotion"><Thumb src={c.thumbnail_url} className="aspect-video" /></a>
        : open && c.provider === 'youtube' && c.preview_url
        ? <iframe src={c.preview_url} title={c.title} allow="encrypted-media; picture-in-picture" allowFullScreen referrerPolicy="strict-origin-when-cross-origin" className="mb-3 aspect-video w-full rounded-lg bg-black" />
        : open && c.preview_url
        ? <video src={c.preview_url} poster={c.thumbnail_url} controls autoPlay className="mb-3 aspect-video w-full rounded-lg bg-black" />
        : <button className="mb-3 block w-full cursor-pointer" onClick={() => setOpen(true)} disabled={!c.preview_url} aria-label="Preview"><Thumb src={c.thumbnail_url} className="aspect-video" /></button>}
      {['youtube', 'dailymotion'].includes(c.provider) || !c.preview_url ? <p className="mb-2 text-sm">
        {!c.preview_url && c.provider !== 'dailymotion' && <span className="text-muted">It cannot be played here. </span>}
        <a className="link tap" href={c.source_url} target="_blank" rel="noreferrer">Watch on {brandName(c.provider)} ↗</a></p> : null}
      <p className="font-semibold leading-snug">{c.title.replace(/\.(webm|ogv|mp4|mov)$/i, '')}</p>
      <p className="mb-3 mt-1 flex items-center gap-2 text-sm text-muted"><Brand name={c.provider} size={15} />{brandName(c.provider)} · {c.source_type} · {clock(c.duration)}</p>
      <p className="-mt-2 mb-3 text-sm text-muted">{dateText(c)}<br />{popularityText(c.popularity)}</p>
      <div className="mb-3">
        {permitted ? <Badge value="permission" label="Permission confirmed" />
          : allowed ? <Badge value="allowed" label="Free to use" />
          : c.rights.status === 'prohibited' ? <Badge value="prohibited" label="Licence forbids this use" />
          : <Badge value="permission_required" label="Ask the creator first" />}
        {c.status !== 'found' && <span className="ml-2"><Badge value={c.status} /></span>}
      </div>
      {c.acquisition?.blocked && <div className="mb-3 rounded-lg border border-line bg-panel2 p-3 text-sm">
        <p><span className="font-semibold">Why it is blocked: </span>{c.acquisition.why}</p>
        <p className="mt-1"><span className="font-semibold">To use it: </span>{c.acquisition.to_resolve}</p>
      </div>}
      {['pexels', 'pixabay', 'coverr'].includes(c.provider) && <p className="mb-3 text-sm text-muted">Stock footage: illustration only, not evidence of a real event.</p>}
      <details className="mb-3 text-sm">
        <summary className="min-h-11 cursor-pointer py-2.5 text-muted md:min-h-8 md:py-1">Details</summary>
        <p className="mt-2 text-muted">By {c.creator || 'an unnamed creator'} · {c.rights.license}{c.height ? ` · ${c.height}p` : ''}</p>
        <p className="mt-1 text-muted">{c.reason}</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-muted">{[...c.rights.restrictions, ...c.rights.warnings].map((w: string) => <li key={w}>{w}</li>)}</ul>
      </details>
      <Problem error={action.error} />
      {c.status === 'found' && (
        <div className="space-y-3">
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
          {picks && selectable(c) && <button type="button" aria-pressed={picks.ids.includes(c.id)}
            className={`btn w-full ${picks.ids.includes(c.id) ? 'btn-primary' : ''}`} onClick={() => picks.toggle(c.id)}>
            {picks.ids.includes(c.id) ? '✓ Selected' : 'Select'}</button>}
          {!picks && c.downloads && usable && !picking && <button className="btn btn-primary w-full" onClick={() => setPicking(true)}>Use this clip</button>}
          {!picks && c.downloads && usable && picking && <>
            <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={checked} onChange={e => setChecked(e.target.checked)} />
              I checked the original page. {allowed ? 'The uploader seems to own this video.' : 'The creator has given me permission.'}</label>
            <button className="btn btn-primary w-full" disabled={!checked || !!action.busy}
              onClick={() => action.run('approve', () => api(`/candidates/${c.id}/approve`, {body: {checked_source: checked}}))}>Yes, download it</button>
          </>}
          {!c.downloads && <Upload candidate={c} onDone={reload} />}
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <a className="link tap" href={c.source_url} target="_blank" rel="noreferrer">Original page ↗</a>
            {(!allowed || !c.downloads) && <button className="link tap text-accent" onClick={() => action.run('ask', async () => setRequest((await api(`/candidates/${c.id}/permission-request`)).text))}>Ask permission</button>}
            <button className="tap text-muted hover:text-bad" onClick={() => action.run('reject', () => api(`/candidates/${c.id}/reject`, {method: 'POST'}))}>Not this one</button>
          </div>
          {request && <textarea className="input" rows={8} readOnly value={request} onFocus={e => e.target.select()} />}
        </div>
      )}
    </div>
  );
}

export default function Candidates({items, reload, picks}: {items: any[]; reload: () => void; picks?: Picking}) {
  if (!items.length) return <Empty title="No candidates yet">Search above. If nothing fits, try other words, add a source in Settings, or import a creator&apos;s file.</Empty>;
  return (
    <>
      <p className="sub mb-3">Before using a clip, open its original page: licence labels are set by uploaders, and they do not cover the privacy of people shown.</p>
      {items.some(c => c.provider === 'coverr') && <p className="sub mb-3"><a className="link" href="https://coverr.co/?utm_source=barnaby_studio&utm_medium=referral" target="_blank" rel="noreferrer">Videos by Coverr</a></p>}
      <div className="grid-cards items-start">{items.map(c => <Card key={c.id} c={c} reload={reload} picks={picks} />)}</div>
    </>
  );
}
