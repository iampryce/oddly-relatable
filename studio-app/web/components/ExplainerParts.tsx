'use client';
// Explainer Shorts building blocks: the character card (live preview drawn by the server, the spec editor with its
// flags, save for reuse), the set picker with previews and the music waveform.
import {useEffect, useState} from 'react';
import {PoseSheetPanel} from '@/components/PoseSheet';
import {api, ApiError} from '@/lib/api';
import {waveformPath} from '@/lib/explainer';
import {HeadsView, headsButton, headsConfirmText, headsErrorText, headsStatus} from '@/lib/heads';

export function Waveform({peaks, w = 240, h = 36}: {peaks: number[]; w?: number; h?: number}) {
  return <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden style={{display: 'block'}}>
    <path d={waveformPath(peaks, w, h)} stroke="currentColor" strokeWidth={Math.max(0.6, (w / Math.max(1, peaks.length)) * 0.7)} opacity={0.7} />
  </svg>;
}

// The character drawn by the code engine (POST, so the picture follows unsaved edits).
export function CharacterPreview({spec, set = 'plain', emotion = 'calm', width = 270}: {spec: any; set?: string; emotion?: string; width?: number}) {
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState('');
  const key = JSON.stringify([spec, set, emotion]);
  useEffect(() => {
    let alive = true, made: string | null = null;
    const t = setTimeout(async () => {
      try {
        const res = await fetch('/api/explainer/characters/preview', {method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json'}, body: JSON.stringify({spec, set, emotion})});
        if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || res.statusText); }
        made = URL.createObjectURL(await res.blob());
        if (alive) { setUrl(made); setErr(''); }
      } catch (e: any) { if (alive) setErr(e.message); }
    }, 250);
    return () => { alive = false; clearTimeout(t); if (made) URL.revokeObjectURL(made); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div style={{width}}>
    {url ? <img src={url} alt="character preview" style={{width: '100%', borderRadius: 8, display: 'block'}} />
      : <div className="frame-ph" style={{width: '100%', aspectRatio: '9 / 8'}} />}
    {err ? <div className="small" style={{color: 'var(--bad)'}}>{err}</div> : null}
  </div>;
}


// The faces of a saved character: one plain status, one button with the price, a confirm step before any money is spent, live
// progress while the faces are made, then the finished faces. Technical details are tucked into "Details".
export function HeadsPanel({savedId}: {savedId: number}) {
  const [v, setV] = useState<HeadsView | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [err, setErr] = useState('');
  const load = () => api(`/explainer/characters/saved/${savedId}/heads`).then(setV).catch(e => setErr(e.message));
  useEffect(() => { load(); }, [savedId]); // eslint-disable-line react-hooks/exhaustive-deps
  const busy = !!v?.job && (v.job.status === 'queued' || v.job.status === 'running');
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [busy, savedId]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!v) return err ? <div className="small" style={{color: 'var(--bad)'}}>{err}</div> : null;
  const btn = headsButton(v);
  const start = async () => {
    setErr(''); setConfirming(false);
    try { setV(await api(`/explainer/characters/saved/${savedId}/heads`, {body: {confirm_usd: v.price_usd}})); }
    catch (e) { setErr(headsErrorText(e instanceof ApiError ? e.message : 'Could not start')); }
  };
  const failed = v.job?.status === 'failed' ? headsErrorText(v.job.error || 'The last try failed.') : '';
  return <div className="card stack" style={{marginTop: 8}}>
    <div className="spread"><div><b>Faces</b> <span className="small muted">{headsStatus(v)}</span></div>
      {!confirming ? <button className="btn sm primary" disabled={btn.disabled} title={btn.why} onClick={() => setConfirming(true)}>{btn.label}</button> : null}</div>
    {btn.why && btn.disabled && !busy && !v.ready ? <div className="small muted">{btn.why}</div> : null}
    {confirming ? <div className="alert small stack"><span>{headsConfirmText(v)}</span>
      <span className="row"><button className="btn sm primary" onClick={start}>Yes, make them · ${v.price_usd.toFixed(2)}</button>
        <button className="btn sm" onClick={() => setConfirming(false)}>Cancel</button></span></div> : null}
    {v.have.length ? <div className="row" style={{flexWrap: 'wrap', gap: 8}}>{v.have.map(e => <figure key={e} style={{margin: 0, textAlign: 'center'}}>
      <img src={v.images[e]} alt={`${e} face`} width={64} height={64} style={{objectFit: 'contain', background: '#f2f2f2', borderRadius: 6}} />
      <figcaption className="small muted">{e}</figcaption></figure>)}</div> : null}
    {failed ? <div className="alert bad small">{failed}</div> : null}
    {err ? <div className="alert bad small">{err}</div> : null}
    <details><summary className="small muted">Details</summary>
      <div className="small muted">Made with {v.model}. {v.expressions.length} faces: {v.expressions.join(', ')}. Spent so far ${v.spent_usd.toFixed(2)} of the
        ${v.cap_usd.toFixed(2)} limit for this character.</div></details>
  </div>;
}

// A character's spec as JSON with its check (flags) and Save for reuse. onChange gets a valid object only.
export function CharacterEditor({id, spec, onChange, set = 'plain', emotion = 'calm', savedId}: {id: string; spec: any;
    onChange?: (spec: any) => void; set?: string; emotion?: string; savedId?: number}) {
  const [sid, setSid] = useState<number | undefined>(savedId);
  const [text, setText] = useState(JSON.stringify(spec, null, 1));
  const [flags, setFlags] = useState<any[]>([]);
  const [parseErr, setParseErr] = useState('');
  const [saved, setSaved] = useState('');
  useEffect(() => { setText(JSON.stringify(spec, null, 1)); }, [JSON.stringify(spec)]); // eslint-disable-line react-hooks/exhaustive-deps
  const parsed = (() => { try { return JSON.parse(text); } catch { return null; } })();
  useEffect(() => {
    if (!parsed) { setParseErr('Not valid JSON yet.'); return; }
    setParseErr('');
    api('/explainer/characters/check', {body: {spec: parsed}}).then(r => setFlags(r.flags)).catch(() => {});
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    try { const r = await api('/explainer/characters/saved', {body: {name: parsed?.name || id, spec: parsed}}); setSid(r.id); setSaved('Saved to the library. You can now make its faces.'); }
    catch (e) { setSaved(e instanceof ApiError ? e.message : 'Save failed'); }
  };
  return (
    <div className="card" style={{display: 'flex', gap: 16, flexWrap: 'wrap'}}>
      <div><b>{parsed?.name || id}</b> <span className="muted small">({id})</span>
        <CharacterPreview spec={flags.length || !parsed ? spec : parsed} set={set} emotion={emotion} /></div>
      <div style={{flex: 1, minWidth: 260}} className="stack">
        <textarea className="mono small" style={{minHeight: 260, width: '100%'}} value={text} onChange={e => setText(e.target.value)} />
        {parseErr ? <div className="small muted">{parseErr}</div> : null}
        {flags.map((f, i) => <div key={i} className="alert bad small">{f.message}</div>)}
        <div className="row">
          {onChange ? <button className="btn sm primary" disabled={!parsed || !!flags.length} onClick={() => onChange(parsed)}>Use these changes</button> : null}
          <button className="btn sm" disabled={!parsed || !!flags.length} onClick={save}>Save character for reuse</button>
          {saved ? <span className="small muted">{saved}</span> : null}
        </div>
        {sid ? <PoseSheetPanel savedId={sid} /> : null}
        {sid ? <HeadsPanel savedId={sid} /> : null}
      </div>
    </div>
  );
}

export function SetPicker({value, sets, onChange}: {value: string; sets: any[]; onChange: (v: string) => void}) {
  const cur = sets.find(s => s.id === value || (s.aliases || []).includes(value));
  return <div className="row" style={{alignItems: 'flex-start'}}>
    <select value={cur?.id || value} onChange={e => onChange(e.target.value)}>
      {!cur ? <option value={value}>{value} (unknown)</option> : null}
      {sets.map(s => <option key={s.id} value={s.id}>{s.label} ({s.type === 'image' ? 'uploaded' : 'drawn'})</option>)}
    </select>
    {cur ? <img src={cur.preview} alt={cur.label} style={{width: 180, borderRadius: 6}} /> : null}
  </div>;
}
