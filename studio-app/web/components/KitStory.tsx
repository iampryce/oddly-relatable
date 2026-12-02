'use client';
// Make a short with the pose-sheet renderer (the only render path on the Explainer page). ONE copy (the prompt built from the approved characters'
// poses, the face's emotions and the kit's sets) and ONE paste (ChatGPT's answer, checked on the spot: near misses are fixed with a plain note,
// the rest comes with a ready-made fix-it prompt). Then the cast list from the story (approved / make its poses), music picked from the story's
// mood, the free preview, and Approve or Redo.
import {useEffect, useRef, useState} from 'react';
import {api, ApiError} from '@/lib/api';
import {copyText} from '@/lib/clipboard';
import {CopyFallback} from '@/components/CopyFallback';
import {PoseSheetPanel} from '@/components/PoseSheet';
import Link from 'next/link';
import {Channel, channelHandles, moveConfirmText, noHandlesNote} from '@/lib/channels';
import {APPROVED_NOTE, CastRow, KitCharacter, KitCheck, KitRender, MissingPose, MusicTrack, checkStatus, customSlug, makePosesLabel, missingChoiceLabel,
  pickTrack, renderBusy, renderButton, renderStatus} from '@/lib/kitstory';

export function KitStory({idea, intake, shortId, channel, onApproved}: {idea: string; intake?: string | null; shortId?: string; channel?: Channel | null; onApproved?: () => void}) {
  const [chars, setChars] = useState<KitCharacter[] | null>(null);
  const [answer, setAnswer] = useState('');
  const [check, setCheck] = useState<KitCheck | null>(null);
  const [render, setRender] = useState<KitRender | null>(null);
  const [msg, setMsg] = useState('');
  const [choices, setChoices] = useState<Record<string, string>>({});          // {plain-words pose: the pose to use}
  const [newPose, setNewPose] = useState<MissingPose | null>(null);
  const [created, setCreated] = useState<Record<string, number>>({});           // new character name -> saved id
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [track, setTrack] = useState<number | null>(null);                      // the picked track (null: no music)
  const [tried, setTried] = useState<number[]>([]);
  const [changing, setChanging] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [approvedAt, setApprovedAt] = useState<string | null>(null);
  const [redoing, setRedoing] = useState(false);
  const [change, setChange] = useState('');
  const [others, setOthers] = useState<Channel[]>([]);
  const [moveTo, setMoveTo] = useState<Channel | null>(null);
  const [manual, setManual] = useState<{text: string; label: string} | null>(null);
  const [err, setErr] = useState('');
  const audio = useRef<HTMLAudioElement | null>(null);
  const fail = (e: unknown) => setErr(e instanceof ApiError ? e.message : 'Something went wrong');
  const cid = chars?.[0]?.id ?? null;                                           // the prompt and the check run against the first approved character; every approved one is in the prompt

  const loadChars = () => api('/explainer/posekit/characters').then((r: KitCharacter[]) => setChars(r)).catch(e => setErr(e.message));
  useEffect(() => { loadChars(); }, []);
  useEffect(() => { api('/explainer/channels').then((r: Channel[]) => setOthers(r.filter(c => c.id !== channel?.id))).catch(() => {}); }, [channel?.id]);
  useEffect(() => { api('/explainer/music').then((r: any) => setTracks((r.tracks || []).filter((t: any) => !t.claimed))).catch(() => {}); }, []);
  // the studio picks the music from the story's mood as soon as a story passes the check
  const mood = check?.story?.music_mood as string | undefined;
  useEffect(() => { if (check?.ok) { const t = pickTrack(tracks, mood); setTrack(t ? t.id : null); setTried(t ? [t.id] : []); } }, [check?.ok, mood, tracks.length]); // eslint-disable-line react-hooks/exhaustive-deps
  // a finished story pasted on Home goes straight to the check
  useEffect(() => {
    if (intake !== 'story' || !shortId || !cid || answer) return;
    try {
      const t = sessionStorage.getItem(`kit-paste-${shortId}`);
      if (t) { setAnswer(t); api('/explainer/posekit/validate', {body: {saved_id: cid, text: t}}).then(setCheck).catch(fail); }
    } catch { /* nothing stored */ }
  }, [intake, shortId, cid]); // eslint-disable-line react-hooks/exhaustive-deps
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
    setErr(''); setRender(null); setApprovedAt(null);
    try { setCheck(await api('/explainer/posekit/validate', {body: {saved_id: cid, text: answer, choices: c}})); } catch (e) { fail(e); }
  };
  const useClosest = async () => {
    const c = {...choices}; for (const m of check?.missing_poses || []) c[m.word] = c[m.word] || m.closest;
    setChoices(c); await doCheck(c);
  };
  const makePoses = async (r: CastRow) => {
    setErr('');
    try { const x = await api('/explainer/posekit/characters/create', {body: {name: r.name, look: r.look}}); setCreated(c => ({...c, [r.name]: x.id})); } catch (e) { fail(e); }
  };
  const drawNewPose = async (m: MissingPose, description: string) => {
    const who = (chars || []).find(c => c.name.toLowerCase() === m.who.toLowerCase()) || chars?.[0];
    setNewPose(null);
    try {
      await api(`/explainer/characters/saved/${who!.id}/posesheet/custom`, {body: {name: m.word, description, confirm_usd: 0.04}});
      setMsg('Drawing the new pose… check again when it is done.');
    } catch (e) { fail(e); }
  };
  const doRender = async () => {
    setErr(''); setApprovedAt(null); setRedoing(false); setPlaying(false);
    try { const r = await api('/explainer/posekit/render', {body: {saved_id: cid, story: check!.story, choices, music_track_id: track || undefined, short_id: shortId ? Number(shortId) : undefined}}); setRender({job: r.job, status: 'queued', progress: {}, error: '', url: null}); } catch (e) { fail(e); }
  };
  const approve = async () => {
    setErr('');
    try { const r = await api(`/explainer/posekit/renders/${render!.job}/approve`, {body: {short_id: Number(shortId)}}); setApprovedAt(r.approved_at); onApproved?.(); } catch (e) { fail(e); }
  };
  const redo = async () => {
    setErr('');
    try {
      const r = await api('/explainer/posekit/change-prompt', {body: {saved_id: cid, story: check!.story, change}});
      await copy(r.prompt, 'Change prompt copied. Paste it into ChatGPT, then paste its new answer in the box at the top.');
      setAnswer(''); setCheck(null); setRender(null); setApprovedAt(null); setRedoing(false); setChange('');
    } catch (e) { fail(e); }
  };
  const move = async (to: Channel) => {
    setErr('');
    try { await api(`/explainer/shorts/${shortId}/channel`, {body: {channel_id: to.id, confirm_channel: to.name}}); window.location.reload(); } catch (e) { fail(e); }
  };
  const togglePlay = () => {
    const a = audio.current; if (!a || track == null) return;
    if (playing) { a.pause(); setPlaying(false); } else { a.src = `/api/explainer/music/${track}/audio`; a.play().then(() => setPlaying(true)).catch(() => setErr('The browser would not play the track.')); }
  };
  const change_track = (id: number | null) => { audio.current?.pause(); setPlaying(false); setTrack(id); if (id != null) setTried(t => [...t, id]); setChanging(false); };
  const nextTrack = () => { const t = pickTrack(tracks, mood, tried); change_track(t ? t.id : null); };

  if (!chars) return err ? <div className="alert bad small">{err}</div> : <p className="muted small">Loading…</p>;
  if (!chars.length) return <p className="small muted">No character has an approved pose sheet yet. Make one in Library › Characters (name and one line of look, then its poses), approve it, and it shows up here.</p>;
  const btn = renderButton(check, render);
  const done = render?.status === 'succeeded' && !!render.url;
  const trackName = tracks.find(t => t.id === track)?.title;
  return <div className="stack">
    {intake === 'concept' ? <p className="small muted" style={{margin: 0}}>Your story is in the prompt exactly as you wrote it; ChatGPT only converts it to the video format.</p> : null}
    {intake === 'story' ? <p className="small muted" style={{margin: 0}}>You pasted a finished story: it is checked below, no ChatGPT step needed.</p> : null}
    <div className="row"><button className="btn primary" disabled={!cid} onClick={copyPrompt}>Copy prompt for ChatGPT</button>{msg ? <span className="small muted">{msg}</span> : null}</div>
    <textarea className="mono small" value={answer} onChange={e => { setAnswer(e.target.value); setCheck(null); }} style={{minHeight: 120}}
      placeholder="Paste ChatGPT's whole answer here" />
    <div className="row"><button className="btn" disabled={!answer.trim()} onClick={() => doCheck()}>Check the answer</button>
      <span className={`small ${check && !check.ok ? '' : 'muted'}`}>{checkStatus(check)}</span></div>
    {check?.notes.length ? <ul className="small muted" style={{margin: 0, paddingLeft: 18}}>{check.notes.map((n, i) => <li key={i}>{n}</li>)}</ul> : null}

    {check?.cast?.length ? <div className="stack" aria-label="Cast">
      <b className="small">Cast</b>
      {check.cast.map(r => <div key={r.name} className="card stack small" style={{padding: 10}}>
        <div className="row" style={{gap: 10, alignItems: 'center'}}>
          <div style={{width: 40, height: 60, background: '#f2f2f2', borderRadius: 6, overflow: 'hidden', flex: 'none'}}>
            {r.thumb ? <img src={r.thumb} alt={`${r.name}, stand pose`} style={{width: '100%', height: '100%', objectFit: 'contain'}} /> : null}</div>
          <div style={{flex: 1, minWidth: 0}}><b>{r.state === 'approved' ? '✓ ' : ''}{r.name}</b>
            <div className="muted">{r.state === 'approved' ? 'Poses approved' : r.state === 'needs_approval' ? 'Poses not approved yet' : 'New character'}{r.look ? ` · ${r.look}` : ''}</div></div>
        </div>
        {r.state === 'new' && !created[r.name] ? <div className="row"><button className="btn sm primary" onClick={() => makePoses(r)}>{makePosesLabel(r)}</button>
          <span className="muted">You confirm the price on the next step.</span></div> : null}
        {r.state === 'needs_approval' && r.saved_id ? <PoseSheetPanel savedId={r.saved_id} onApproved={() => { loadChars(); if (answer.trim()) doCheck(); }} /> : null}
        {r.state === 'new' && created[r.name] ? <PoseSheetPanel savedId={created[r.name]} onApproved={() => { loadChars(); if (answer.trim()) doCheck(); }} /> : null}
      </div>)}
    </div> : null}

    {check?.missing_poses?.length ? <div className="stack">{check.missing_poses.map(m => <div key={m.word} className="card stack small" style={{padding: 10}}>
      <b>Beat {m.beat}: "{m.word}"</b>
      <label className="check"><input type="radio" name={`mp-${m.word}`} checked={(choices[m.word] ?? m.closest) === m.closest} onChange={() => setChoices({...choices, [m.word]: m.closest})} />{missingChoiceLabel(m, 'closest')}</label>
      <label className="check"><input type="radio" name={`mp-${m.word}`} checked={choices[m.word] === customSlug(m.word)} onChange={() => { setChoices({...choices, [m.word]: customSlug(m.word)}); setNewPose(m); }} />{missingChoiceLabel(m, 'new')}</label>
    </div>)}
      <div className="row"><button className="btn sm primary" onClick={useClosest}>Apply and check again</button></div></div> : null}
    {check && !check.ok ? (() => {
      const shown = check.flags.filter(f => !f.message.startsWith('choose how to draw') && !/no approved pose sheet/.test(f.message));   // the cast list above already says it
      return shown.length ? <div className="stack">
        {shown.map((f, i) => <div key={i} className="alert bad small">{f.message}</div>)}
        {check.fix_prompt ? <div className="row"><button className="btn sm" onClick={() => copy(check.fix_prompt!, 'Fix-it prompt copied. Paste it into ChatGPT.')}>Copy the fix-it prompt</button></div> : null}
      </div> : null;
    })() : null}

    <div className="stack small" aria-label="Music">
      <b>Music</b>
      {check?.ok ? <>
        <div className="row" style={{alignItems: 'center'}}><span>{track == null ? 'No music' : trackName || 'Picked for the story'}{track != null && mood ? <span className="muted"> · mood: {mood}</span> : null}</span>
          {track != null ? <button className="btn sm" onClick={togglePlay}>{playing ? '❚❚ Stop' : 'Try ▶'}</button> : null}
          <button className="btn sm" onClick={() => setChanging(!changing)}>Change</button></div>
        {changing ? <div className="row"><select value={track ?? ''} onChange={e => change_track(e.target.value ? Number(e.target.value) : null)}>
          <option value="">No music</option>{tracks.map(t => <option key={t.id} value={t.id}>{t.title}{t.artist ? ` · ${t.artist}` : ''}</option>)}</select>
          <button className="btn sm" onClick={nextTrack}>Next suggestion</button></div> : null}
        <span className="muted">Picked from the library by the story's mood; the library's licence rules apply.</span>
      </> : <div className="muted">Picked from the story's mood once the answer passes the check.</div>}
      <audio ref={audio} onEnded={() => setPlaying(false)} preload="none" />
    </div>

    <div className="row"><button className="btn primary" disabled={btn.disabled} onClick={doRender}>{btn.label}</button>
      <span className="small muted">{renderStatus(render)}</span></div>
    {render?.url ? <video key={render.url} src={render.url} poster={render.poster || undefined} controls playsInline preload="metadata" style={{maxHeight: 520, borderRadius: 8}} /> : null}

    {done ? <div className="stack" aria-label="Approve">
    {channel ? <div className="card stack" aria-label="Channel" style={{padding: 14, borderWidth: 2}}>
      <div className="small muted">This video posts to</div>
      <div style={{fontSize: 24, fontWeight: 700}}>{channel.name}</div>
      {channelHandles(channel).map(h => <div key={h} className="small">{h}</div>)}
      {noHandlesNote(channel) ? <div className="small" style={{color: 'var(--warn)'}}>{noHandlesNote(channel)} <Link href="/settings#channels">Set the handles</Link></div> : null}
      {others.length ? <details><summary className="small muted">Move to another channel</summary>
        <div className="stack" style={{marginTop: 8}}>{others.map(o => <button key={o.id} className="btn sm" onClick={() => setMoveTo(o)}>Move to {o.name}…</button>)}</div></details> : null}
    </div> : null}

      {approvedAt ? <div className="alert good small"><div>{APPROVED_NOTE}</div>
        <div style={{marginTop: 8}}><a className="btn sm" href={render!.url!} download={render!.file_name || undefined}>Download the video</a></div></div>
        : <div className="row"><button className="btn primary" onClick={approve}>Approve</button>
          <button className="btn" onClick={() => setRedoing(!redoing)}>Redo</button>
          <span className="small muted">Approve saves it to All Explainers. Redo asks ChatGPT for a changed story.</span></div>}
      {approvedAt ? <div className="row"><button className="btn sm" onClick={() => setRedoing(!redoing)}>Redo it anyway</button></div> : null}
      {redoing ? <div className="stack"><label className="field small"><b>What should change?</b>
        <textarea value={change} onChange={e => setChange(e.target.value)} placeholder="e.g. make the ending funnier, Mia sits earlier" style={{minHeight: 70}} /></label>
        <div className="row"><button className="btn primary" disabled={!change.trim()} onClick={redo}>Copy the change prompt for ChatGPT</button>
          <button className="btn" onClick={() => setRedoing(false)}>Cancel</button></div></div> : null}
    </div> : null}

    {moveTo ? <div className="bsheet-backdrop" onClick={() => setMoveTo(null)}><div className="bsheet stack" role="dialog" aria-label="Move to another channel" onClick={e => e.stopPropagation()}>
      <b>Move to {moveTo.name}?</b><span className="small">{moveConfirmText(moveTo)}</span>
      <span className="row"><button className="btn primary" onClick={() => move(moveTo)}>Yes, move it to {moveTo.name}</button><button className="btn" onClick={() => setMoveTo(null)}>Cancel</button></span>
    </div></div> : null}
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
