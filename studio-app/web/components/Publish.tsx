'use client';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {Badge, Problem} from './ui';

export default function Publish({s, reload}: {s: any; reload: () => void}) {
  const [meta, setMeta] = useState<any>(s.youtube);
  const [privacy, setPrivacy] = useState('private');
  const [at, setAt] = useState('');
  const action = useAction(reload);
  const saved = JSON.stringify(s.youtube);
  useEffect(() => { setMeta(JSON.parse(saved)); }, [saved]);
  const ready = s.render?.approved && s.render.current;
  return (
    <div className="card space-y-3">
      <button className="btn" disabled={!s.render || !!action.busy} onClick={() => action.run('draft', () => api(`/stories/${s.id}/youtube/draft`, {method: 'POST'}))}>Draft title and description</button>
      <Problem error={action.error} />
      {meta.title !== undefined && <>
        <div className="flex flex-wrap gap-2"><button type="button" className="btn min-h-10" onClick={() => navigator.clipboard?.writeText(meta.title || '')}>Copy title</button>
          <button type="button" className="btn min-h-10" onClick={() => navigator.clipboard?.writeText(meta.description || '')}>Copy description</button></div>
        <label className="block"><span className="label">Title</span><input className="input" maxLength={100} value={meta.title} onChange={e => setMeta({...meta, title: e.target.value})} /></label>
        <label className="block"><span className="label">Description (credits must stay)</span><textarea className="input" rows={9} value={meta.description} onChange={e => setMeta({...meta, description: e.target.value})} /></label>
        <label className="block"><span className="label">Thumbnail words (applied at the next render)</span><input className="input" maxLength={60} value={meta.thumbnail_text || ''} onChange={e => setMeta({...meta, thumbnail_text: e.target.value})} /></label>
        <button className="btn" onClick={() => action.run('save', () => api(`/stories/${s.id}/youtube`, {method: 'PUT', body: meta}))}>Save details</button>
        <div className="flex flex-wrap items-end gap-2 border-t border-line pt-3">
          <label><span className="label">Visibility</span><select className="input" value={privacy} onChange={e => setPrivacy(e.target.value)}><option value="private">Private</option><option value="unlisted">Unlisted</option><option value="public">Public</option></select></label>
          <label><span className="label">Schedule (optional)</span><input className="input" type="datetime-local" value={at} onChange={e => setAt(e.target.value)} /></label>
          <button className="btn btn-primary" disabled={!ready || !!action.busy} onClick={() => {
            const how = at ? `schedule it for ${new Date(at).toLocaleString()}` : `upload it as ${privacy}`;
            if (confirm(`Send "${meta.title}" to YouTube and ${how}?`)) action.run('pub', () => api(`/stories/${s.id}/publish`, {body: {render_id: s.render.id, privacy, publish_at: at ? new Date(at).toISOString() : '', confirm: true}}));
          }}>Publish to YouTube</button>
          {!ready && <span className="sub">Approve the video first.</span>}
        </div>
      </>}
      {s.publications.map((p: any) => <p key={p.id} className="text-sm"><Badge value={p.status} /> {p.video_id && <a className="link" href={`https://youtu.be/${p.video_id}`} target="_blank" rel="noreferrer">youtu.be/{p.video_id}</a>} {p.error && <span className="text-bad">{p.error}</span>}</p>)}
    </div>
  );
}
