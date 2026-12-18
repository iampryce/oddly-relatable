'use client';
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {clock} from '@/lib/format';
import {Empty, Header, Problem} from '@/components/ui';

export default function EditStory() {
  const {id} = useParams<{id: string}>();
  const story = useData<any>(`/stories/${id}`);
  const assets = useData<any[]>('/assets');
  const [script, setScript] = useState<any>(null);
  const [edit, setEdit] = useState<any>({});
  const action = useAction();
  const s = story.data;
  useEffect(() => { if (s) { setScript(s.script.scenes ? s.script : null); setEdit(s.edit || {}); } }, [s]);
  if (!s) return <Problem error={story.error} />;
  const footage = s.footage.filter((a: any) => a.kind === 'footage');
  const music = assets.data?.filter(a => a.kind === 'music') || [];
  const sfx = assets.data?.filter(a => a.kind === 'sfx') || [];
  const update = (i: number, patch: any) => setScript({...script, scenes: script.scenes.map((x: any, j: number) => j === i ? {...x, ...patch} : x)});
  const move = (i: number, d: number) => { const list = [...script.scenes]; [list[i], list[i + d]] = [list[i + d], list[i]]; setScript({...script, scenes: list}); };
  const num = (v: string) => v === '' ? 0 : Number(v);
  const save = () => action.run('save', async () => {
    await api(`/stories/${id}/edit`, {method: 'PUT', body: edit});
    if (JSON.stringify(script) !== JSON.stringify(s.script)) await api(`/stories/${id}/script`, {method: 'PUT', body: script});
    await story.reload();
  });
  return (
    <>
      <Header title={`Edit: ${s.title}`} sub="Saving a changed script asks for your approval again.">
        <Link className="btn" href={`/stories/${id}`}>Back to story</Link>
        <Link className="btn" href={`/timeline/${id}`}>Video editor</Link>
        {script && <button className="btn btn-primary" disabled={!!action.busy} onClick={save}>Save</button>}
      </Header>
      <Problem error={action.error} />
      {!script ? (
        <Empty title="No script yet">
          {s.original && <button className="btn mr-2" onClick={() => setScript({title: s.title, scenes: [{asset_id: null, visual: '', narration: '', start: 0, end: 4, transition: 'cut'}]})}>Write the first scene</button>}
          <button className="btn mr-2" disabled={!footage.length} onClick={() => action.run('outline', async () => { await api(`/stories/${id}/script/outline`, {method: 'POST'}); await story.reload(); })}>Start a blank storyboard (free)</button>
          or ask Claude from the story page.
        </Empty>
      ) : <>
        <div className="card mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label><span className="label">Framing</span><select className="input" value={edit.fit || 'blur'} onChange={e => setEdit({...edit, fit: e.target.value})}><option value="blur">Whole picture, blurred sides</option><option value="crop">Fill the screen (crop)</option></select></label>
          <label><span className="label">Captions</span><select className="input" value={String(edit.captions ?? true)} onChange={e => setEdit({...edit, captions: e.target.value === 'true'})}><option value="true">On</option><option value="false">Off</option></select></label>
          <label><span className="label">Words per caption</span><input className="input" type="number" min={1} max={6} value={edit.caption_words ?? 3} onChange={e => setEdit({...edit, caption_words: num(e.target.value) || 1})} /></label>
          <label><span className="label">Original sound {Math.round((edit.original_audio_volume ?? 0.12) * 100)}%</span><input type="range" className="w-full" min={0} max={1} step={0.02} value={edit.original_audio_volume ?? 0.12} onChange={e => setEdit({...edit, original_audio_volume: Number(e.target.value)})} /></label>
          <label><span className="label">Music</span><select className="input" value={edit.music_asset_id || ''} onChange={e => setEdit({...edit, music_asset_id: Number(e.target.value) || null})}><option value="">None</option>{music.map(a => <option key={a.id} value={a.id}>{a.title}</option>)}</select></label>
          <label><span className="label">Music level {Math.round((edit.music_volume ?? 0.18) * 100)}%</span><input type="range" className="w-full" min={0} max={1} step={0.02} value={edit.music_volume ?? 0.18} onChange={e => setEdit({...edit, music_volume: Number(e.target.value)})} /></label>
          <label className="sm:col-span-2"><span className="label">Intro title (first 2.5 seconds)</span><input className="input" maxLength={80} value={edit.intro_text ?? ''} onChange={e => setEdit({...edit, intro_text: e.target.value})} /></label>
        </div>
        {script.scenes.map((sc: any, i: number) => {
          const a = footage.find((x: any) => x.id === sc.asset_id);
          return (
            <div key={i} className="card mb-3 grid gap-4 md:grid-cols-[16rem_1fr]">
              <div>
                {a && <video key={`${a.id}-${sc.start}-${sc.end}`} src={`${a.url}#t=${sc.start},${sc.end}`} controls preload="metadata" className="aspect-video w-full rounded-lg bg-black" />}
                {!a && <div className="grid aspect-video place-items-center rounded-lg bg-panel2 text-sm text-muted">No visual yet</div>}
                <p className="mt-1 text-xs text-muted">Scene {i + 1} · clip {clock(sc.end - sc.start)}</p>
              </div>
              <div className="space-y-2">
                {s.original && <input className="input" value={sc.visual || ''} onChange={e => update(i, {visual: e.target.value})} placeholder="What is on screen" aria-label={`Visual for scene ${i + 1}`} />}
                <textarea className="input" rows={2} value={sc.narration} onChange={e => update(i, {narration: e.target.value})} placeholder="Narration" aria-label={`Narration for scene ${i + 1}`} />
                {sc.basis && <p className="text-xs text-muted">Based on: {sc.basis}</p>}
                <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
                  <label><span className="label">{s.original ? 'Visual' : 'Footage'}</span><select className="input" value={sc.asset_id || ''} onChange={e => update(i, {asset_id: Number(e.target.value) || null, start: 0, end: 4})}>{s.original && <option value="">None yet</option>}{footage.map((x: any) => <option key={x.id} value={x.id}>#{x.id} {x.title}</option>)}</select></label>
                  <label><span className="label">From (s)</span><input className="input" type="number" min={0} step={0.5} value={sc.start} onChange={e => update(i, {start: num(e.target.value)})} /></label>
                  <label><span className="label">To (s)</span><input className="input" type="number" min={0} step={0.5} value={sc.end} onChange={e => update(i, {end: num(e.target.value)})} /></label>
                  <label><span className="label">Transition</span><select className="input" value={sc.transition} onChange={e => update(i, {transition: e.target.value})}><option value="cut">Cut</option><option value="fade">Fade</option></select></label>
                  <label><span className="label">Sound effect</span><select className="input" value={sc.sfx_asset_id || ''} onChange={e => update(i, {sfx_asset_id: Number(e.target.value) || null})}><option value="">None</option>{sfx.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}</select></label>
                </div>
                {(edit.fit === 'crop') && <label className="block"><span className="label">Crop position (left to right)</span><input type="range" className="w-full" min={0} max={1} step={0.05} value={sc.focus ?? 0.5} onChange={e => update(i, {focus: Number(e.target.value)})} /></label>}
                <div className="flex gap-2">
                  <button className="btn" disabled={i === 0} onClick={() => move(i, -1)}>Up</button>
                  <button className="btn" disabled={i === script.scenes.length - 1} onClick={() => move(i, 1)}>Down</button>
                  <button className="btn" onClick={() => setScript({...script, scenes: [...script.scenes.slice(0, i + 1), {...sc, narration: '', basis: ''}, ...script.scenes.slice(i + 1)]})}>Duplicate</button>
                  <button className="btn btn-danger" disabled={script.scenes.length === 1} onClick={() => setScript({...script, scenes: script.scenes.filter((_: any, j: number) => j !== i)})}>Remove</button>
                </div>
              </div>
            </div>
          );
        })}
      </>}
    </>
  );
}
