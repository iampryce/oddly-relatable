'use client';
// Make a short with the pose-sheet renderer (owner 2026-12-01): pick a character with an approved sheet, COPY the prompt (built from its poses, the
// face's emotions and the kit's sets), PASTE ChatGPT's answer (checked at once: near misses are fixed with a plain note, the rest comes with a
// ready-made fix-it prompt), then render the preview ($0). One copy, one paste.
import {useEffect, useState} from 'react';
import {api, ApiError} from '@/lib/api';
import {copyText} from '@/lib/clipboard';
import {CopyFallback} from '@/components/CopyFallback';
import {PoseSheetPanel} from '@/components/PoseSheet';
import {KitCharacter, KitCheck, KitRender, MissingPose, characterLine, checkStatus, customSlug, missingChoiceLabel, renderBusy, renderButton, renderStatus} from '@/lib/kitstory';

export function KitStory({idea, intake, shortId}: {idea: string; intake?: string | null; shortId?: string}) {
  const [chars, setChars] = useState<KitCharacter[] | null>(null);
  const [cid, setCid] = useState<number | null>(null);
  const [answer, setAnswer] = useState('');
  const [check, setCheck] = useState<KitCheck | null>(null);
  const [render, setRender] = useState<KitRender | null>(null);
  const [msg, setMsg] = useState('');
  const [choices, setChoices] = useState<Record<string, string>>({});          // {plain-words pose: the pose to use}
  const [newPose, setNewPose] = useState<MissingPose | null>(null);
  const [created, setCreated] = useState<Record<string, number>>({});           // new character name -> saved id
  const [tracks, setTracks] = useState<{id: number; title: string; artist?: string; claimed?: boolean; moods?: string[]}[]>([]);
  const [track, setTrack] = useState<number | ''>('');
  const [manual, setManual] = useState<{text: string; label: string} | null>(null);
  const [err, setErr] = useState('');
  const fail = (e: unknown) => setErr(e instanceof ApiError ? e.message : 'Something went wrong');
  useEffect(() => { api('/explainer/music').then((r: any) => setTracks((r.tracks || []).filter((t: any) => !t.claimed))).catch(() => {}); }, []);
  useEffect(() => { api('/explainer/posekit/characters').then((r: KitCharacter[]) => { setChars(r); if (r.length) setCid(r[0].id); }).catch(e => setErr(e.message)); }, []);
  // a finished story pasted on Home goes straight to the check
  useEffect(() => {
    if (intake !== 'story' || !shortId || !chars?.length || !cid || answer) return;
    try {
      const t = sessionStorage.getItem(`kit-paste-${shortId}`);
      if (t) { setAnswer(t); api('/explainer/posekit/validate', {body: {saved_id: cid, text: t}}).then(setCheck).catch(fail); }
    } catch { /* nothing stored */ }
  }, [intake, shortId, chars, cid]); // eslint-disable-line react-hooks/exhaustive-deps
  const busy = renderBusy(render);
  useEffect(() => {
    if (!busy || !render) return;
    const t = setInterval(() => api(`/explainer/posekit/renders/${render.job}`).then(setRender).catch(() => {}), 3000);
    return () => clearInterval(t);
  }, [busy, render?.job]); // eslint-disable-line react-hooks/exhaustive-deps
  const copy = async (text: string, what: string) => {
    if (await copyText(text)) { setManual(null); setMsg(what); setTimeout(() => setMsg(''), 2500); } else setManual({text, label: what.replace(/ copied\.?.*$/, '')});
  };
  const copyPrompt = async () => {
    setErr('');
    try { const r = await api('/explainer/posekit/prompt', {body: {saved_id: cid, idea, mode: intake === 'concept' ? 'concept' : 'idea'}}); await copy(r.prompt, 'Prompt copied. Paste it into ChatGPT, then paste its answer below.'); } catch (e) { fail(e); }
  };
  const doCheck = async (c: Record<string, string> = choices) => {
    setErr(''); setRender(null);
    try { setCheck(await api('/explainer/posekit/validate', {body: {saved_id: cid, text: answer, choices: c}})); } catch (e) { fail(e); }
  };
  const useClosest = async () => {
    const c = {...choices}; for (const m of check?.missing_poses || []) c[m.word] = c[m.word] || m.closest;
    setChoices(c); await doCheck(c);
  };
  const createChar = async (n: {name: string; look: string}) => {
    try { const r = await api('/explainer/posekit/characters/create', {body: n}); setCreated(x => ({...x, [n.name]: r.id})); } catch (e) { fail(e); }
  };
  const drawNewPose = async (m: MissingPose, description: string) => {
    const who = (chars || []).find(c => c.name.toLowerCase() === m.who.toLowerCase()) || (chars || []).find(c => c.id === cid);
    setNewPose(null);
    try {
      await api(`/explainer/characters/saved/${who!.id}/posesheet/custom`, {body: {name: m.word, description, confirm_usd: 0.04}});
      setMsg('Drawing the new pose… check again when it is done.');
    } catch (e) { fail(e); }
  };
  const doRender = async () => {
    setErr('');
    try { const r = await api('/explainer/posekit/render', {body: {saved_id: cid, story: check!.story, choices, music_track_id: track || undefined, short_id: shortId ? Number(shortId) : undefined}}); setRender({job: r.job, status: 'queued', progress: {}, error: '', url: null}); } catch (e) { fail(e); }
  };
  if (!chars) return err ? <div className="alert bad small">{err}</div> : <p className="muted small">Loading…</p>;
  if (!chars.length) return <p className="small muted">No character has an approved pose sheet yet. Make one in Library › Characters › Pose sheet, approve it, and it shows up here.</p>;
  const btn = renderButton(check, render);
  return <div className="stack">
    {intake === 'concept' ? <p className="small muted" style={{margin: 0}}>Your story is in the prompt exactly as you wrote it; ChatGPT only converts it to the video format.</p> : null}
    {intake === 'story' ? <p className="small muted" style={{margin: 0}}>You pasted a finished story: it is checked below, no ChatGPT step needed.</p> : null}
    <label className="field"><b>Character</b>
      <select value={cid ?? ''} onChange={e => { setCid(Number(e.target.value)); setCheck(null); setRender(null); }}>
        {chars.map(c => <option key={c.id} value={c.id}>{characterLine(c)}</option>)}</select></label>
    <div className="row"><button className="btn primary" disabled={!cid} onClick={copyPrompt}>Copy prompt for ChatGPT</button>{msg ? <span className="small muted">{msg}</span> : null}</div>
    <textarea className="mono small" value={answer} onChange={e => { setAnswer(e.target.value); setCheck(null); }} style={{minHeight: 120}}
      placeholder="Paste ChatGPT's whole answer here" />
    <div className="row"><button className="btn" disabled={!answer.trim()} onClick={() => doCheck()}>Check the answer</button>
      <span className={`small ${check && !check.ok ? '' : 'muted'}`}>{checkStatus(check)}</span></div>
    {check?.notes.length ? <ul className="small muted" style={{margin: 0, paddingLeft: 18}}>{check.notes.map((n, i) => <li key={i}>{n}</li>)}</ul> : null}
    {check?.missing_poses?.length ? <div className="stack">{check.missing_poses.map(m => <div key={m.word} className="card stack small" style={{padding: 10}}>
      <b>Beat {m.beat}: "{m.word}"</b>
      <label className="check"><input type="radio" name={`mp-${m.word}`} checked={(choices[m.word] ?? m.closest) === m.closest} onChange={() => setChoices({...choices, [m.word]: m.closest})} />{missingChoiceLabel(m, 'closest')}</label>
      <label className="check"><input type="radio" name={`mp-${m.word}`} checked={choices[m.word] === customSlug(m.word)} onChange={() => { setChoices({...choices, [m.word]: customSlug(m.word)}); setNewPose(m); }} />{missingChoiceLabel(m, 'new')}</label>
    </div>)}
      <div className="row"><button className="btn sm primary" onClick={useClosest}>Apply and check again</button></div></div> : null}
    {check?.new_characters?.length ? <div className="stack">{check.new_characters.map(n => <div key={n.name} className="card stack small" style={{padding: 10}}>
      <b>{n.name}</b> <span className="muted">{n.look || 'no look given'}</span>
      {created[n.name] ? <PoseSheetPanel savedId={created[n.name]} /> : <button className="btn sm primary" onClick={() => createChar(n)}>Create {n.name} and make its poses</button>}
    </div>)}
      <div className="row"><button className="btn sm" onClick={() => doCheck()}>Check again</button><span className="small muted">After you approve the new sheet.</span></div></div> : null}
    {check && !check.ok ? <div className="stack">
      {check.flags.filter(f => !f.message.startsWith('choose how to draw')).map((f, i) => <div key={i} className="alert bad small">{f.message}</div>)}
      {check.fix_prompt ? <div className="row"><button className="btn sm" onClick={() => copy(check.fix_prompt!, 'Fix-it prompt copied. Paste it into ChatGPT.')}>Copy the fix-it prompt</button></div> : null}
    </div> : null}
    <label className="field small"><b>Music</b> <span className="muted">(optional; the library's licence rules apply)</span>
      <select value={track} onChange={e => setTrack(e.target.value ? Number(e.target.value) : '')}>
        <option value="">No music</option>{tracks.map(t => <option key={t.id} value={t.id}>{t.title}{t.artist ? ` · ${t.artist}` : ''}</option>)}</select></label>
    <div className="row"><button className="btn primary" disabled={btn.disabled} onClick={doRender}>{btn.label}</button>
      <span className="small muted">{renderStatus(render)}</span></div>
    {render?.url ? <video src={render.url} controls playsInline style={{maxHeight: 520, borderRadius: 8}} /> : null}
    {newPose ? <div className="bsheet-backdrop" onClick={() => setNewPose(null)}><div className="bsheet stack" role="dialog" aria-label="Draw a new pose" onClick={e => e.stopPropagation()}>
      <b>Draw a new pose?</b><span className="small">"{newPose.word}" for {newPose.who}. It costs about $0.04, counted inside the character's $1.50 limit. The sheet needs approving again.</span>
      <NewPoseForm word={newPose.word} onGo={d => drawNewPose(newPose, d)} onCancel={() => setNewPose(null)} />
    </div></div> : null}
    {manual ? <CopyFallback text={manual.text} label={manual.label} onClose={() => setManual(null)} /> : null}
    {err ? <div className="alert bad small">{err}</div> : null}
  </div>;
}


function NewPoseForm({word, onGo, onCancel}: {word: string; onGo: (description: string) => void; onCancel: () => void}) {
  const [d, setD] = useState(word);
  return <><label className="field small"><b>Describe the pose</b><input value={d} onChange={e => setD(e.target.value)} /></label>
    <span className="row"><button className="btn primary" disabled={!d.trim()} onClick={() => onGo(d.trim())}>Yes, draw it · $0.04</button>
      <button className="btn" onClick={onCancel}>Cancel</button></span></>;
}
