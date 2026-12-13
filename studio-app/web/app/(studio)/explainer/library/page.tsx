'use client';
// The Explainer library: Sets (drawn sets and uploaded backgrounds, each with a preview), Characters (name + one look line,
// pose sheet made once with the price shown, review, approve; archived ones are hidden, not deleted), Music (manual upload with the
// licence rules) and the ChatGPT prompt template.
import Link from 'next/link';
import {useSearchParams} from 'next/navigation';
import {Suspense, useEffect, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {RISK_TONE, Track, defaultPlatforms, fmtSeconds, trackFormErrors} from '@/lib/explainer';
import {Waveform} from '@/components/ExplainerParts';
import {PoseSheetPanel} from '@/components/PoseSheet';
import {ErrorBox} from '@/components/ui';

const TABS = [['characters', 'Characters'], ['sets', 'Sets'], ['music', 'Music']] as const;

export default function LibraryPage() {
  return <Suspense fallback={null}><Library /></Suspense>;
}

function Library() {
  const q = useSearchParams();
  const [tab, setTab] = useState<string>(q.get('tab') || 'characters');
  return (
    <>
      <div className="spread"><h1>Library</h1><span className="row small"><Link className="btn sm" href="/voiced/library">Voiced Skit library</Link><Link className="btn sm" href="/explainer">All Explainers</Link></span></div>
      <div className="tabs">{TABS.map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
      {tab === 'sets' ? <Sets /> : tab === 'characters' ? <Characters /> : <Music />}
    </>
  );
}

function Sets() {
  const [sets, setSets] = useState<any[] | null>(null);
  useEffect(() => { api('/explainer/posekit/sets').then(setSets).catch(() => setSets([])); }, []);
  return <div className="stack">
    <p className="sub">The sets the studio draws. A story names one (or the studio picks the nearest); characters sit on its seats and walk its floor.</p>
    {sets === null ? <p className="muted small">Loading…</p> : <div className="grid cols-3">{sets.map((x: any) => (
      <div key={x.id} className="card stack"><img src={x.preview} alt={x.label} style={{width: '100%', borderRadius: 6}} />
        <div><b>{x.label}</b><br /><span className="small muted">{(x.tags || []).join(' · ')}</span></div></div>))}</div>}
  </div>;
}

// A new character from ONE line of look (hair, an accessory, a colour accent): the pose sheet is then made once, with the price on the button.
function NewFromLook({onCreated}: {onCreated: () => void}) {
  const [name, setName] = useState('');
  const [look, setLook] = useState('');
  const [made, setMade] = useState<{id: number; name: string; notes: string[]} | null>(null);
  const [err, setErr] = useState('');
  const create = async () => {
    setErr('');
    try { const r = await api('/explainer/posekit/characters/create', {body: {name, look}}); setMade(r); onCreated(); }
    catch (e: any) { setErr(e.message || 'Could not create it'); }
  };
  return <section className="card stack" aria-label="New character from a look">
    <h2 style={{margin: 0}}>New character</h2>
    <p className="small muted" style={{margin: 0}}>A name and ONE line of look: hair, an accessory, a colour. For example "tall, short black hair, round glasses". Then its pose sheet is drawn once (the price shows on the button) and every video reuses it.</p>
    <label className="field small"><b>Name</b><input value={name} onChange={e => setName(e.target.value)} placeholder="Bo" /></label>
    <label className="field small"><b>Look (one line)</b><input value={look} onChange={e => setLook(e.target.value)} placeholder="tall, short black hair, round glasses" /></label>
    <div className="row"><button className="btn primary" disabled={!name.trim() || !!made} onClick={create}>Create {name.trim() || 'the character'}</button></div>
    {err ? <div className="alert bad small">{err}</div> : null}
    {made ? <div className="stack">{made.notes.map((n, i) => <p key={i} className="small muted" style={{margin: 0}}>{n}</p>)}<PoseSheetPanel savedId={made.id} /></div> : null}
  </section>;
}

function Characters() {
  const [saved, setSaved] = useState<any[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const load = () => api('/explainer/characters/saved').then(setSaved).catch(() => setSaved([]));
  useEffect(() => { load(); }, []);
  const live = (saved || []).filter(c => !c.archived), archived = (saved || []).filter(c => c.archived);
  const setArchived = (id: number, restore: boolean) => api(`/explainer/characters/saved/${id}/archive?restore=${restore}`, {method: 'POST'}).then(load);
  return <div className="stack">
    <p className="sub">ChatGPT suggests a character's look in the story. The studio draws its poses once (price on the button) and reuses them in every video.</p>
    <NewFromLook onCreated={load} />
    <h2>Characters</h2>
    {saved === null ? <p className="muted small">Loading…</p> : !live.length ? <p className="muted small">No characters yet.</p> : live.map(c => <section key={c.id} className="card stack">
      <div className="row" style={{gap: 12, alignItems: 'center'}}>
        <div style={{width: 56, height: 84, background: '#f2f2f2', borderRadius: 6, flex: 'none', overflow: 'hidden'}}>
          {c.thumb ? <img src={c.thumb} alt={`${c.name}, stand pose`} style={{width: '100%', height: '100%', objectFit: 'contain'}} /> : null}</div>
        <div style={{flex: 1, minWidth: 0}}><b>{c.name}</b>
          <div className="small muted">{c.look || 'no look line'}</div>
          <div className="small muted">{c.approved ? 'Poses approved' : 'Poses not approved yet'} · spent ${Number(c.spent_usd || 0).toFixed(2)}</div></div>
      </div>
      <div className="row"><button className="btn sm" onClick={() => setOpen(open === c.id ? null : c.id)}>{open === c.id ? 'Hide poses' : c.approved ? 'Review poses' : 'Make poses'}</button>
        <button className="btn sm" onClick={() => setArchived(c.id, false)}>Archive</button></div>
      {open === c.id ? <PoseSheetPanel savedId={c.id} /> : null}
    </section>)}
    {archived.length ? <details open={showArchived} onToggle={e => setShowArchived((e.target as HTMLDetailsElement).open)}><summary className="small muted">Archived ({archived.length})</summary>
      <div className="stack">{archived.map(c => <div key={c.id} className="row small"><span>{c.name}</span>
        <button className="btn sm" onClick={() => setArchived(c.id, true)}>Restore</button></div>)}</div></details> : null}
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
