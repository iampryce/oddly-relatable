'use client';
// M4b: "Made from" under each picture and clip, the list of attempts, the prompt versions and the read-only production
// snapshots, each frozen text with its own Copy. Plain words (docs/UX-STANDARD-v2.md). Nothing here changes anything.
import Link from 'next/link';
import {CopyButton, Text} from '@/components/FromVideo';
import {Part, PromptVersionRow, Snapshot, Upload, madeFromParts, olderPromptNote, shortWhen, snapshotSummary} from '@/lib/trace';

function Parts({parts}: {parts: Part[]}) {
  return <>{parts.map((p, i) => <span key={i}>{i ? ', ' : ''}{p.href
    ? (p.href.startsWith('#') ? <a href={p.href}>{p.text}</a> : <Link href={p.href}>{p.text}</Link>) : p.text}</span>)}</>;
}

export function MadeFrom({u}: {u: Upload | undefined}) {
  if (!u) return null;
  const older = olderPromptNote(u);
  return <div className="small" aria-label="Made from">
    <span className="muted">{u.kind === 'picture' ? 'Picture' : 'Clip'} attempt {u.attempt} · Made from:</span> <Parts parts={madeFromParts(u)} />
    {older ? <div style={{color: 'var(--warn)'}}>{older[0].toUpperCase() + older.slice(1)}. The prompt changed after your last Copy.</div> : null}
    {u.recorded && u.note ? <div style={{color: 'var(--warn)'}}>{u.note}</div> : null}
  </div>;
}

export function UploadList({uploads}: {uploads: Upload[]}) {
  if (!uploads.length) return <span className="muted">No pictures or clips yet.</span>;
  return <div className="stack" style={{gap: 6}}>{uploads.map(u => <div key={u.id} id={`upload-${u.kind}-${u.attempt}`} className="small">
    {u.file ? <a href={u.file.url} target="_blank" rel="noreferrer">{u.kind === 'picture' ? 'Picture' : 'Clip'} attempt {u.attempt}</a>
      : `${u.kind} attempt ${u.attempt}`}
    {u.current ? <span className="badge good" style={{marginLeft: 6}}>in use</span> : null}
    <span className="muted"> · {shortWhen(u.added_at)}</span>
    <div style={{paddingLeft: 10}}><Parts parts={madeFromParts(u)} />{olderPromptNote(u) ? <span style={{color: 'var(--warn)'}}> · {olderPromptNote(u)}</span> : null}</div>
  </div>)}</div>;
}

export function PromptVersions({kind, rows}: {kind: 'image' | 'video'; rows: PromptVersionRow[]}) {
  if (!rows.length) return <span className="muted">No {kind} prompt yet.</span>;
  return <div className="stack" style={{gap: 4}}>{rows.map(v => <div key={v.id} id={`prompt-${kind}-v${v.number}`} className="small">
    <b>{kind === 'image' ? 'Image' : 'Video'} prompt v{v.number}</b>
    <span className="muted"> · {shortWhen(v.at)}{v.paste_id ? ` · from paste ${v.paste_id}` : ''} · copied {v.copies} time{v.copies === 1 ? '' : 's'} · sha256 {v.sha256.slice(0, 12)}…</span>
  </div>)}</div>;
}

export function SnapshotList({snapshots}: {snapshots: Snapshot[]}) {
  if (!snapshots.length) return null;
  return <div className="stack" aria-label="Production snapshots">
    {snapshots.map(s => <details key={s.id} className="snapshot" open={s === snapshots[0]}>
      <summary className="small"><b>Snapshot {s.number}</b> · {snapshotSummary(s)}</summary>
      <div className="stack" style={{marginTop: 8}}>
        <p className="small muted" style={{margin: 0}}>Read-only. A snapshot never changes: later edits to a character, the bible or a prompt make new versions and leave this one as it was.</p>
        <div className="row small">
          {s.picture?.file ? <a className="btn sm" href={s.picture.file.url} target="_blank" rel="noreferrer">Open picture {s.picture.attempt}</a> : null}
          {s.clip?.file ? <a className="btn sm" href={s.clip.file.url} target="_blank" rel="noreferrer">Open clip {s.clip.attempt}</a> : null}
        </div>
        {s.frozen.map((f, i) => <div key={i} className="stack" style={{gap: 4}}>
          <div className="spread small"><b>{f.label}</b><CopyButton text={f.text} label={`Copy ${f.what === 'character' || f.what === 'set' ? f.label : f.label.charAt(0).toLowerCase() + f.label.slice(1)}`} /></div>
          <Text text={f.text} />
          <span className="small muted mono" style={{overflowWrap: 'anywhere'}}>sha256 {f.sha256}</span>
        </div>)}
      </div>
    </details>)}
  </div>;
}
