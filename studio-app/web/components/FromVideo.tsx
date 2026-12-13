'use client';
// Shared parts of the Voiced Skit "From video" screens: the path line, the exact-text Copy button, and the file slot
// (choose or drop a picture or a clip, with a preview). Plain words only (docs/UX-STANDARD.md).
import Link from 'next/link';
import {useRef, useState} from 'react';
import {copyText} from '@/lib/clipboard';
import {CopyFallback} from '@/components/CopyFallback';
import {BASE, FileInfo, megabytes, projectHref} from '@/lib/fromVideo';

export function Crumbs({project}: {project?: {id: number; title: string}}) {
  return <nav aria-label="Where you are" className="small muted" style={{marginBottom: 6}}>
    Stick Man Studio › Voiced Skit › <Link href={BASE}>From video</Link>
    {project ? <> › <Link href={projectHref(project.id)}>{project.title}</Link></> : null}
  </nav>;
}

// Copies the stored text exactly (character for character). When the browser blocks copying, the text is shown to copy by hand.
// onCopied (M4b): called once per press, to record which prompt version was copied; it never changes the text.
export function CopyButton({text, label, primary, big, onCopied}: {text: string; label: string; primary?: boolean; big?: boolean;
    onCopied?: () => unknown}) {
  const [done, setDone] = useState(false);
  const [manual, setManual] = useState(false);
  const copy = async () => {
    onCopied?.();
    if (await copyText(text)) { setDone(true); setManual(false); setTimeout(() => setDone(false), 2000); }
    else setManual(true);
  };
  return <>
    <button className={`btn${big ? ' big' : ' sm'}${primary ? ' primary' : ''}`} disabled={!text} onClick={copy}>{done ? 'Copied' : label}</button>
    {manual ? <CopyFallback text={text} label={label.toLowerCase()} onClose={() => setManual(false)} /> : null}
  </>;
}

// A slot for one file. Choose (on a phone this opens the photo library) or drop it here. A dropped link is refused with the fix.
export function FileSlot({kind, file, busy, onFile, emptyText}: {kind: 'image' | 'clip'; file: FileInfo; busy?: boolean;
    onFile: (f: File) => unknown; emptyText: string}) {
  const pick = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [hint, setHint] = useState('');
  const accept = kind === 'image' ? 'image/png,image/jpeg,image/webp' : 'video/mp4,video/quicktime,video/webm';
  const what = kind === 'image' ? 'picture' : 'clip';
  const drop = (e: React.DragEvent) => {
    e.preventDefault(); setOver(false); setHint('');
    const f = e.dataTransfer.files?.[0];
    if (f) { onFile(f); return; }
    if (e.dataTransfer.types.includes('text/uri-list') || e.dataTransfer.types.includes('text/plain'))
      setHint(`That was a link, not the ${what} itself. Save the ${what} to your computer first, then drop it here or press Choose.`);
  };
  return <div className="stack">
    <div className={`drop${over ? ' over' : ''}${file ? ' has' : ''}`} role="button" tabIndex={0} aria-label={`Choose or drop the ${what}`}
      style={{minHeight: file ? 0 : 140}}
      onClick={() => !busy && pick.current?.click()} onKeyDown={e => { if ((e.key === 'Enter' || e.key === ' ') && !busy) { e.preventDefault(); pick.current?.click(); } }}
      onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
      {file ? (kind === 'image'
        ? <img src={file.url} alt={`The ${what} for this shot`} style={{maxWidth: '100%', maxHeight: 420, borderRadius: 8}} />
        : <video src={file.url} controls playsInline preload="metadata" style={{maxWidth: '100%', maxHeight: 420, borderRadius: 8}}
            onClick={e => e.stopPropagation()} />)
        : <><b>{busy ? 'Uploading…' : emptyText}</b><span className="small muted">Drop it here, or tap to choose it</span></>}
    </div>
    {file ? <div className="spread small"><span className="muted">{file.name} · {megabytes(file.size)}</span>
      <button className="btn sm" disabled={busy} onClick={() => pick.current?.click()}>{busy ? 'Uploading…' : `Replace the ${what}`}</button></div> : null}
    {hint ? <div className="alert warn small" role="alert">{hint}</div> : null}
    <input ref={pick} type="file" accept={accept} hidden onChange={e => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ''; }} />
  </div>;
}

export function FlagList({flags}: {flags: {message: string}[]}) {
  if (!flags.length) return null;
  return <ul className="small" style={{margin: '4px 0 0', paddingLeft: 18, color: 'var(--warn)'}}>
    {flags.map((f, i) => <li key={i}>{f.message}</li>)}
  </ul>;
}

// A part of the paste the dashboard could not place: what happened, and the raw text beside it.
export function RawFlag({message, raw}: {message: string; raw: string}) {
  return <div className="stack" style={{borderLeft: '3px solid var(--warn)', paddingLeft: 10}}>
    <div className="small">{message}</div>
    <pre className="mono" style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', margin: 0, maxHeight: 220, overflow: 'auto',
      background: 'var(--panel-2)', padding: 8, borderRadius: 6}}>{raw}</pre>
  </div>;
}

export function Text({text}: {text: string}) {
  return <pre className="mono" style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', margin: 0, background: 'var(--panel-2)', padding: 10,
    borderRadius: 6, fontSize: 13}}>{text || <span className="muted">(not given yet)</span>}</pre>;
}
