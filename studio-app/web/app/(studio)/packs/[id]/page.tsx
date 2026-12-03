'use client';
// One publishing pack: pick a platform, fill it in, take the cover picture from the video, approve, download.
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useEffect, useRef, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {CUT_LABEL, type PackFields, type PackPlatform, copyInto, fullCaption, hashtagsFrom, platformStatus, tagsFrom} from '@/lib/packs';

export default function PackPage() {
  const {id} = useParams<{id: string}>();
  const [pack, setPack] = useState<any>(null);
  const [loadError, setLoadError] = useState('');
  const [chosen, setChosen] = useState('youtube_shorts');
  const add = useRef<HTMLInputElement>(null);
  const {busy, error, run} = useAction();
  useEffect(() => { api(`/publish-packs/${id}`).then(setPack).catch(e => setLoadError(e.message)); }, [id]);
  if (!pack) return <div className="stack"><div className="spread"><h1>Publishing pack</h1><Link href="/packs" className="btn sm">All packs</Link></div>
    <ErrorBox error={loadError} />{loadError ? <p className="muted">Go back to the list and open it again.</p> : <p className="muted">Loading…</p>}</div>;
  const platforms: PackPlatform[] = pack.platforms;
  const p = platforms.find(x => x.id === chosen) || platforms[0];
  const missingCut = (['tall', 'wide'] as const).filter(c => !pack.videos[c]);
  const addCut = (file: File) => run('add', async () => setPack(await uploadFile('/publish-packs/import', file, {name: file.name, pack: String(id)})));
  return (
    <div className="stack" style={{maxWidth: 900, margin: '0 auto'}}>
      <div className="spread"><h1>{pack.name}</h1><Link href="/packs" className="btn sm">All packs</Link></div>
      <p className="sub">{platforms.filter(x => x.approved).length} of {platforms.length} platforms approved. Nothing is posted from here.</p>
      {missingCut.length ? <div className="card row"><span className="small">You can also add the {CUT_LABEL[missingCut[0]]} video of this project.</span>
        <button className="btn sm" disabled={!!busy} onClick={() => add.current?.click()}>{busy === 'add' ? 'Uploading…' : `Add the ${missingCut[0]} video`}</button></div> : null}
      <input ref={add} type="file" accept="video/*" hidden onChange={e => { const f = e.target.files?.[0]; if (f) addCut(f); e.target.value = ''; }} />
      <ErrorBox error={error} />
      <div role="tablist" aria-label="Platform" className="row">
        {platforms.map(x => { const s = platformStatus(x); return (
          <button key={x.id} type="button" role="tab" aria-selected={x.id === p.id} className={`btn sm${x.id === p.id ? ' primary' : ''}`} style={{borderRadius: 999}} title={s.text} aria-label={`${x.label}: ${s.text}`} onClick={() => setChosen(x.id)}>{x.approved ? '✓ ' : ''}{x.label}</button>); })}
      </div>
      <Platform key={`${p.id}-${pack.videos[p.cut]?.url || 'none'}`} packId={id} platform={p} all={platforms} video={pack.videos[p.cut]} onPack={setPack} />
    </div>
  );
}

