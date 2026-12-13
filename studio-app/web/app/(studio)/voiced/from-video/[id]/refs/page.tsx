'use client';
// Characters (milestone 3 of docs/dashboard-flow-style-plan.md; this page was "References"). Each character is made once: a
// full-body picture, what identifies it (headwear, torso colour, accessories) and an optional voice (your own recording, or
// one from the voice library in Settings). Then it is locked (M4a: a locked library version never changes; "Make a new version" starts a draft). Sets have a picture
// only. The style lock is one editable text shared by every project. The studio never changes ChatGPT's prompts: the locks
// are copied separately (Copy the character sheet). Archive only; a replaced picture or voice stays stored.
import Link from 'next/link';
import {useSearchParams} from 'next/navigation';
import {Fragment, useEffect, useRef, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, FileSlot, Text} from '@/components/FromVideo';
import {Ref, Texts, archivedHref, characterSheet, lockProblem, projectHref, rulesHref, styleLockFor, voiceText} from '@/lib/fromVideo';
import {Item, LIB, itemHref, refLibraryText} from '@/lib/library';

type LibVoice = {id: string; label: string; gender: string; description: string};

export default function FromVideoCharacters() {
  const asked = useSearchParams().get('name') || '';
  const {p, error, reload, reloadArchived, archivedRefs} = useProject();
  const lock = useApi<{text: string}>('/from-video/style-lock');
  const texts = useApi<Texts>(p ? `/from-video/projects/${p.id}/texts` : null);
  const library = useApi<LibVoice[]>('/from-video/voice-library');
  const shared = useApi<Item[]>('/from-video/library/items');
  const act = useAction(async () => { await reload(); await reloadArchived(); });
  const [name, setName] = useState(asked);
  const [kind, setKind] = useState<'character' | 'set'>('character');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const nameRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (!file) { setPreview(''); return; } const u = URL.createObjectURL(file); setPreview(u); return () => URL.revokeObjectURL(u); }, [file]);
  if (!p) return <><Crumbs /><ErrorBox error={error} />{!error ? <p className="muted">Loading…</p> : null}</>;

  const refs = p.references || [];
  const own = (texts.data?.style_lock?.text || '').trim() !== '';
  const sheet = characterSheet(styleLockFor(texts.data, lock.data?.text || ''), refs);
  const have = new Set(refs.map(r => r.name.toLowerCase()));
  const missing = (p.missing_references || []).filter(m => !have.has(m.toLowerCase()));
  const add = () => act.run('add', async () => {
    if (!file) return;
    await uploadFile(`/from-video/projects/${p.id}/refs`, file, {name: name.trim(), kind, file: file.name});
    setName(''); setFile(null);
  });
  const pickName = (n: string) => { setName(n); nameRef.current?.focus(); };
  const inProject = new Set(refs.map(r => r.library?.gid).filter(Boolean));
  const fromLibrary = (shared.data || []).filter(i => !inProject.has(i.gid));
  const typedMatch = fromLibrary.filter(i => i.name.trim().toLowerCase() === name.trim().toLowerCase() && name.trim());
  const addFromLibrary = (gid: string) => act.run(`lib${gid}`, async () => { await api(`/from-video/projects/${p.id}/refs/library`, {body: {gid}}); await shared.reload(); });

  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>Characters</h1>
    <p className="sub">Make each character once: a full-body picture, what identifies it, and a voice. Then lock it. Characters and sets
      live in the shared <Link href={LIB}>Library</Link>: a locked version never changes, and this project uses the version shown on its card.
      Use your own pictures only, never frames from someone else&apos;s video.</p>
    <ErrorBox error={act.error} />
    <div className="stack">
      <StyleLock text={lock.data?.text ?? null} onSaved={lock.reload} />
      {own ? <p className="small muted" style={{margin: 0}}>This project has its own style lock on <Link href={rulesHref(p.id)}>Style and rules</Link>;
        the character sheet uses that one.</p> : null}

      {sheet ? <div className="card spread small"><span>Give ChatGPT the style lock and the locked characters once per shot list,
        with their pictures attached.</span><CopyButton text={sheet} label="Copy the character sheet" primary /></div> : null}

      {missing.length ? <div className="card small stack">
        <b>Named in the shots, no picture yet</b>
        <div className="row">{missing.map(m => <button key={m} className="btn sm" onClick={() => pickName(m)}>Add {m}</button>)}</div>
      </div> : null}

      {refs.length ? <div className="char-grid">
        {refs.map(r => <CharacterCard key={r.id} pid={p.id} r={r} library={library.data || []} onChange={act.run} busy={act.busy} />)}
      </div> : null}

      <section className="card stack" aria-label="Add a character or set">
        <h2 style={{margin: 0}}>Add a character or set</h2>
        <label className="field" style={{margin: 0}}><b>Name</b> <span className="small muted">the same name the shots use</span>
          <input ref={nameRef} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Kay" style={{width: '100%'}} /></label>
        <div className="seg" role="radiogroup" aria-label="Character or set">
          {(['character', 'set'] as const).map(k => <button key={k} role="radio" aria-checked={kind === k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>
            {k === 'character' ? 'Character' : 'Set'}</button>)}
        </div>
        <FileSlot kind="image" busy={act.busy === 'add'} onFile={f => setFile(f)}
          emptyText={kind === 'character' ? 'Add the full-body picture (one character, head to feet)' : 'Add the picture of the set'}
          file={file ? {name: file.name, size: file.size, type: file.type, added_at: null, url: preview} : null} />
        {typedMatch.length ? <p className="small" style={{margin: 0, color: 'var(--warn)'}}>{typedMatch.map(i => i.name).join(', ')} is already in the library.
          To use the same character, press <b>Add {typedMatch[0].name}</b> under “Add from the library”. Adding here makes a new, separate {kind}.</p> : null}
        <div><button className="btn primary" disabled={!name.trim() || !file || !!act.busy} onClick={add}>{act.busy === 'add' ? 'Adding…' : 'Add · Free'}</button></div>
      </section>

      {fromLibrary.length ? <section className="card small stack" aria-label="Add from the library">
        <div><b>Add from the library</b></div>
        <div className="muted">Uses the newest locked version (or the newest draft when none is locked). Nothing is copied.</div>
        <div className="row">{fromLibrary.map(i => <button key={i.gid} className="btn sm" disabled={!!act.busy} onClick={() => addFromLibrary(i.gid)}>
          Add {i.name} <span className="muted">({i.kind === 'set' ? 'set' : 'character'}, {i.newest_locked ? `v${i.newest_locked} locked` : `v${i.newest} draft`})</span></button>)}</div>
      </section> : null}

      {archivedRefs.length ? <p className="small muted">{archivedRefs.length} archived: see <Link href={archivedHref(p.id)}>Archived</Link>.</p> : null}
      <div><Link className="btn" href={projectHref(p.id)}>Back to the shot list</Link></div>
    </div>
  </>;
}

