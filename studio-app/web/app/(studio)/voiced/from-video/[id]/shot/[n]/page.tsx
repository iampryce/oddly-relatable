'use client';
// One shot of a "From video" shot list: copy ChatGPT's texts exactly, see the references in order, add the picture and the
// clip, then Approve (the owner's click: the only way a shot becomes Approved, and the only way a production snapshot is
// made; M4b) or Redo with a correction for ChatGPT. M4d: the picture is the shot's start frame (shared by several shots;
// approved frames are locked). Each Copy of a prompt is recorded with its version; each picture and
// clip shows what it was made from.
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useEffect, useRef, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, FileSlot, FlagList, Text} from '@/components/FromVideo';
import {ProviderLinks} from '@/components/Providers';
import {MadeFrom, PromptVersions, SnapshotList, UploadList} from '@/components/Trace';
import {approveButton, copyLogBody, promptVersionText} from '@/lib/trace';
import {approveFrameButton, frameStatus, replaceNote, usedByText} from '@/lib/frames';
import {FIELD_LABEL, Shot, Texts, framesHref, actingFields, correctionMessage, shotLockText, styleLockFor, historyValue, mainPrompt, mainQuickAction, nextAction, nextShotLink, pad2, projectHref, referencesZipHref, referencesZipNote, refsHref, shotHref, statusTone, timeText} from '@/lib/fromVideo';

