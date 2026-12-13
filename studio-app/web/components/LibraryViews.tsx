'use client';
// The shared library (M4a of docs/production-dashboard-plan.md): Library › Characters, Sets and Acting bible, and one page per
// character or set with every version. A locked version is shown read-only (the server and the database refuse any change);
// "Make a new version" starts a draft copied from the newest version. Locking and approving happen only on the owner's click.
// Texts are stored and copied exactly as given. Free: no paid call.
import Link from 'next/link';
import {useRef, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {Empty, ErrorBox} from '@/components/ui';
import {CopyButton, FileSlot, Text} from '@/components/FromVideo';
import {projectHref, refsHref, voiceText} from '@/lib/fromVideo';
import {BibleVersion, Item, LIB, Version, bibleHref, fieldLabel, itemHref, libraryHref, lockProblem, sourceText, textFields,
  usedByText, versionLabel} from '@/lib/library';

type LibVoice = {id: string; label: string; gender: string; description: string};

export function LibraryTabs({on}: {on: 'character' | 'set' | 'bible'}) {
  const tabs: [typeof on, string, string][] = [['character', 'Characters', LIB], ['set', 'Sets', `${LIB}/sets`], ['bible', 'Acting bible', bibleHref]];
  return <>
    <div className="spread"><h1 style={{margin: 0}}>Library</h1>
      <span className="row small"><span className="muted">Voiced Skit</span><Link className="btn sm" href="/explainer/library">Explainer library</Link></span></div>
    <p className="sub">Shared by every project. A locked version never changes; each project uses the version it chose.</p>
    <nav className="tabs" aria-label="Library">{tabs.map(([k, l, h]) => <Link key={k} href={h} className={on === k ? 'on' : ''}
      aria-current={on === k ? 'page' : undefined}>{l}</Link>)}</nav>
  </>;
}

// ---------------------------------------------------------------- the list of characters or sets
export function ItemList({kind}: {kind: 'character' | 'set'}) {
  const items = useApi<Item[]>(`/from-video/library/items?kind=${kind}`);
  const archived = useApi<Item[]>(`/from-video/library/items?kind=${kind}&archived=true`);
  const act = useAction(async () => { await items.reload(); await archived.reload(); });
  const [name, setName] = useState('');
  const add = () => act.run('add', async () => { await api('/from-video/library/items', {body: {name: name.trim(), kind}}); setName(''); });
  const word = kind === 'set' ? 'set' : 'character';
  return <div className="stack">
    <ErrorBox error={items.error || act.error} />
    {items.data && !items.data.length ? <Empty>No {word}s yet. Add one here, or paste a Step 1 answer in a project&apos;s chat.</Empty> : null}
    {items.data?.length ? <div className="char-grid">{items.data.map(i => <Link key={i.gid} href={itemHref(i.gid)} className="card stack lib-tile">
      {i.picture ? <img src={i.picture.url} alt={i.name} className="char-picture" /> : <div className="lib-nopic muted small">No picture yet</div>}
      <div className="spread"><b>{i.name}</b>{i.newest_locked ? <span className="badge good">🔒 v{i.newest_locked}</span> : <span className="badge warn">Draft</span>}</div>
      <div className="small muted">{i.gid} · {i.versions} version{i.versions === 1 ? '' : 's'}{i.drafts.length ? ` · draft${i.drafts.length === 1 ? '' : 's'} ${i.drafts.map(n => `v${n}`).join(', ')}` : ''}</div>
      <div className="small">{usedByText(i.used_by)}</div>
    </Link>)}</div> : null}
    <section className="card stack" aria-label={`Add a ${word}`}>
      <h2 style={{margin: 0}}>Add a {word}</h2>
      <label className="field" style={{margin: 0}}><b>Name</b>
        <input value={name} onChange={e => setName(e.target.value)} placeholder={kind === 'set' ? 'e.g. Flat living room' : 'e.g. Kay'} style={{width: '100%'}} /></label>
      <div><button className="btn primary" disabled={!name.trim() || !!act.busy} onClick={add}>{act.busy ? 'Adding…' : 'Add · Free'}</button></div>
      <span className="small muted">It starts as draft version 1. Add its picture and texts on its page, then lock it.</span>
    </section>
    {archived.data?.length ? <details className="card small"><summary>{archived.data.length} archived</summary>
      <div className="stack" style={{marginTop: 8}}>{archived.data.map(i => <div key={i.gid} className="spread"><span>{i.name} <span className="muted">({i.gid})</span></span>
        <button className="btn sm" disabled={!!act.busy} onClick={() => act.run(`un${i.gid}`, () => api(`/from-video/library/items/${i.gid}/unarchive`, {method: 'POST'}))}>Unarchive</button></div>)}</div>
    </details> : null}
  </div>;
}

// ---------------------------------------------------------------- one character or set, every version
export function ItemPage({gid}: {gid: string}) {
  const it = useApi<Item>(`/from-video/library/items/${gid}`);
  const voices = useApi<LibVoice[]>('/from-video/voice-library');
  const act = useAction(it.reload);
  if (!it.data) return <><ErrorBox error={it.error} />{!it.error ? <p className="muted">Loading…</p> : null}</>;
  const i = it.data;
  const vs = i.all || [];
  const post = (path: string) => act.run(path, () => api(`/from-video/library/${path}`, {method: 'POST'}));
  return <div className="stack">
    <div className="small"><Link href={libraryHref(i.kind)}>Library › {i.kind === 'set' ? 'Sets' : 'Characters'}</Link></div>
    <div className="spread"><h1 style={{margin: 0}}>{i.name} <span className="muted" style={{fontWeight: 400, fontSize: 16}}>{i.gid}</span></h1>
      <span className="row">
        <button className="btn sm" disabled={!!act.busy} onClick={() => post(`items/${i.gid}/new-version`)}>Make a new version</button>
        {!i.archived ? <button className="btn sm" disabled={!!act.busy || !!i.used_by.length}
          title={i.used_by.length ? 'A project uses it: archive it in the project first' : ''}
          onClick={() => { if (confirm(`Archive ${i.name}? Nothing is deleted.`)) post(`items/${i.gid}/archive`); }}>Archive</button> : <span className="badge">Archived</span>}
      </span></div>
    <p className="sub">{i.kind === 'set' ? 'Set' : 'Character'} · {i.versions} version{i.versions === 1 ? '' : 's'} · {usedByText(i.used_by)}</p>
    <ErrorBox error={act.error} />
    {i.used_by.length ? <div className="card small stack"><b>Projects using it</b>
      {i.used_by.map(u => <div key={u.ref_id}><Link href={projectHref(u.project_id)}>{u.title || 'Untitled'}</Link> uses version {u.version}
        {' · '}<Link href={refsHref(u.project_id)}>its Characters</Link></div>)}</div> : null}
    {vs.map((v, n) => <VersionCard key={v.id} item={i} v={v} open={n === 0} voices={voices.data || []} onChange={act.run} busy={act.busy} />)}
  </div>;
}

function VersionCard({item, v, open, voices, onChange, busy}: {item: Item; v: Version; open: boolean; voices: LibVoice[];
    onChange: (label: string, fn: () => Promise<unknown>) => Promise<boolean>; busy: string}) {
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [angleLabel, setAngleLabel] = useState('');
  const voicePick = useRef<HTMLInputElement>(null);
  const base = `/from-video/library/versions/${v.id}`;
  const fields = textFields(item.kind);
  const edited = Object.keys(draft).filter(k => draft[k] !== (v as any)[k]);
  const problem = lockProblem(item.kind, item.name, {...v, ...draft});
  const save = () => onChange(`t${v.id}`, async () => { await api(`${base}/texts`, {method: 'PUT', body: Object.fromEntries(edited.map(k => [k, draft[k]]))}); setDraft({}); });
  return <details className={`card stack lib-version${v.locked ? ' locked' : ''}`} open={open} aria-label={versionLabel(v)}>
    <summary className="spread"><b>{versionLabel(v)}</b>
      <span className="small muted">{v.created_at ? new Date(v.created_at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'}) : ''} · {sourceText(v.source)}
        {v.locked_at ? ` · locked ${new Date(v.locked_at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'})}` : ''}</span></summary>
    <div className="lib-version-body">
      <div className="stack">
        {v.locked ? (v.picture ? <img src={v.picture.url} alt={`${item.name}, version ${v.number}`} className="char-picture" /> : <div className="lib-nopic muted small">No picture</div>)
          : <FileSlot kind="image" file={v.picture} busy={busy === `p${v.id}`} emptyText={item.kind === 'set' ? 'Add the picture of the set' : 'Add the full-body picture'}
              onFile={f => onChange(`p${v.id}`, () => uploadFile(`${base}/picture`, f, {file: f.name}))} />}
        <div className="small"><b>Angle pictures</b></div>
        {v.angles.length ? <div className="lib-angles">{v.angles.map(a => <figure key={a.id} className="lib-angle">
          {a.picture ? <img src={a.picture.url} alt={`${item.name} ${a.label}`} /> : null}
          <figcaption className="small">{a.label}{!v.locked ? <button className="btn sm" style={{marginLeft: 6}} disabled={!!busy}
            onClick={() => onChange(`a${a.id}`, () => api(`/from-video/library/angles/${a.id}/archive`, {method: 'POST'}))}>Archive</button> : null}</figcaption>
        </figure>)}</div> : <span className="small muted">None yet.</span>}
        {!v.locked ? <div className="row small">
          <input value={angleLabel} onChange={e => setAngleLabel(e.target.value)} placeholder="front, three-quarter, side, back…" aria-label="Angle name" />
          <label className={`btn sm${!angleLabel.trim() ? ' disabled' : ''}`}>Add an angle picture · Free
            <input type="file" hidden accept="image/png,image/jpeg,image/webp" disabled={!angleLabel.trim()}
              onChange={e => { const f = e.target.files?.[0]; if (f) onChange(`ang${v.id}`, async () => { await uploadFile(`${base}/angles`, f, {label: angleLabel.trim(), file: f.name}); setAngleLabel(''); }); e.target.value = ''; }} /></label>
        </div> : null}
      </div>
      <div className="stack">
        {fields.map(k => {
          const val = draft[k] ?? (v as any)[k] ?? '';
          return <div key={k} className="stack" style={{gap: 4}}>
            <div className="spread small"><b>{fieldLabel(item.kind, k)}</b><CopyButton text={(v as any)[k] || ''} label="Copy" /></div>
            {v.locked ? <Text text={(v as any)[k] || ''} /> : <textarea className={k === 'sheet_prompt' ? 'mono' : ''} rows={k === 'sheet_prompt' || k === 'set_notes' ? 4 : 2}
              value={val} onChange={e => setDraft(d => ({...d, [k]: e.target.value}))} style={{width: '100%'}} aria-label={fieldLabel(item.kind, k)} />}
          </div>;
        })}
        {!v.locked && edited.length ? <div className="row"><button className="btn sm primary" disabled={!!busy} onClick={save}>Save · Free</button>
          <button className="btn sm" onClick={() => setDraft({})}>Cancel</button></div> : null}
        {v.edits ? <span className="small muted">{v.edits} earlier edit{v.edits === 1 ? '' : 's'} kept in this draft&apos;s history.</span> : null}
        {item.kind === 'character' ? <div className="stack small" style={{gap: 6}}>
          <b>Voice</b><div>{voiceText(v.voice)}</div>
          {v.voice?.source === 'upload' ? <audio src={v.voice.url} controls preload="none" style={{width: '100%'}} /> : null}
          {!v.locked ? <div className="row">
            <button className="btn sm" disabled={!!busy} onClick={() => voicePick.current?.click()}>Upload your recording · Free</button>
            {voices.length ? <select aria-label="Voice library" value={v.voice?.source === 'library' ? v.voice.id : ''} disabled={!!busy}
              onChange={e => { const id = e.target.value; if (id) onChange(`v${v.id}`, () => api(`${base}/voice-library`, {method: 'PUT', body: {id}})); }}>
              <option value="">Pick from the voice library…</option>{voices.map(x => <option key={x.id} value={x.id}>{x.label}</option>)}</select> : null}
            <input ref={voicePick} type="file" hidden accept="audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/x-m4a,audio/ogg,audio/flac"
              onChange={e => { const f = e.target.files?.[0]; if (f) onChange(`v${v.id}`, () => uploadFile(`${base}/voice`, f, {file: f.name})); e.target.value = ''; }} />
          </div> : null}
        </div> : null}
        {v.locked ? <p className="small muted" style={{margin: 0}}>🔒 Locked: this version never changes. To change {item.name}, press Make a new version.</p>
          : <div className="stack" style={{gap: 4}}>
            <div><button className="btn sm primary" disabled={!!problem || !!busy || !!edited.length}
              onClick={() => onChange(`l${v.id}`, () => api(`${base}/lock`, {method: 'POST'}))}>Lock this version · Free</button></div>
            {problem || edited.length ? <span className="small muted">To lock: {edited.length ? 'save your changes first.' : problem}</span> : null}
          </div>}
      </div>
    </div>
  </details>;
}

// ---------------------------------------------------------------- the shared acting bible
export function BiblePage() {
  const b = useApi<BibleVersion[]>('/from-video/library/acting-bible');
  const act = useAction(b.reload);
  const [text, setText] = useState('');
  const save = () => act.run('save', async () => { await api('/from-video/library/acting-bible', {body: {text}}); setText(''); });
  const list = b.data || [];
  return <div className="stack">
    <ErrorBox error={b.error || act.error} />
    <section className="card stack" aria-label="Paste a new version">
      <h2 style={{margin: 0}}>Paste a new version</h2>
      <p className="small muted" style={{margin: 0}}>Saved exactly as pasted, as version {list.length + 1}. Old versions never change. Projects keep the
        version they use until you press Use on their Style and rules page. Rules for one project only belong in that project&apos;s Rules box.</p>
      <textarea className="mono" rows={8} value={text} onChange={e => setText(e.target.value)} style={{width: '100%'}} aria-label="Acting bible"
        placeholder="Paste the whole acting bible" />
      <div><button className="btn primary" disabled={!text.trim() || !!act.busy} onClick={save}>{act.busy === 'save' ? 'Saving…' : 'Save as a new version · Free'}</button></div>
    </section>
    {b.data && !list.length ? <Empty>No acting bible yet.</Empty> : null}
    {/* newest version first, and open */}
    {[...list].reverse().map((v, n) => <details key={v.id} className="card stack" open={n === 0}>
      <summary className="spread"><b>Version {v.number}</b>
        <span className="row small">{v.approved_at ? <span className="badge good">Approved {new Date(v.approved_at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'})}</span>
          : <span className="badge warn">Not approved</span>}
          <span className="muted">{v.used_by.length ? `used by ${v.used_by.map(u => u.title || 'Untitled').join(', ')}` : 'not used by a project'}</span></span></summary>
      <div className="stack" style={{marginTop: 8}}>
        <div className="row"><CopyButton text={v.text} label="Copy" />
          {!v.approved_at ? <button className="btn sm primary" disabled={!!act.busy}
            onClick={() => { if (confirm(`Approve acting bible version ${v.number}? Projects can then choose it.`)) act.run(`ap${v.id}`, () => api(`/from-video/library/acting-bible/${v.id}/approve`, {method: 'POST'})); }}>
            Approve this version</button> : null}</div>
        <Text text={v.text} />
      </div>
    </details>)}
  </div>;
}
