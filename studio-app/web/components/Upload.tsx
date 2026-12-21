'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {Problem} from './ui';

/** Import a file together with the reason it may be used. */
export default function Upload({candidate, projectId, prepare, noCommentary, onDone}: {candidate?: any; projectId?: number;
  prepare?: () => Promise<number>; noCommentary?: boolean; onDone: () => void}) {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [f, setF] = useState({title: candidate?.title || '', kind: 'footage', basis: candidate ? 'permission' : 'own', creator: candidate?.creator || '',
    source_url: candidate?.source_url || '', license_name: '', license_url: '', evidence: ''});
  const [confirm, setConfirm] = useState(false);
  const action = useAction(onDone);
  const set = (k: string) => (e: any) => setF({...f, [k]: e.target.value});
  const field = (k: keyof typeof f, label: string) => <label className="block"><span className="label">{label}</span><input className="input" value={f[k]} onChange={set(k)} /></label>;
  if (!open) return <button className="btn" onClick={() => setOpen(true)}>Import a file</button>;
  return (
    <div className="space-y-3 rounded-xl border border-line p-3 text-left">
      <input type="file" accept="video/*,audio/*,image/png,image/jpeg,image/webp" onChange={e => { const x = e.target.files?.[0] || null; setFile(x); if (x && !f.title) setF({...f, title: x.name}); }} />
      {field('title', 'Title')}
      {!candidate && <label className="block"><span className="label">Type</span><select className="input" value={f.kind} onChange={set('kind')}><option value="footage">Picture or video</option><option value="music">Music</option><option value="sfx">Sound effect</option></select></label>}
      <label className="block"><span className="label">Why you may use it</span><select className="input" value={f.basis} onChange={set('basis')}>
        <option value="own">I made it</option><option value="permission">The creator gave written permission</option><option value="licensed">It has an open licence</option>{!candidate && !noCommentary && <option value="commentary">Short excerpts for my commentary</option>}</select></label>
      {f.basis === 'commentary' && <p className="text-sm text-bad">This is not a licence. YouTube may claim or block the video. Each excerpt is kept to 8 seconds and your narration must cover much of it. Name the film in the title.</p>}
      {(f.basis === 'permission' || f.basis === 'licensed') && <>{field('creator', 'Creator')}{field('source_url', 'Original link')}</>}
      {f.basis === 'licensed' && <>{field('license_name', 'Licence (CC0, CC BY, CC BY-SA, Public domain)')}{field('license_url', 'Licence link')}</>}
      {f.basis === 'permission' && <label className="block"><span className="label">Who agreed, how and when</span><textarea className="input" rows={3} value={f.evidence} onChange={set('evidence')} /></label>}
      <label className="flex gap-2 text-xs"><input type="checkbox" checked={confirm} onChange={e => setConfirm(e.target.checked)} />{f.basis === 'commentary' ? 'I may make a copy of this film, and I accept that the video may be claimed or blocked.' : 'I have the right to use this file in an edited, published video.'}</label>
      <Problem error={action.error} />
      <div className="flex gap-2">
        <button className="btn btn-primary" disabled={!file || !confirm || !!action.busy} onClick={() => action.run('up', async () => {
          const into = prepare ? await prepare() : projectId;
          const q = new URLSearchParams({...f, confirm: 'true', ...(into ? {project_id: String(into)} : {}), ...(candidate ? {candidate_id: String(candidate.id)} : {})});
          await api(`/media/upload?${q}`, {method: 'PUT', raw: file!});
          setOpen(false);
        })}>{action.busy ? 'Uploading…' : 'Import'}</button>
        <button className="btn" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </div>
  );
}