export default function FromVideoShot() {
  const {id, n} = useParams<{id: string; n: string}>();
  const project = useProject();
  const lock = useApi<{text: string}>('/from-video/style-lock');
  const texts = useApi<Texts>(`/from-video/projects/${id}/texts`);
  const {data: s, error, reload, setData} = useApi<Shot>(`/from-video/projects/${id}/shots/${n}`);
  // a paste in the chat can update this shot: load it again
  const seen = useRef(project.pasted);
  useEffect(() => { if (project.pasted !== seen.current) { seen.current = project.pasted; reload(); } }, [project.pasted, reload]);
  const act = useAction();
  const [problem, setProblem] = useState('');
  const [notes, setNotes] = useState<string | null>(null);
  const [copyProblem, setCopyProblem] = useState('');
  const base = `/from-video/projects/${id}/shots/${n}`;
  const p = project.p ? {id: project.p.id, title: project.p.title} : undefined;
  if (!s) return <><Crumbs project={p} /><ErrorBox error={error} />
    {error ? <p className="muted">This shot could not be opened. <Link href={projectHref(Number(id))}>Go back to the shot list</Link>.</p> : <p className="muted">Loading…</p>}</>;

  const next = nextAction(s);
  const upload = (what: 'image' | 'clip') => (f: File) => act.run(what, async () => setData(await uploadFile<Shot>(`${base}/${what}`, f, {name: f.name})));
  const post = (what: string) => act.run(what, async () => setData(await api<Shot>(`${base}/${what}`, {method: 'POST'})));
  const saveNotes = () => act.run('notes', async () => { await api(`${base}/notes`, {method: 'PUT', body: {notes: notes ?? ''}}); await reload(); setNotes(null); });
  const missing = (s.references || []).filter(r => !r.ref?.picture);
  const lockText = shotLockText(styleLockFor(texts.data, lock.data?.text || ''), s.references || []);
  const acting = actingFields(s);
  // P2 quick actions: one big Copy prompt (the stored text, unchanged), Download references (one zip), Next shot
  const prompt = mainPrompt(s), main = mainQuickAction(s), nextShot = nextShotLink(Number(id), s);
  const zip = s.references_zip, zipNote = referencesZipNote(zip);
  // M4b: a Copy press of a prompt records the version shown. A failed record is said plainly; the copy itself still happens.
  const logCopy = (kind: 'image' | 'video') => () => {
    const body = copyLogBody(s, kind);
    if (body) api(`${base}/copies`, {body}).then(() => reload(), () => setCopyProblem('Copied, but the studio could not record which version you copied. Copy once more.'));
  };
  const approve = approveButton(s);
  const nowUpload = (kind: 'picture' | 'clip') => (s.uploads || []).find(u => u.kind === kind && u.current);
  // M4d: the start frame. Its picture is this shot's picture; linking another frame changes only this shot.
  const fr = s.frame, frameOk = fr ? approveFrameButton(fr) : null;
  const linkFrame = (v: string) => act.run('frame', async () => setData(await api<Shot>(`${base}/frame`, {method: 'PUT', body: {frame_id: v ? Number(v) : null}})));
  const approveFrame = () => fr && confirm(`Approve ${fr.full_label}? It is locked for good: its name and picture never change.`)
    && act.run('frameok', async () => { await api(`/from-video/projects/${id}/frames/${fr.id}/approve`, {method: 'POST'}); await reload(); });
  const imageText = s.frame_prompt ? s.frame_prompt.text : s.image_prompt;

  return <>
    <Crumbs project={p} />
    <div className="spread"><h1 style={{margin: 0}}>Shot {pad2(s.number)} <span className="muted" style={{fontWeight: 400, fontSize: 18}}>of {s.of}</span></h1>
      <span className="row">
        {s.prev ? <Link className="btn sm" href={shotHref(Number(id), s.prev)}>← Shot {pad2(s.prev)}</Link> : null}
      </span></div>
    <p className="sub">{timeText(s)} · <span className={`ep-status ${statusTone(s.status)}`}>{s.status_text}</span></p>
    <ErrorBox error={act.error} />
    {copyProblem ? <div className="alert warn small" role="alert">{copyProblem}</div> : null}
    {s.flags.length ? <div className="alert warn small" role="status"><b>To check:</b><FlagList flags={s.flags} /></div> : null}
    {s.prefix_warnings?.length ? <div className="alert warn small" role="status"><b>Prompt prefix:</b>
      <ul style={{margin: '4px 0 0', paddingLeft: 18}}>{s.prefix_warnings.map(w => <li key={w}>{w}</li>)}</ul>
      <div className="muted" style={{marginTop: 4}}>A warning only: the prompt is copied exactly as ChatGPT wrote it. Ask ChatGPT for a corrected prompt if it matters.</div></div> : null}
    <div className="stack">
      <section className="card stack" aria-label="This shot in one click">
        <div className="quick-row">
          <CopyButton text={prompt.text} label={prompt.label} primary={main === 'copy'} big onCopied={logCopy(prompt.which)} />
          {!s.archived && zip?.files.length
            ? <a className="btn" href={referencesZipHref(Number(id), s.number)} download>Download references · Free</a>
            : <button className="btn" disabled>No reference pictures yet</button>}
          <Link className={`btn${main === 'next' ? ' primary' : ''}`} href={nextShot.href}>{nextShot.label}</Link>
        </div>
        <p className="small muted" style={{margin: 0}}>
          Copy prompt copies the {prompt.which} prompt exactly as ChatGPT wrote it{s.frame_prompt && prompt.which === 'image' ? ` (${s.frame_prompt.frame}'s prompt)` : ''}. The zip has {fr?.picture ? 'the start frame, ' : ''}each character&apos;s picture and the set, named by name.
          {zipNote ? <> <span style={{color: 'var(--warn)'}}>{zipNote}</span></> : null}</p>
        <div className="small row" style={{alignItems: 'center'}}><span className="muted">Open:</span><ProviderLinks small /></div>
      </section>
      <section className="card stack" aria-label="What ChatGPT wrote">
        <h2 style={{margin: 0}}>What ChatGPT wrote</h2>
        <div className="small"><b>Who speaks:</b> {s.speaker || <span className="muted">not given</span>}</div>
        <div className="stack"><div className="spread"><b>Spoken line</b><CopyButton text={s.line} label="Copy line" /></div><Text text={s.line} /></div>
        <div className="stack"><div className="spread"><b>Image prompt <span className="small muted" style={{fontWeight: 400}}>{promptVersionText(s, 'image')}</span></b>
          <CopyButton text={imageText} label="Copy image prompt" onCopied={logCopy('image')} /></div><Text text={imageText} />
          {s.frame_prompt ? <span className="small muted">This shot starts from {s.frame_prompt.frame}, so this is the frame&apos;s prompt. The shot&apos;s own image prompt is in Details.</span> : null}</div>
        <div className="stack"><div className="spread"><b>Video prompt <span className="small muted" style={{fontWeight: 400}}>{promptVersionText(s, 'video')}</span></b>
          <CopyButton text={s.video_prompt} label="Copy video prompt" onCopied={logCopy('video')} /></div><Text text={s.video_prompt} /></div>
        {Object.keys(s.extra || {}).length ? <div className="small stack"><b>Other details</b>
          {Object.entries(s.extra).map(([k, v]) => <div key={k} style={{overflowWrap: 'anywhere', whiteSpace: 'pre-wrap'}}><span className="muted">{k}:</span> {v}</div>)}</div> : null}
        <details className="acting" aria-label="Acting">
          <summary><b>Acting</b> <span className="small muted">{acting.length ? `${acting.length} part${acting.length === 1 ? '' : 's'} from ChatGPT` : 'ChatGPT gave none for this shot'}</span></summary>
          <div className="stack" style={{marginTop: 10}}>
            {acting.map(([k, label, text]) => <div key={k} className="stack"><div className="spread"><b>{label}</b>
              <CopyButton text={text} label={`Copy ${label.toLowerCase()}`} /></div><Text text={text} /></div>)}
          </div>
        </details>
      </section>

      <section className="card stack" aria-label="Characters and sets">
        <div className="spread"><h2 style={{margin: 0}}>Characters and sets <span className="muted small" style={{fontWeight: 400}}>in order</span></h2>
          <span className="row">{lockText ? <CopyButton text={lockText} label="Copy the locks for this shot" /> : null}
            <Link className="btn sm" href={refsHref(Number(id))}>{missing.length ? 'Add pictures' : 'All characters'}</Link></span></div>
        {!(s.references || []).length ? <p className="small muted" style={{margin: 0}}>ChatGPT named no characters or sets for this shot.</p> : null}
        <div className="grid" style={{gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 12}}>
          {(s.references || []).map((r, i) => <div key={`${r.name}-${i}`} className="stack small" style={{border: '1px solid var(--line)', borderRadius: 8, padding: 8}}>
            <b>{i + 1}. {r.name}{r.ref?.locked ? <span className="badge good" style={{marginLeft: 6}}>🔒</span> : null}</b>
            {r.ref?.picture ? <>
              <img src={r.ref.picture.url} alt={r.name} style={{width: '100%', aspectRatio: '1', objectFit: 'contain', background: 'var(--panel-2)', borderRadius: 6}} />
              <span className="row"><a className="btn sm" href={r.ref.picture.url} target="_blank" rel="noreferrer">Open</a>
                <a className="btn sm" href={r.ref.picture.url} download={r.ref.picture.name || `${r.name}.png`}>Download</a></span>
            </> : <span style={{color: 'var(--warn)'}}>No picture yet. <Link href={`${refsHref(Number(id))}?name=${encodeURIComponent(r.name)}`}>Add it</Link></span>}
          </div>)}
        </div>
      </section>

      <div className="grid cols-2" style={{alignItems: 'start'}}>
        <section className="card stack" aria-label="Start frame" id="start-frame">
          <div className="spread"><h2 style={{margin: 0}}>Start frame</h2>
            {fr ? <span className={`ep-status ${frameStatus(fr).tone}`}>{frameStatus(fr).text}</span> : null}</div>
          {fr ? <div className="small"><b>{fr.full_label}</b> · {usedByText(fr.used_by, s.number)}</div>
            : <div className="small muted">No frame yet. Adding the picture makes one for this shot; other shots can share it.</div>}
          {fr?.locked ? (s.image ? <img src={s.image.url} alt={fr.full_label} style={{display: 'block', maxWidth: '100%', maxHeight: 420, borderRadius: 8}} /> : null)
            : <FileSlot kind="image" file={s.image} busy={act.busy === 'image'} onFile={upload('image')} emptyText="Add the picture you made in ChatGPT" />}
          {fr ? <span className="small muted">{replaceNote(fr)}</span> : null}
          <MadeFrom u={nowUpload('picture')} />
          <div className="row small" style={{alignItems: 'center'}}>
            {fr && !fr.locked ? <button className={`btn sm${frameOk?.enabled && s.clip ? ' primary' : ''}`} disabled={!frameOk?.enabled || !!act.busy} onClick={approveFrame}>
              {act.busy === 'frameok' ? 'Approving…' : frameOk?.label}</button> : null}
            <label className="row" style={{gap: 6}}><span className="muted">Start from</span>
              <select value={fr ? String(fr.id) : ''} disabled={!!act.busy} onChange={e => linkFrame(e.target.value)} aria-label="Start frame">
                <option value="">no frame</option>
                {(s.frames || []).map(f => <option key={f.id} value={f.id}>{f.full_label}{f.locked ? ' (approved)' : ''}</option>)}</select></label>
            <a className="btn sm" href={framesHref(Number(id))}>All frames</a>
          </div>
        </section>
        <section className="card stack" aria-label="Clip">
          <h2 style={{margin: 0}}>Clip</h2>
          <FileSlot kind="clip" file={s.clip} busy={act.busy === 'clip'} onFile={upload('clip')} emptyText={s.image ? 'Add the clip' : 'Add the picture first, then the clip'} />
          <MadeFrom u={nowUpload('clip')} />
        </section>
      </div>

      <section className="card stack" aria-label="Check the shot">
        <h2 style={{margin: 0}}>Check the shot</h2>
        <div className="row">
          <button className={`btn${next === 'review' && approve.enabled ? ' primary' : ''}`} disabled={!approve.enabled || !!act.busy} onClick={() => post('approve')}>
            {act.busy === 'approve' ? 'Approving…' : approve.label}</button>
          <button className="btn" disabled={s.status === 'redo' || !!act.busy} onClick={() => post('redo')}>Redo · Free</button>
        </div>
        <p className="small muted" style={{margin: 0}}>{approve.enabled
          ? 'Approve stores a production snapshot: the exact style lock, bible, rules, start frame, character and set versions, prompts, picture and clip. Only your click does that.'
          : s.status === 'approved' ? 'Approved by your click. Redo keeps this snapshot; a later Approve adds a new one.'
          : s.approve_problem?.startsWith('Approve (approve') ? 'Approve the start frame first (above): a snapshot keeps only an approved, locked frame.'
          : 'Approve needs the picture and the clip, so every snapshot has both.'}</p>
        <SnapshotList snapshots={s.snapshots || []} />
      </section>

      <section className="card stack" aria-label="Copy a correction for ChatGPT">
        <h2 style={{margin: 0}}>Copy a correction for ChatGPT</h2>
        <label className="field" style={{margin: 0}}><span className="small">What is wrong with this shot?</span>
          <textarea value={problem} onChange={e => setProblem(e.target.value)} rows={3} style={{width: '100%'}}
            placeholder="e.g. Kay should hold the plant, and the line is too long for 3 seconds." /></label>
        <div className="row"><CopyButton text={problem.trim() ? correctionMessage(s, problem) : ''} label="Copy the message for ChatGPT" />
          <span className="small muted">Paste it into ChatGPT, then paste ChatGPT&apos;s new shot in the chat box.</span></div>
        {problem.trim() ? <Text text={correctionMessage(s, problem)} /> : null}
      </section>

      <section className="card stack" aria-label="Your notes">
        <h2 style={{margin: 0}}>Your notes</h2>
        <textarea value={notes ?? s.notes} onChange={e => setNotes(e.target.value)} rows={3} style={{width: '100%'}} placeholder="Only for you." />
        <div><button className="btn sm" disabled={notes === null || notes === s.notes || !!act.busy} onClick={saveNotes}>Save notes</button></div>
      </section>

      <details className="card small">
        <summary>Details</summary>
        <div className="stack" style={{marginTop: 10}}>
          <b>Earlier text of this shot</b>
          {!(s.history || []).length ? <span className="muted">Nothing changed yet.</span> : (s.history || []).slice().reverse().map((h: any, i: number) => (
            <div key={i} className="stack" style={{borderLeft: '3px solid var(--line)', paddingLeft: 10}}>
              <span className="muted">{h.at ? new Date(h.at).toLocaleString() : ''}{h.note ? ` · ${h.note}` : ''}</span>
              {Object.entries(h.old || {}).map(([k, v]) => <div key={k}><span className="muted">{FIELD_LABEL[k] || k} before:</span>
                <pre className="mono" style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', margin: 0}}>{historyValue(v)}</pre></div>)}
            </div>))}
          <b>Every picture and clip (newest first)</b>
          <UploadList uploads={s.uploads || []} />
          {s.made_from_limit ? <span className="muted">{s.made_from_limit}</span> : null}
          {s.frame_prompt ? <><b>This shot&apos;s own image prompt</b><Text text={s.image_prompt} /></> : null}
          <b>Prompt versions</b>
          <PromptVersions kind="image" rows={s.prompt_versions?.image || []} />
          <PromptVersions kind="video" rows={s.prompt_versions?.video || []} />
          {(s.files_history || []).length ? <><b>Replaced files (kept)</b>{(s.files_history || []).map((f: any, i: number) => (
            <span key={i}><a href={f.url} target="_blank" rel="noreferrer">{f.name}</a> <span className="muted">({f.was === 'clip' ? 'clip' : f.frame ? `picture of ${f.frame}` : 'picture'})</span></span>))}</> : null}
          <div><button className="btn sm" disabled={!!act.busy} onClick={() => { if (s.archived || confirm('Archive this shot? It is hidden from the list; nothing is deleted.')) post(s.archived ? 'unarchive' : 'archive'); }}>
            {s.archived ? 'Unarchive this shot' : 'Archive this shot'}</button></div>
        </div>
      </details>
    </div>
  </>;
}
