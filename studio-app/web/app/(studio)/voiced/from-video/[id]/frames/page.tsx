'use client';
// Frames (M4d of docs/production-dashboard-plan.md): named master pictures ("FRAME_01 Wide office") that shots share as
// their start picture. A draft can be renamed and its picture replaced; "Approve this frame" (the owner's click) locks it,
// and a locked frame never changes. Free: nothing here calls anything outside the studio.
import Link from 'next/link';
import {useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, FileSlot, Text} from '@/components/FromVideo';
import {Frame, approveFrameButton, frameStatus, replaceNote, usedByText} from '@/lib/frames';
import {pad2, shotHref} from '@/lib/fromVideo';

type Frames = {frames: Frame[]; shots: {number: number; line: string; frame_id: number | null}[]};

export default function FromVideoFrames() {
  const {p, error, reload} = useProject();
  const list = useApi<Frames>(p ? `/from-video/projects/${p.id}/frames` : null);
  const act = useAction();
  const [name, setName] = useState('');
  const [shot, setShot] = useState('');
  const [rename, setRename] = useState<{id: number; name: string} | null>(null);
  if (!p || !list.data) return <><Crumbs /><ErrorBox error={error || list.error} /><p className="muted">Loading…</p></>;
  const base = `/from-video/projects/${p.id}/frames`;
  const done = async () => { await list.reload(); await reload(); };
  const create = () => act.run('new', async () => {
    await api(base, {body: {name, shot: shot ? Number(shot) : null}}); setName(''); setShot(''); await done();
  });
  const frames = list.data.frames;

  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>Frames</h1>
    <p className="sub">A frame is one master picture that several shots start from. Approve it when it is right: an approved frame is locked and never changes.</p>
    <ErrorBox error={act.error} />
    <div className="stack">
      {frames.map(f => {
        const st = frameStatus(f), ap = approveFrameButton(f), note = replaceNote(f);
        return <section key={f.id} className="card stack" aria-label={f.full_label} id={`frame-${f.number}`}>
          <div className="spread"><h2 style={{margin: 0}}>{f.label} <span style={{fontWeight: 400}}>{f.name}</span></h2>
            <span className={`ep-status ${st.tone}`}>{st.text}</span></div>
          <div className="small">{usedByText(f.used_by)}{f.used_by.length ? <>: {f.used_by.map((n, i) =>
            <span key={n}>{i ? ' · ' : ' '}<Link href={shotHref(p.id, n)}>shot {pad2(n)}</Link></span>)}</> : null}</div>
          {f.locked ? (f.picture ? <img src={f.picture.url} alt={f.full_label} style={{maxWidth: '100%', maxHeight: 420, borderRadius: 8, alignSelf: 'start'}} /> : null)
            : <FileSlot kind="image" file={f.picture} busy={act.busy === `pic${f.id}`}
                onFile={file => act.run(`pic${f.id}`, async () => { await uploadFile(`${base}/${f.id}/picture`, file, {name: file.name}); await done(); })}
                emptyText={f.used_by.length ? 'Add the picture for this frame' : 'Link a shot first, then add the picture'} />}
          {note ? <p className="small muted" style={{margin: 0}}>{note}</p> : null}
          {f.prompt ? <div className="stack"><div className="spread"><b>Image prompt <span className="small muted" style={{fontWeight: 400}}>
            from shot {pad2(f.prompt.shot ?? 0)}, version {f.prompt.number}</span></b><CopyButton text={f.prompt.text} label="Copy the frame's prompt" /></div>
            <Text text={f.prompt.text} /></div> : <p className="small muted" style={{margin: 0}}>No prompt kept with this frame. Shots linked to it copy their own image prompt.</p>}
          <div className="row">
            {ap.enabled || !f.locked ? <button className={`btn${ap.enabled ? ' primary' : ''}`} disabled={!ap.enabled || !!act.busy}
              onClick={() => { if (confirm(`Approve ${f.full_label}? It is locked for good: its name and picture never change.`))
                act.run(`ok${f.id}`, async () => { await api(`${base}/${f.id}/approve`, {method: 'POST'}); await done(); }); }}>
              {act.busy === `ok${f.id}` ? 'Approving…' : ap.label}</button> : <span className="small">{ap.label}{f.locked_at ? ` · ${new Date(f.locked_at).toLocaleString()}` : ''}</span>}
            {!f.locked && rename?.id !== f.id ? <button className="btn sm" onClick={() => setRename({id: f.id, name: f.name})}>Rename</button> : null}
            {!f.locked && !f.used_by.length ? <button className="btn sm" disabled={!!act.busy}
              onClick={() => act.run(`ar${f.id}`, async () => { await api(`${base}/${f.id}/archive`, {method: 'POST'}); await done(); })}>Archive</button> : null}
          </div>
          {rename?.id === f.id ? <div className="row"><input value={rename.name} onChange={e => setRename({id: f.id, name: e.target.value})} aria-label="Frame name" />
            <button className="btn sm primary" disabled={!rename.name.trim() || !!act.busy}
              onClick={() => act.run(`rn${f.id}`, async () => { await api(`${base}/${f.id}`, {method: 'PUT', body: {name: rename.name}}); setRename(null); await done(); })}>Save</button>
            <button className="btn sm" onClick={() => setRename(null)}>Cancel</button></div> : null}
        </section>;
      })}
      {!frames.length ? <div className="card small muted">No frames yet. Adding a picture on a shot makes its frame; or make one here and link shots to it.</div> : null}
      <section className="card stack" aria-label="New frame">
        <h2 style={{margin: 0}}>New frame</h2>
        <label className="field" style={{margin: 0}}><span className="small">Name</span>
          <input value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Wide office" style={{width: '100%'}} /></label>
        <label className="field" style={{margin: 0}}><span className="small">Made with the image prompt of (optional; that shot is linked to it)</span>
          <select value={shot} onChange={e => setShot(e.target.value)}><option value="">no shot</option>
            {list.data.shots.map(s => <option key={s.number} value={s.number}>Shot {pad2(s.number)}{s.line ? `: ${s.line.slice(0, 40)}` : ''}</option>)}</select></label>
        <div><button className="btn" disabled={!name.trim() || !!act.busy} onClick={create}>{act.busy === 'new' ? 'Making…' : 'Make the frame · Free'}</button></div>
      </section>
    </div>
  </>;
}
