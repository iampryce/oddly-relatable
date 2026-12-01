'use client';
// Make a short with the pose-sheet renderer (owner 2026-12-01): pick a character with an approved sheet, COPY the prompt (built from its poses, the
// face's emotions and the kit's sets), PASTE ChatGPT's answer (checked at once: near misses are fixed with a plain note, the rest comes with a
// ready-made fix-it prompt), then render the preview ($0). One copy, one paste.
import {useEffect, useState} from 'react';
import {api, ApiError} from '@/lib/api';
import {KitCharacter, KitCheck, KitRender, characterLine, checkStatus, renderBusy, renderButton, renderStatus} from '@/lib/kitstory';

export function KitStory({idea, intake, shortId}: {idea: string; intake?: string | null; shortId?: string}) {
  const [chars, setChars] = useState<KitCharacter[] | null>(null);
  const [cid, setCid] = useState<number | null>(null);
  const [answer, setAnswer] = useState('');
  const [check, setCheck] = useState<KitCheck | null>(null);
  const [render, setRender] = useState<KitRender | null>(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const fail = (e: unknown) => setErr(e instanceof ApiError ? e.message : 'Something went wrong');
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
  const copy = async (text: string, what: string) => { try { await navigator.clipboard.writeText(text); setMsg(what); setTimeout(() => setMsg(''), 2500); } catch { setMsg('Copy failed: select the text and copy it'); } };
  const copyPrompt = async () => {
    setErr('');
    try { const r = await api('/explainer/posekit/prompt', {body: {saved_id: cid, idea, mode: intake === 'concept' ? 'concept' : 'idea'}}); await copy(r.prompt, 'Prompt copied. Paste it into ChatGPT, then paste its answer below.'); } catch (e) { fail(e); }
  };
  const doCheck = async () => { setErr(''); setRender(null); try { setCheck(await api('/explainer/posekit/validate', {body: {saved_id: cid, text: answer}})); } catch (e) { fail(e); } };
  const doRender = async () => {
    setErr('');
    try { const r = await api('/explainer/posekit/render', {body: {saved_id: cid, story: check!.story}}); setRender({job: r.job, status: 'queued', progress: {}, error: '', url: null}); } catch (e) { fail(e); }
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
    <div className="row"><button className="btn" disabled={!answer.trim()} onClick={doCheck}>Check the answer</button>
      <span className={`small ${check && !check.ok ? '' : 'muted'}`}>{checkStatus(check)}</span></div>
    {check?.notes.length ? <ul className="small muted" style={{margin: 0, paddingLeft: 18}}>{check.notes.map((n, i) => <li key={i}>{n}</li>)}</ul> : null}
    {check && !check.ok ? <div className="stack">
      {check.flags.map((f, i) => <div key={i} className="alert bad small">{f.message}</div>)}
      {check.fix_prompt ? <div className="row"><button className="btn sm" onClick={() => copy(check.fix_prompt!, 'Fix-it prompt copied. Paste it into ChatGPT.')}>Copy the fix-it prompt</button></div> : null}
    </div> : null}
    <div className="row"><button className="btn primary" disabled={btn.disabled} onClick={doRender}>{btn.label}</button>
      <span className="small muted">{renderStatus(render)}</span></div>
    {render?.url ? <video src={render.url} controls playsInline style={{maxHeight: 520, borderRadius: 8}} /> : null}
    {err ? <div className="alert bad small">{err}</div> : null}
  </div>;
}
