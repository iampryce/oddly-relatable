'use client';
// The references of one "From video" shot list: a name, Character or Set, and your own picture. The shot cards show them
// in the order the shot names them. Archive only; a replaced picture stays stored.
import Link from 'next/link';
import {useParams, useSearchParams} from 'next/navigation';
import {useEffect, useRef, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {Crumbs, FileSlot} from '@/components/FromVideo';
import {Project, Ref, projectHref} from '@/lib/fromVideo';

export default function FromVideoReferences() {
  const {id} = useParams<{id: string}>();
  const asked = useSearchParams().get('name') || '';
  const {data: p, error, reload} = useApi<Project>(`/from-video/projects/${id}`);
  const archived = useApi<Ref[]>(`/from-video/projects/${id}/refs?archived=true`);
  const act = useAction(async () => { await reload(); await archived.reload(); });
  const [name, setName] = useState(asked);
  const [kind, setKind] = useState<'character' | 'set'>('character');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const nameRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (!file) { setPreview(''); return; } const u = URL.createObjectURL(file); setPreview(u); return () => URL.revokeObjectURL(u); }, [file]);
  if (!p) return <><Crumbs /><ErrorBox error={error} />{!error ? <p className="muted">Loading…</p> : null}</>;

  const add = () => act.run('add', async () => {
    if (!file) return;
    await uploadFile(`/from-video/projects/${p.id}/refs`, file, {name: name.trim(), kind, file: file.name});
    setName(''); setFile(null);
  });
  const replace = (r: Ref) => (f: File) => act.run(`r${r.id}`, () => uploadFile(`/from-video/projects/${p.id}/refs/${r.id}/picture`, f, {file: f.name}));
  const refAction = (r: Ref, what: string) => act.run(`a${r.id}`, () => api(`/from-video/projects/${p.id}/refs/${r.id}/${what}`, {method: 'POST'}));
  const pickName = (n: string) => { setName(n); nameRef.current?.focus(); };

  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>References</h1>
    <p className="sub">Pictures of the characters and sets your shots name. Use your own pictures only, never frames from someone else&apos;s video.</p>
    <ErrorBox error={act.error} />
    <div className="stack">
      {p.missing_references?.length ? <div className="card small stack">
        <b>Named in the shots, no picture yet</b>
        <div className="row">{p.missing_references.map(m => <button key={m} className="btn sm" onClick={() => pickName(m)}>Add {m}</button>)}</div>
      </div> : null}

      <section className="card stack" aria-label="Add a reference">
        <h2 style={{margin: 0}}>Add a reference</h2>
        <label className="field" style={{margin: 0}}><b>Name</b> <span className="small muted">the same name the shots use</span>
          <input ref={nameRef} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Kay" style={{width: '100%'}} /></label>
        <div className="seg" role="radiogroup" aria-label="Character or set">
          {(['character', 'set'] as const).map(k => <button key={k} role="radio" aria-checked={kind === k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>
            {k === 'character' ? 'Character' : 'Set'}</button>)}
        </div>
        <FileSlot kind="image" busy={act.busy === 'add'} onFile={f => setFile(f)} emptyText="Add the picture"
          file={file ? {name: file.name, size: file.size, type: file.type, added_at: null, url: preview} : null} />
        <div><button className="btn primary" disabled={!name.trim() || !file || !!act.busy} onClick={add}>{act.busy === 'add' ? 'Adding…' : 'Add the reference · Free'}</button></div>
      </section>

      {p.references?.length ? <section className="card stack" aria-label="Your references">
        <h2 style={{margin: 0}}>Your references <span className="small muted" style={{fontWeight: 400}}>in upload order</span></h2>
        <div className="grid" style={{gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 12}}>
          {p.references.map(r => <div key={r.id} className="stack small" style={{border: '1px solid var(--line)', borderRadius: 8, padding: 8}}>
            <div className="spread"><b>{r.name}</b><span className="badge">{r.kind === 'set' ? 'Set' : 'Character'}</span></div>
            <FileSlot kind="image" file={r.picture} busy={act.busy === `r${r.id}`} onFile={replace(r)} emptyText="Add the picture" />
            <span className="row">{r.picture ? <a className="btn sm" href={r.picture.url} target="_blank" rel="noreferrer">Open</a> : null}
              <button className="btn sm" disabled={!!act.busy} onClick={() => { if (confirm(`Archive ${r.name}? Nothing is deleted.`)) refAction(r, 'archive'); }}>Archive</button></span>
          </div>)}
        </div>
      </section> : null}

      {archived.data?.length ? <details className="card small"><summary>Archived references ({archived.data.length})</summary>
        <div className="stack" style={{marginTop: 10}}>{archived.data.map(r => <div key={r.id} className="spread"><span>{r.name}</span>
          <button className="btn sm" onClick={() => refAction(r, 'unarchive')}>Unarchive</button></div>)}</div></details> : null}

      <div><Link className="btn" href={projectHref(p.id)}>Back to the shot list</Link></div>
    </div>
  </>;
}
