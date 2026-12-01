'use client';
// The Explainer Shorts library: Sets (drawn sets and uploaded backgrounds, each with a preview), Characters (design or
// check a character spec with a live picture; saved characters are optional, for reuse), Music (manual upload with the
// licence rules) and the ChatGPT prompt template.
import Link from 'next/link';
import {useSearchParams} from 'next/navigation';
import {Suspense, useEffect, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {RISK_TONE, Track, defaultPlatforms, fmtSeconds, trackFormErrors} from '@/lib/explainer';
import {CharacterEditor, Waveform} from '@/components/ExplainerParts';
import {ErrorBox} from '@/components/ui';

const TABS = [['sets', 'Sets'], ['characters', 'Characters'], ['music', 'Music'], ['prompt', 'ChatGPT prompt']] as const;

export default function LibraryPage() {
  return <Suspense fallback={null}><Library /></Suspense>;
}

function Library() {
  const q = useSearchParams();
  const [tab, setTab] = useState<string>(q.get('tab') || 'sets');
  return (
    <>
      <div className="spread"><h1>Library</h1><span className="row small"><Link className="btn sm" href="/explainer">All shorts</Link>
        <Link className="btn sm" href="/characters">Old house characters</Link></span></div>
      <div className="tabs">{TABS.map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
      {tab === 'sets' ? <Sets /> : tab === 'characters' ? <Characters /> : tab === 'music' ? <Music /> : <PromptTemplate />}
    </>
  );
}

function Sets() {
  const [cat, setCat] = useState<any>(null);
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState('');
  const [floor, setFloor] = useState(840);
  const [error, setError] = useState('');
  const load = () => api('/explainer/catalog').then(setCat).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const upload = async () => {
    setError('');
    try { await uploadFile('/explainer/sets/upload', file!, {label, floor_y: String(floor)}); setFile(null); setLabel(''); load(); }
    catch (e: any) { setError(e.message); }
  };
  return <div className="stack">
    <p className="sub">Every set has an id ChatGPT can use. Drawn sets are code; uploaded backgrounds (e.g. made in ChatGPT) are pictures with a floor line.</p>
    <div className="grid cols-3">{(cat?.sets || []).map((s: any) => (
      <div key={s.id} className="card stack"><img src={s.preview} alt={s.label} style={{width: '100%', borderRadius: 6}} />
        <div><b>{s.label}</b><br /><span className="mono small">{s.id}</span> <span className="badge">{s.type === 'image' ? 'uploaded' : 'drawn'}</span></div>
        {s.type === 'image' ? <FloorEdit set={s} onDone={load} /> : null}</div>))}</div>
    <div className="card stack"><b>Upload a background as a new set</b>
      <input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => setFile(e.target.files?.[0] || null)} />
      <label className="field">Name <input value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. Night kitchen" /></label>
      <label className="field">Floor line (0 top to 960 bottom of the 1080x960 stage; where characters stand)
        <input type="number" min={200} max={960} value={floor} onChange={e => setFloor(Number(e.target.value))} /></label>
      <div className="row"><button className="btn primary" disabled={!file || !label.trim()} onClick={upload}>Upload set</button></div>
    </div>
    <ErrorBox error={error} />
  </div>;
}

function FloorEdit({set, onDone}: {set: any; onDone: () => void}) {
  const [v, setV] = useState(set.floor_y);
  return <div className="row small">Floor line <input type="number" min={200} max={960} value={v} style={{width: 80}} onChange={e => setV(Number(e.target.value))} />
    <button className="btn sm" disabled={v === set.floor_y} onClick={() => api(`/explainer/sets/${set.id}/floor`, {method: 'PUT', body: {floor_y: v}}).then(onDone)}>Save</button></div>;
}

// The studio's stickman look is fixed: a character is only its identity details (1 or 2 of hair, headwear, glasses, one small
// accessory), so the blank one has nothing else to edit.
const BLANK = {spec_version: 1, name: 'New character', body: {width: 'average', height: 'average'},
  hair: {type: 'short', colour: '#222222'}, headgear: {type: 'none'}, accessories: [], signature_prop: null};

function Characters() {
  const [saved, setSaved] = useState<any[]>([]);
  const [cat, setCat] = useState<any>(null);
  const [emotion, setEmotion] = useState('calm');
  const [set, setSet] = useState('plain');
  const load = () => api('/explainer/characters/saved').then(setSaved);
  useEffect(() => { load(); api('/explainer/catalog').then(setCat); }, []);
  return <div className="stack">
    <p className="sub">Characters are designed per story by ChatGPT. Every character is the studio's stickman, told apart by one or two details.
      Try a spec here (the picture is drawn by the studio), save the ones you like, and make their faces: 8 expressions, with the price shown
      and a confirm before anything is spent.</p>
    <div className="row small">Show on <select value={set} onChange={e => setSet(e.target.value)}>{(cat?.sets || []).map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
      feeling <select value={emotion} onChange={e => setEmotion(e.target.value)}>{(cat?.emotions || ['calm']).map((m: string) => <option key={m}>{m}</option>)}</select></div>
    <CharacterEditor id="try-me" spec={BLANK} set={set} emotion={emotion} />
    {cat ? <details><summary className="small">What a character spec may contain</summary><pre className="mono small">{JSON.stringify(cat.character_schema, null, 1)}</pre></details> : null}
    <h2>Saved characters</h2>
    {!saved.length ? <p className="muted small">None saved.</p> : saved.map(c => <div key={c.id} className="stack">
      <CharacterEditor id={`saved #${c.id}`} savedId={c.id} spec={c.spec} set={set} emotion={emotion} />
      <div className="row"><button className="btn sm danger" onClick={() => api(`/explainer/characters/saved/${c.id}`, {method: 'DELETE'}).then(load)}>Remove from saved</button></div></div>)}
  </div>;
}

function Music() {
  const [data, setData] = useState<{tracks: Track[]; sources: Record<string, any>; moods: string[]} | null>(null);
  const [error, setError] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [f, setF] = useState({title: '', artist: '', source: 'pixabay', licence_url: '', platforms: defaultPlatforms('pixabay'),
    moods: '', content_id: false, notes: ''});
  const [busy, setBusy] = useState(false);
  const load = () => api('/explainer/music').then(setData).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const errs = trackFormErrors(f);
  const upload = async () => {
    setBusy(true); setError('');
    try {
      await uploadFile('/explainer/music/upload', file!, {title: f.title, artist: f.artist, source: f.source, licence_url: f.licence_url,
        platforms: f.platforms.join(','), moods: f.moods, content_id: String(f.content_id), notes: f.notes, file_name: file!.name});
      setFile(null); setF({...f, title: '', artist: '', licence_url: '', moods: '', notes: '', content_id: false}); load();
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };
  const toggle = (p: string) => setF({...f, platforms: f.platforms.includes(p) ? f.platforms.filter(x => x !== p) : [...f.platforms, p]});
  return <div className="stack">
    <p className="sub">Tracks are uploaded by hand (Pixabay has no music API; the YouTube Audio Library has none either). The licence link and the
      platforms are required. Pixabay: risk medium (some tracks are registered with Content ID: tick it when the track has Pixabay's shield icon).</p>
    <div className="card stack"><b>Upload a track</b>
      <input type="file" accept="audio/*" onChange={e => { const x = e.target.files?.[0] || null; setFile(x); if (x && !f.title) setF({...f, title: x.name.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ')}); }} />
      <div className="grid cols-2">
        <label className="field">Title <input value={f.title} onChange={e => setF({...f, title: e.target.value})} /></label>
        <label className="field">Artist <input value={f.artist} onChange={e => setF({...f, artist: e.target.value})} /></label>
        <label className="field">Source <select value={f.source} onChange={e => setF({...f, source: e.target.value, platforms: defaultPlatforms(e.target.value)})}>
          {Object.entries(data?.sources || {}).map(([k, v]: [string, any]) => <option key={k} value={k}>{v.label} (risk {v.risk})</option>)}</select></label>
        <label className="field">Licence page link <input value={f.licence_url} onChange={e => setF({...f, licence_url: e.target.value})} placeholder="https://pixabay.com/music/..." /></label>
      </div>
      <div className="row small">Licence allows: {['youtube', 'tiktok', 'facebook'].map(p => <label key={p}><input type="checkbox" checked={f.platforms.includes(p)} onChange={() => toggle(p)} /> {p}</label>)}
        {f.source === 'youtube_audio_library' ? <span className="muted">(tick TikTok and Facebook only if the track is allowed off YouTube)</span> : null}</div>
      <label className="field">Mood tags (comma separated; e.g. {(data?.moods || []).slice(0, 5).join(', ')}) <input value={f.moods} onChange={e => setF({...f, moods: e.target.value})} /></label>
      {f.source === 'pixabay' ? <label className="small"><input type="checkbox" checked={f.content_id} onChange={e => setF({...f, content_id: e.target.checked})} /> Registered with Content ID (shield icon on Pixabay)</label> : null}
      <label className="field">Notes (e.g. download date, certificate) <input value={f.notes} onChange={e => setF({...f, notes: e.target.value})} /></label>
      {file && errs.length ? <div className="small" style={{color: 'var(--warn)'}}>{errs.join(' ')}</div> : null}
      <div className="row"><button className="btn primary" disabled={!file || !!errs.length || busy} onClick={upload}>{busy ? 'Uploading and measuring…' : 'Upload track'}</button></div>
    </div>
    <ErrorBox error={error} />
    {data && !data.tracks.length ? <p className="muted">No tracks yet.</p> : null}
    {data?.tracks.map(t => <TrackRow key={t.id} t={t} onChange={load} />)}
  </div>;
}

function TrackRow({t, onChange}: {t: Track; onChange: () => void}) {
  const [moods, setMoods] = useState(t.moods.join(', '));
  const [err, setErr] = useState('');
  const put = (body: any) => api(`/explainer/music/${t.id}`, {method: 'PUT', body}).then(onChange).catch(e => setErr(e.message));
  return <div className="card stack" style={t.claimed ? {opacity: 0.6} : undefined}>
    <div className="spread"><div><b>{t.title}</b> <span className="muted small">{t.artist}</span><br />
      <span className="small">{t.source_label} · <span className={`badge ${RISK_TONE[t.risk]}`}>risk {t.risk}</span> {t.content_id ? <span className="badge warn">Content ID</span> : null}
        {t.claimed ? <span className="badge bad">claimed: never auto-picked</span> : null} · {fmtSeconds(t.duration)}
        {t.integrated_lufs != null ? ` · ${t.integrated_lufs.toFixed(1)} LUFS` : ''} · allowed on {t.platforms.join(', ')}
        {t.last_used ? ` · last used ${new Date(t.last_used).toLocaleDateString()}` : ''}</span><br />
      <a className="small" href={t.licence_url} target="_blank" rel="noreferrer">Licence page</a> <span className="small muted">{t.file_name} {t.notes}</span></div>
      <Waveform peaks={t.waveform} /></div>
    <audio controls preload="none" src={`/api/explainer/music/${t.id}/audio`} style={{width: '100%'}} />
    <div className="row small">Moods <input value={moods} onChange={e => setMoods(e.target.value)} />
      <button className="btn sm" onClick={() => put({moods: moods.split(',').map(x => x.trim()).filter(Boolean)})}>Save moods</button>
      <label><input type="checkbox" checked={t.claimed} onChange={e => put({claimed: e.target.checked})} /> Claimed (got a copyright claim)</label>
      <button className="btn sm danger" onClick={() => api(`/explainer/music/${t.id}`, {method: 'DELETE'}).then(onChange)}>Remove</button></div>
    {err ? <div className="small" style={{color: 'var(--bad)'}}>{err}</div> : null}
  </div>;
}

function PromptTemplate() {
  const [d, setD] = useState<any>(null);
  const [text, setText] = useState('');
  const [msg, setMsg] = useState('');
  useEffect(() => { api('/explainer/prompt-template').then(r => { setD(r); setText(r.template); }); }, []);
  if (!d) return null;
  const save = (t: string) => api('/explainer/prompt-template', {method: 'PUT', body: {template: t}}).then(r => { setText(r.template); setMsg('Saved. New prompts use it.'); }).catch(e => setMsg(e.message));
  return <div className="stack">
    <p className="sub">The prompt the dashboard builds for ChatGPT from your idea. The placeholders are filled in from the live library:
      {' '}{d.placeholders.map((p: string) => <code key={p} className="mono small">{p} </code>)}</p>
    <textarea className="mono small" style={{minHeight: 420, width: '100%'}} value={text} onChange={e => setText(e.target.value)} />
    <div className="row"><button className="btn primary" onClick={() => save(text)}>Save template</button>
      <button className="btn" onClick={() => setText(d.default)}>Load the default</button>{msg ? <span className="small muted">{msg}</span> : null}</div>
  </div>;
}
