'use client';
// Archived (docs/UX-STANDARD-v2.md: Flow's "Trash" is called Archived; nothing is deleted). The archived shots and references
// of one shot list, each with Unarchive.
import Link from 'next/link';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {ErrorBox, Empty} from '@/components/ui';
import {Crumbs} from '@/components/FromVideo';
import {useProject} from '@/components/ProjectFrame';
import {pad2, projectHref} from '@/lib/fromVideo';

export default function FromVideoArchived() {
  const {p, error, reload, reloadArchived, archivedRefs} = useProject();
  const act = useAction(async () => { await reload(); await reloadArchived(); });
  if (!p) return <><Crumbs /><ErrorBox error={error} />{!error ? <p className="muted">Loading…</p> : null}</>;
  const shots = p.archived_shots || [];
  const post = (path: string) => act.run(path, () => api(`/from-video/projects/${p.id}/${path}`, {method: 'POST'}));
  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>Archived</h1>
    <p className="sub">Hidden from the shot list, never deleted. Unarchive brings an item back as it was.</p>
    <ErrorBox error={act.error} />
    {!shots.length && !archivedRefs.length ? <div className="card"><Empty>Nothing is archived in this shot list.</Empty></div> : null}
    <div className="stack">
      {shots.length ? <section className="card" style={{padding: 0}} aria-label="Archived shots">
        <div className="home-row"><b>Shots</b></div>
        <div className="home-list">{shots.map(a => <div className="home-row" key={a.number}>
          <div className="home-row-text"><div className="home-row-title">Shot {pad2(a.number)}</div>
            {a.line ? <div className="small muted">{a.line.slice(0, 110)}{a.line.length > 110 ? '…' : ''}</div> : null}</div>
          <button className="btn sm" disabled={!!act.busy} onClick={() => post(`shots/${a.number}/unarchive`)}>Unarchive</button></div>)}</div>
      </section> : null}
      {archivedRefs.length ? <section className="card" style={{padding: 0}} aria-label="Archived references">
        <div className="home-row"><b>References</b></div>
        <div className="home-list">{archivedRefs.map(r => <div className="home-row" key={r.id}>
          {r.picture ? <img src={r.picture.url} alt="" style={{width: 44, height: 44, objectFit: 'cover', borderRadius: 6, flex: 'none'}} /> : null}
          <div className="home-row-text"><div className="home-row-title">{r.name}</div>
            <div className="small muted">{r.kind === 'set' ? 'Set' : 'Character'}</div></div>
          <button className="btn sm" disabled={!!act.busy} onClick={() => post(`refs/${r.id}/unarchive`)}>Unarchive</button></div>)}</div>
      </section> : null}
      <div><Link className="btn" href={projectHref(p.id)}>Back to the shot list</Link></div>
    </div>
  </>;
}
