'use client';
import {useEffect, useRef, useState} from 'react';
import {DirectUnavailable, upload, uploadDirect} from '@/lib/api';
import {sending} from '@/lib/format';
import {useAction} from '@/lib/hooks';
import {Problem, Progress} from './ui';

/** Import a file together with the reason it may be used. */
export default function Upload({candidate, projectId, prepare, noCommentary, video, onDone}: {candidate?: any; projectId?: number;
  prepare?: () => Promise<number>; noCommentary?: boolean; video?: boolean; onDone: () => void}) {
  // `video`: the page is about adding one video, so the file chooser is on show from the start and takes only videos.
  const [open, setOpen] = useState(!!video);
  const [over, setOver] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [f, setF] = useState({title: candidate?.title || '', kind: 'footage', basis: candidate ? 'permission' : video ? 'unrecorded' : 'own', creator: candidate?.creator || '',
    source_url: candidate?.source_url || '', license_name: '', license_url: '', evidence: ''});
  const [confirm, setConfirm] = useState(false);
  // how much of the file has gone, and whether the server has it all and is now storing it
  const [sent, setSent] = useState<{sent: number; total: number; at: number} | null>(null);
  const [storing, setStoring] = useState(false);
  const began = useRef(0);
  const action = useAction(onDone);
  const uploading = action.busy === 'up';
  useEffect(() => {      // leaving now would throw the upload away
    if (!uploading) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [uploading]);
  const set = (k: string) => (e: any) => setF({...f, [k]: e.target.value});
  const field = (k: keyof typeof f, label: string) => <label className="block"><span className="label">{label}</span><input className="input" value={f[k]} onChange={set(k)} /></label>;
  const pick = (x: File | null | undefined) => {
    if (!x || (video && !x.type.startsWith('video/'))) return;
    setFile(x);
    setF(now => ({...now, title: now.title || x.name}));
  };
  const missing = [!file && 'choose a file', !video && !confirm && 'tick the box above'].filter(Boolean).join(' and ');
  if (!open) return <button className="btn" onClick={() => setOpen(true)}>Import a file</button>;
  return (
    <div className="space-y-3 rounded-xl border border-line p-3 text-left">
      <label className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-6 text-center focus-within:ring-2 ${over ? 'border-current bg-white/5' : 'border-line'}`}
        onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={e => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}>
        <input type="file" className="sr-only" accept={video ? 'video/*' : 'video/*,audio/*,image/png,image/jpeg,image/webp'} onChange={e => pick(e.target.files?.[0])} />
        <span className="btn btn-primary">{file ? 'Choose a different file' : video ? 'Choose a video from your computer' : 'Choose a file from your computer'}</span>
        <span className="text-sm">{file ? `${file.name} (${(file.size / 1048576).toFixed(file.size < 10485760 ? 1 : 0)} MB)` : 'or drag it here'}</span>
      </label>
      {field('title', 'Title')}
      {!candidate && !video && <label className="block"><span className="label">Type</span><select className="input" value={f.kind} onChange={set('kind')}><option value="footage">Picture or video</option><option value="music">Music</option><option value="sfx">Sound effect</option></select></label>}
      {!video && <label className="block"><span className="label">Why you may use it</span><select className="input" value={f.basis} onChange={set('basis')}>
        <option value="own">I made it</option><option value="permission">The creator gave written permission</option><option value="licensed">It has an open licence</option>{!candidate && !noCommentary && <option value="commentary">Short excerpts for my commentary</option>}</select></label>}
      {f.basis === 'commentary' && <p className="text-sm text-bad">This is not a licence. YouTube may claim or block the video. Each excerpt is kept to 8 seconds and your narration must cover much of it. Name the film in the title.</p>}
      {(f.basis === 'permission' || f.basis === 'licensed') && <>{field('creator', 'Creator')}{field('source_url', 'Original link')}</>}
      {f.basis === 'licensed' && <>{field('license_name', 'Licence (CC0, CC BY, CC BY-SA, Public domain)')}{field('license_url', 'Licence link')}</>}
      {f.basis === 'permission' && <label className="block"><span className="label">Who agreed, how and when</span><textarea className="input" rows={3} value={f.evidence} onChange={set('evidence')} /></label>}
      {!video && <label className="flex gap-2 text-xs"><input type="checkbox" checked={confirm} onChange={e => setConfirm(e.target.checked)} />{f.basis === 'commentary' ? 'I may make a copy of this film, and I accept that the video may be claimed or blocked.' : 'I have the right to use this file in an edited, published video.'}</label>}
      <Problem error={action.error} />
      {uploading && file && <div className="space-y-1" role="status" aria-live="polite">
        <Progress value={storing ? 100 : sending(sent?.sent ?? 0, sent?.total ?? file.size, 0).percent} />
        <p className="text-sm">{storing ? 'Uploaded. The studio is storing and checking the file: this can take a minute for a long video. Keep this page open.'
          : sent ? `Uploading ${sending(sent.sent, sent.total, sent.at).text}. Keep this page open.` : 'Starting the upload…'}</p>
      </div>}
      {missing && <p className="text-xs">To import, {missing}.</p>}
      <div className="flex gap-2">
        <button className="btn btn-primary" disabled={!file || (!video && !confirm) || !!action.busy} onClick={() => action.run('up', async () => {
          const into = prepare ? await prepare() : projectId;
          const q = new URLSearchParams({...f, confirm: String(confirm), ...(into ? {project_id: String(into)} : {}), ...(candidate ? {candidate_id: String(candidate.id)} : {})});
          began.current = Date.now();
          setSent(null);
          setStoring(false);
          const progress = (n: number, total: number) => setSent({sent: n, total, at: Date.now() - began.current});
          const terms = {title: f.title, kind: f.kind, basis: f.basis, creator: f.creator, source_url: f.source_url, license_name: f.license_name,
            license_url: f.license_url, evidence: f.evidence, confirm, project_id: into || null, candidate_id: candidate?.id ?? null};
          try {
            // straight to the bucket when files are kept in one; otherwise (or when the browser cannot reach it) through the studio
            let sentDirect = false;
            try { sentDirect = (await uploadDirect(file!, terms, progress, () => setStoring(true))) !== null; } catch (e) {
              if (!(e instanceof DirectUnavailable)) throw e;
              setSent(null);
              began.current = Date.now();
            }
            if (!sentDirect) await upload(`/media/upload?${q}`, file!, progress, () => setStoring(true));
          } finally {
            setSent(null);
            setStoring(false);
          }
          setOpen(!!video);
          setFile(null);
          setConfirm(false);
          setF(now => ({...now, title: candidate?.title || ''}));
        })}>{uploading ? (storing ? 'Storing…' : sent ? `Uploading ${sending(sent.sent, sent.total, 0).percent}%` : 'Uploading…') : 'Import'}</button>
        {!video && <button className="btn" onClick={() => setOpen(false)}>Cancel</button>}
      </div>
    </div>
  );
}
