'use client';
// Archive (docs/UX-STANDARD.md, menu: Home, Library, Archive, Settings): archived items, hidden from Home and never deleted.
// So far it holds the Voiced Skit "From video" shot lists.
import Link from 'next/link';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {Project, progressText, projectHref} from '@/lib/fromVideo';

export default function ArchivePage() {
  const {data, error, reload} = useApi<Project[]>('/from-video/projects?archived=true');
  const act = useAction(reload);
  return <>
    <h1 style={{margin: 0}}>Archive</h1>
    <p className="sub">Archived items are hidden from Home. Nothing here is deleted; Unarchive brings an item back.</p>
    <ErrorBox error={error || act.error} />
    <section className="stack" aria-label="Archived shot lists">
      <h2 style={{margin: 0}}>Shot lists <span className="small muted" style={{fontWeight: 400}}>Voiced Skit · From video</span></h2>
      {!data ? <p className="muted">Loading…</p> : !data.length ? <div className="card empty">Nothing archived.</div>
        : <div className="card home-list">{data.map(p => (
          <div className="home-row" key={p.id}>
            <div className="home-row-text"><div className="home-row-title">{p.title}</div>
              <div className="home-row-meta muted">{progressText(p.counts)}</div></div>
            <span className="row"><Link className="btn sm" href={projectHref(p.id)}>Open</Link>
              <button className="btn primary sm" disabled={!!act.busy} onClick={() => act.run(`u${p.id}`, () => api(`/from-video/projects/${p.id}/unarchive`, {method: 'POST'}))}>Unarchive</button></span>
          </div>))}</div>}
    </section>
  </>;
}