function Platform({packId, platform: p, all, video, onPack}: {packId: string; platform: PackPlatform; all: PackPlatform[]; video: any; onPack: (v: any) => void}) {
  const [f, setF] = useState<PackFields>(p.fields);
  const [hashtags, setHashtags] = useState(p.fields.hashtags.join(' '));
  const [tags, setTags] = useState(p.fields.tags.join(', '));
  const player = useRef<HTMLVideoElement>(null);
  const {busy, error, run} = useAction();
  const now: PackFields = {...f, hashtags: hashtagsFrom(hashtags), tags: tagsFrom(tags)};
  const dirty = JSON.stringify(now) !== JSON.stringify(p.fields);
  const base = `/publish-packs/${packId}/platforms/${p.id}`;
  const save = async () => { const v = await api(base, {method: 'PUT', body: now}); onPack(v); return v; };
  const status = platformStatus(p);
  const source = all.find(x => x.id !== p.id && x.fields.caption && !p.fields.caption);
  const set = (patch: Partial<PackFields>) => setF({...f, ...patch});
  const count = (n: number, max: number) => <span className={`small ${n > max ? 'bad' : 'muted'}`}>{n} / {max}</span>;
  return (
    <div className="stack" role="tabpanel">
      <p style={{margin: 0}}><b>{p.label}</b> · <span className={`ep-status ${status.tone}`}>{status.text}</span> <span className="small muted">· uses the {CUT_LABEL[p.cut]} video</span></p>
      {source ? <div className="row small"><button className="btn sm" onClick={() => { const c = copyInto(source.fields, p); setF(c); setHashtags(c.hashtags.join(' ')); setTags(c.tags.join(', ')); }}>
        Start from the {source.label} text</button><span className="muted">Your answers to the questions are not copied.</span></div> : null}
      <div className="card stack">
        {video ? <>
          <div style={{background: '#18141f', borderRadius: 8, overflow: 'hidden', margin: '0 auto', width: p.cut === 'tall' ? 'min(100%, 320px)' : '100%'}}>
            <video ref={player} src={video.url} controls playsInline preload="metadata" style={{width: '100%', display: 'block'}} /></div>
          <div className="row">
            <button className="btn" disabled={!!busy} onClick={() => run('cover', async () => { if (dirty) await save(); onPack(await api(`${base}/cover`, {body: {at: player.current?.currentTime || 0}})); })}>
              {busy === 'cover' ? 'Taking the picture…' : p.cover_url ? 'Use this moment instead' : 'Use this moment as the cover'}</button>
            <span className="small muted">Pause the video where you want the picture.</span></div>
          {p.cover_url ? <div className="row"><img src={p.cover_url} alt="Cover picture" style={{maxWidth: p.cut === 'tall' ? 120 : 240, borderRadius: 6}} />
            <span className="small muted">Cover, taken at {p.cover_at} s</span></div> : null}
        </> : <p className="muted" style={{margin: 0}}>Add the {CUT_LABEL[p.cut]} video above to fill in {p.label}.</p>}
      </div>
      <div className="card stack">
        {p.title ? <label className="field"><b>Title</b><input value={f.title} onChange={e => set({title: e.target.value})} />{count(f.title.length, p.title)}</label> : null}
        {p.title && f.title_options.length ? <div className="row small">Ideas: {f.title_options.map(t => <button key={t} className="btn sm" onClick={() => set({title: t})}>{t}</button>)}</div> : null}
        <label className="field"><b>{p.caption_label}</b><textarea rows={4} value={f.caption} onChange={e => set({caption: e.target.value})} /></label>
        <label className="field"><b>Call to action</b><input value={f.cta} onChange={e => set({cta: e.target.value})} placeholder="e.g. Follow for more" /></label>
        <label className="field"><b>Hashtags</b><input value={hashtags} onChange={e => setHashtags(e.target.value)} placeholder="#habits #focus" />
          <span className={`small ${now.hashtags.length > p.hashtags ? 'bad' : 'muted'}`}>{now.hashtags.length} of up to {p.hashtags}</span></label>
        <div className="small muted">With the hashtags, the {p.caption_label.toLowerCase()} is {count(fullCaption(now).length, p.caption)}</div>
        {p.tags ? <label className="field"><b>Tags</b><input value={tags} onChange={e => setTags(e.target.value)} placeholder="separated by commas" /></label> : null}
        {p.pinned_comment ? <label className="field"><b>Pinned comment</b><input value={f.pinned_comment} onChange={e => set({pinned_comment: e.target.value})} /></label> : null}
        {p.cover_text ? <label className="field"><b>Thumbnail text</b><input value={f.thumbnail_text} onChange={e => set({thumbnail_text: e.target.value})} placeholder="2 to 4 words" /></label> : null}
        <fieldset className="row" style={{border: 0, padding: 0, margin: 0}}><legend><b>Is it AI content?</b></legend>
          {(['yes', 'no'] as const).map(v => <label key={v} className="check"><input type="radio" name={`ai-${p.id}`} checked={f.ai_disclosure === v} onChange={() => set({ai_disclosure: v})} />{v === 'yes' ? 'Yes' : 'No'}</label>)}</fieldset>
        {p.kids ? <fieldset className="row" style={{border: 0, padding: 0, margin: 0}}><legend><b>Is it made for children?</b></legend>
          {[true, false].map(v => <label key={String(v)} className="check"><input type="radio" name={`kids-${p.id}`} checked={f.made_for_kids === v} onChange={() => set({made_for_kids: v})} />{v ? 'Yes' : 'No'}</label>)}</fieldset> : null}
        <p className="small muted" style={{margin: 0}}>Writing this text with AI is not switched on yet.</p>
      </div>
      {p.problems.length ? <div className="card bad">{p.problems.join(' ')}</div> : null}
      {p.missing.length && !p.approved ? <p className="small muted" style={{margin: 0}}>Still needed: {p.missing.join(', ')}.</p> : null}
      <ErrorBox error={error} />
      <div className="row">
        {p.approved && !dirty ? <a className="btn primary" href={`/api${base}/download`}>Download for {p.label}</a>
          : <button className="btn primary" disabled={!!busy || !p.has_video} onClick={() => run('approve', async () => { await save(); onPack(await api(`${base}/approve`, {method: 'POST'})); })}>
            {busy === 'approve' ? 'Checking…' : `Approve for ${p.label}`}</button>}
        <button className="btn" disabled={!!busy || !dirty} onClick={() => run('save', save)}>{dirty ? 'Save' : 'Saved'}</button>
        <span className="small muted">Free. The download holds the video, the cover and the text to paste.</span>
      </div>
      <details className="card"><summary><b>When you upload it</b> <span className="muted small">{p.checklist.length} steps</span></summary>
        <ul className="small">{p.checklist.map(c => <li key={c}>{c}</li>)}</ul>
        {p.unverified.length ? <><p className="small" style={{marginBottom: 4}}><b>Not confirmed, check in the app:</b></p><ul className="small muted">{p.unverified.map(c => <li key={c}>{c}</li>)}</ul></> : null}
      </details>
    </div>
  );
}