// The style lock: one text for every project, still being finalised, so it is edited here and never built into the code.
function StyleLock({text, onSaved}: {text: string | null; onSaved: () => unknown}) {
  const [draft, setDraft] = useState<string | null>(null);
  const act = useAction(onSaved);
  const value = draft ?? text ?? '';
  return <section className="card stack" aria-label="Style lock">
    <div className="spread"><h2 style={{margin: 0}}>Style lock</h2><span className="small muted">the same for every project</span></div>
    <textarea value={value} onChange={e => setDraft(e.target.value)} rows={3} style={{width: '100%'}} aria-label="Style lock"
      placeholder="e.g. Bare round heads. Identity comes from headwear, torso colour and accessories. No hair, ears or nose." />
    <ErrorBox error={act.error} />
    <div className="row">
      <button className="btn sm primary" disabled={draft === null || draft === text || !!act.busy}
        onClick={() => act.run('lock', async () => { await api('/from-video/style-lock', {method: 'PUT', body: {text: value}}); setDraft(null); })}>
        {act.busy ? 'Saving…' : 'Save · Free'}</button>
      {draft !== null && draft !== text ? <button className="btn sm" onClick={() => setDraft(null)}>Cancel</button> : null}
    </div>
  </section>;
}

function CharacterCard({pid, r, library, onChange, busy}: {pid: number; r: Ref; library: LibVoice[];
    onChange: (label: string, fn: () => Promise<unknown>) => Promise<boolean>; busy: string}) {
  const [desc, setDesc] = useState<string | null>(null);
  const voicePick = useRef<HTMLInputElement>(null);
  const base = `/from-video/projects/${pid}/refs/${r.id}`;
  const locked = !!r.locked;
  const lib = r.library;
  const useVersion = (n: number) => onChange(`use${r.id}`, () => api(`${base}/use`, {method: 'POST', body: {number: n}}));
  const editing = desc !== null && desc !== (r.description ?? '');
  const problem = lockProblem({...r, description: desc ?? r.description});
  const post = (what: string) => onChange(`${what}${r.id}`, () => api(`${base}/${what}`, {method: 'POST'}));
  const saveDesc = () => onChange(`d${r.id}`, async () => { await api(`${base}/description`, {method: 'PUT', body: {description: desc ?? ''}}); setDesc(null); });
  const uploadVoice = (f: File) => onChange(`v${r.id}`, () => uploadFile(`${base}/voice`, f, {file: f.name}));
  const pickVoice = (id: string) => onChange(`v${r.id}`, () => api(`${base}/voice-library`, {method: 'PUT', body: {id}}));
  return <section className={`card stack char-card${locked ? ' locked' : ''}`} aria-label={r.name}>
    <div className="spread"><b>{r.name}</b>
      <span className="row"><span className="badge">{r.kind === 'set' ? 'Set' : 'Character'}</span>
        {locked ? <span className="badge good">🔒 Locked</span> : <span className="badge warn">Not locked</span>}</span></div>
    {lib ? <div className="small muted">{refLibraryText(lib)} · <Link href={itemHref(lib.gid)}>{lib.gid} in the Library</Link></div> : null}
    {lib && (lib.newer_locked.length || lib.newer_drafts.length) ? <div className="row">
      {lib.newer_locked.map(n => <button key={n} className="btn sm" disabled={!!busy} onClick={() => useVersion(n)}>Use version {n} (locked)</button>)}
      {lib.newer_drafts.map(n => <button key={n} className="btn sm" disabled={!!busy} onClick={() => useVersion(n)}>Use draft version {n}</button>)}
    </div> : null}
    {locked ? (r.picture ? <img src={r.picture.url} alt={`${r.name}, ${r.kind === 'set' ? 'set' : 'full body'}`} className="char-picture" /> : null)
      : <FileSlot kind="image" file={r.picture} busy={busy === `pic${r.id}`} emptyText={r.kind === 'set' ? 'Add the picture of the set' : 'Add the full-body picture'}
          onFile={f => onChange(`pic${r.id}`, () => uploadFile(`${base}/picture`, f, {file: f.name}))} />}

    <StepOneFacts r={r} />

    {r.kind === 'character' ? <>
      <label className="field" style={{margin: 0}}><b>What identifies {r.name}</b> <span className="small muted" style={{display: 'block'}}>headwear, torso colour, accessories</span>
        {locked ? <span className="small" style={{display: 'block', marginTop: 4}}>{r.description || '—'}</span>
          : <textarea rows={2} value={desc ?? r.description ?? ''} onChange={e => setDesc(e.target.value)} style={{width: '100%'}}
              placeholder="e.g. red cap, green torso, small backpack" />}</label>
      {!locked && editing ? <div className="row">
        <button className="btn sm primary" disabled={!!busy} onClick={saveDesc}>Save · Free</button>
        <button className="btn sm" onClick={() => setDesc(null)}>Cancel</button></div> : null}

      <div className="stack small" style={{gap: 6}}>
        <div><b>Voice</b></div>
        <div>{voiceText(r.voice)}</div>
        {r.voice?.source === 'upload' ? <audio src={r.voice.url} controls preload="none" style={{width: '100%'}} /> : null}
        {r.voice?.source === 'library' && r.voice.description ? <div className="muted">{r.voice.description}</div> : null}
        {!locked ? <div className="row">
          <button className="btn sm" disabled={!!busy} onClick={() => voicePick.current?.click()}>
            {busy === `v${r.id}` ? 'Saving…' : r.voice?.source === 'upload' ? 'Replace the recording · Free' : 'Upload your recording · Free'}</button>
          {library.length ? <select aria-label={`Voice library for ${r.name}`} value={r.voice?.source === 'library' ? r.voice.id : ''} disabled={!!busy}
            onChange={e => { if (e.target.value) pickVoice(e.target.value); }}>
            <option value="">Pick from the voice library…</option>
            {library.map(v => <option key={v.id} value={v.id}>{v.label}{v.gender !== 'neutral' ? ` (${v.gender})` : ''}</option>)}
          </select> : <span className="muted">The voice library is empty (Settings › Voice).</span>}
          <input ref={voicePick} type="file" hidden accept="audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/x-m4a,audio/ogg,audio/flac"
            onChange={e => { const f = e.target.files?.[0]; if (f) uploadVoice(f); e.target.value = ''; }} />
        </div> : null}
      </div>
    </> : null}

    <div className="row">
      {locked ? <button className="btn sm" disabled={!!busy} onClick={() => post('new-version')}>Make a new version</button>
        : <button className="btn sm primary" disabled={!!problem || !!busy || editing} onClick={() => post('lock')}>Lock this version · Free</button>}
      {r.picture ? <a className="btn sm" href={r.picture.url} target="_blank" rel="noreferrer">Open</a> : null}
      <button className="btn sm" disabled={!!busy} onClick={() => { if (confirm(`Take ${r.name} out of this project? It is archived here; the library keeps it.`)) post('archive'); }}>Archive</button>
    </div>
    {!locked && (problem || editing) ? <span className="small muted">To lock: {editing ? 'save what identifies them first.' : problem}</span> : null}
  </section>;
}

// What the Step 1 paste gave for this character or set, exactly as ChatGPT wrote it. Read-only: a new Step 1 paste updates
// it (the old texts are kept), and a locked one is never changed.
function StepOneFacts({r}: {r: Ref}) {
  const facts: [string, string | undefined][] = [['Role', r.role], ['Headwear', r.headwear], ['Accessories', r.accessories], ['Torso colour', r.torso_colour]];
  const shown = facts.filter(([, v]) => (v || '').trim());
  if (!shown.length && !(r.sheet_prompt || '').trim()) return null;
  return <div className="stack small" style={{gap: 6}}>
    {shown.length ? <dl className="char-facts">{shown.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl> : null}
    {(r.sheet_prompt || '').trim() ? <>
      <div className="spread"><b>{r.kind === 'set' ? 'Room prompt' : 'Character sheet prompt'}</b>
        <CopyButton text={r.sheet_prompt as string} label="Copy prompt" /></div>
      <Text text={r.sheet_prompt as string} /></> : null}
  </div>;
}
