'use client';
// Home (owner's UX standard, docs/UX-STANDARD.md): one chat-style input. An idea starts an Explainer at its story step; an
// attached recording starts a Remake Audio episode. Below it only the recent active videos, each with one plain status and
// one Continue button. Old and empty items are hidden, never deleted.
import Link from 'next/link';
import {useEffect, useRef, useState} from 'react';
import {useRouter} from 'next/navigation';
import {api, isVideoFile, uploadAudio} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {HomeItem, KIND_LABEL, itemFromEpisode, itemFromFromVideo, itemFromShort, recentItems} from '@/lib/home';
import {KEEP_VIDEO_TEXT, videoSeconds} from '@/components/VideoNotesOptions';
import {SHORT_MAX, SOURCE_LIMIT} from '@/lib/remake';
import {copyText} from '@/lib/clipboard';
import {CopyFallback} from '@/components/CopyFallback';
import {INTAKE_LABEL, INTAKE_NEXT, Intake, detectInput, titleFor} from '@/lib/intake';
import {round1, windowError, windowFrom} from '@/lib/trimWindow';
import {money} from '@/lib/dashboard';

export default function Home() {
  const shorts = useApi<any[]>('/explainer/shorts', 15000);
  const eps = useApi<any[]>('/episodes', 15000);
  const lists = useApi<any[]>('/from-video/projects', 15000);
  const items: HomeItem[] = [...(shorts.data || []).map(s => itemFromShort(s)), ...(eps.data || []).map(e => itemFromEpisode(e)),
    ...(lists.data || []).map(p => itemFromFromVideo(p))];
  const recent = recentItems(items);
  const loading = !shorts.data || !eps.data;
  return (
    <>
      <Make />
      <p className="small muted" style={{textAlign: 'center', marginTop: 8}}><Link href="/kit">Kit studio</Link>: two characters side by side, free to preview.</p>
      <ErrorBox error={shorts.error || eps.error || lists.error} />
      <section aria-label="Recent videos" className="stack" style={{marginTop: 24}}>
        <h2 style={{margin: 0}}>Your videos</h2>
        {loading ? <p className="muted">Loading…</p> : !recent.length ? <p className="muted">Nothing in progress. Type an idea above to start.</p>
          : <div className="card home-list">{recent.map(i => <Row key={i.key} item={i} />)}</div>}
      </section>
    </>
  );
}

// One video: its title, what kind it is, ONE plain status, and the one main button.
function Row({item}: {item: HomeItem}) {
  return (
    <div className="home-row">
      <div className="home-row-text">
        <div className="home-row-title">{item.title}</div>
        <div className="home-row-meta"><span className="muted">{KIND_LABEL[item.kind]}</span> · <span className={`ep-status ${item.status.tone}`}>{item.status.text}</span></div>
      </div>
      <Link className="btn primary sm" href={item.href}>Continue</Link>
    </div>);
}

// The one input. Two paths, picked by the chips (or by what you do): an idea -> Explainer (its story step); a video or audio file -> Voiced Skit (input: Remake from video). Names are locked in DECISIONS E-20.
function Make() {
  const router = useRouter();
  const pick = useRef<HTMLInputElement>(null);
  const [path, setPath] = useState<'explainer' | 'remake'>('explainer');
  const [idea, setIdea] = useState('');
  const [treatAs, setTreatAs] = useState<'auto' | Intake>('auto');
  const [ideasMsg, setIdeasMsg] = useState('');
  const [manual, setManual] = useState<string | null>(null);
  const detected = detectInput(idea);
  const intake: Intake = treatAs === 'auto' ? detected : treatAs;
  const [file, setFile] = useState<File | null>(null);
  const [rights, setRights] = useState(false);
  // keep the video privately for the guided steps (free, on), or pay for the staging-notes analysis (off, price shown)
  const [keep, setKeep] = useState(true);
  const [notes, setNotes] = useState(false);
  const [duration, setDuration] = useState<number | null>(null);
  const [win, setWin] = useState({start: 0, end: 60});
  const [est, setEst] = useState<any>(null);
  const {busy, error, run} = useAction();
  const video = isVideoFile(file);
  const format = 'short';
  useEffect(() => {
    setDuration(null); setNotes(false); setEst(null);
    if (file && video) videoSeconds(file).then(d => { setDuration(d); setWin(windowFrom(0, d, 60)); });
  }, [file]);   // eslint-disable-line react-hooks/exhaustive-deps
  const needsWindow = notes && video && duration != null && duration > SHORT_MAX + 0.5;
  const winErr = needsWindow ? windowError(win.start, win.end, duration, 60) : null;
  const tooLong = duration != null && duration > SOURCE_LIMIT[format] + 0.5;
  const seconds = needsWindow ? Math.max(0, win.end - win.start) : Math.min(duration ?? 60, 60);
  useEffect(() => {
    if (!notes || !video) { setEst(null); return; }
    let alive = true;
    api(`/audio/video-notes/estimate?seconds=${round1(seconds)}&format=${format}`).then(e => { if (alive) setEst(e); }).catch(() => alive && setEst(null));
    return () => { alive = false; };
  }, [notes, video, seconds]);
  const notesOk = !notes || (!!est?.configured && est.within_cap !== false && !winErr);
  const ready = path === 'remake' ? !!file && rights && notesOk && !tooLong : idea.trim().length >= 3;
  const choose = (p: 'explainer' | 'remake') => { setPath(p); if (p === 'remake' && !file) pick.current?.click(); };
  const getIdeas = async () => {
    try {
      const r = await api('/explainer/posekit/ideas-prompt');
      if (await copyText(r.prompt)) { setManual(null); setIdeasMsg('Copied: paste it into ChatGPT to get 10 ideas.'); }
      else { setManual(r.prompt); setIdeasMsg(''); }
    } catch { setIdeasMsg('Could not get the ideas prompt.'); }
    setTimeout(() => setIdeasMsg(''), 4000);
  };
  // Voiced Skit › From video: ChatGPT writes the shot table for a reference video; the owner pastes it into a new shot list.
  const startList = () => run('list', async () => {
    const p = await api('/from-video/projects', {body: {}});
    router.push(`/voiced/from-video/${p.id}`);
  });
  const make = () => run('make', async () => {
    if (path === 'explainer') {
      const s = await api('/explainer/shorts', {body: {idea: titleFor(idea, intake)}});
      if (intake === 'story') { try { sessionStorage.setItem(`kit-paste-${s.id}`, idea.trim()); } catch { /* the story is still in the box */ } }
      router.push(intake === 'idea' ? `/explainer/${s.id}` : `/explainer/${s.id}?from=${intake}`);
      return;
    }
    if (!file) return;
    const title = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').slice(0, 120) || 'New recording';
    const ep = await api('/audio-episodes', {body: {title, format, rights_confirmed: rights, rights_source: 'own_recording'}});
    await uploadAudio(`/episodes/${ep.id}/audio`, file, {hints: notes && video, window: needsWindow && !winErr ? win : null, keepVideo: keep && video});
    router.push(`/episodes/${ep.id}`);
  });
  return (
    <section className="stack" aria-label="Make a video" style={{maxWidth: 760, margin: '24px auto 0'}}>
      <h1 style={{margin: 0, textAlign: 'center'}}>What do you want to make?</h1>
      <div className="card stack" style={{padding: 14}}>
        {path === 'explainer' ? <textarea aria-label="Your idea" value={idea} onChange={e => setIdea(e.target.value)} rows={3}
          style={{fontSize: 18, width: '100%'}} placeholder="Type an idea, e.g. people who save vs people who spend"
          onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && ready && !busy) make(); }} />
          : <div className="stack small">
            <div className="muted">Voiced Skit · input: <b>Remake from video</b>. A Voiced Skit is a voiced video with lip-sync; starting it from a story idea is planned after the Explainer is finished.</div>
            {file ? <div className="spread"><span><b>{file.name}</b> <span className="muted">{(file.size / 1048576).toFixed(1)} MB</span></span>
              <button className="btn sm" onClick={() => { setFile(null); setRights(false); }}>Remove</button></div>
              : <div className="stack"><button className="btn" onClick={() => pick.current?.click()}>Choose a video or audio file</button>
                <div className="spread"><span>Or: ChatGPT is breaking down a reference video into shots for you.</span>
                  <button className="btn sm" disabled={!!busy} onClick={startList}>{busy === 'list' ? 'Starting…' : 'Start a shot list from video · Free'}</button></div></div>}
            {file ? <label className="check"><input type="checkbox" checked={rights} onChange={e => setRights(e.target.checked)} />I have the right to use this recording</label> : null}
            {file && video ? <>
              <label className="check"><input type="checkbox" checked={keep} onChange={e => setKeep(e.target.checked)} />{KEEP_VIDEO_TEXT}. <b>Free</b></label>
              <label className="check"><input type="checkbox" checked={notes} onChange={e => setNotes(e.target.checked)} />Analyse the video for staging notes.{' '}
                <b>{notes ? (est?.configured ? `Costs about ${money(est.usd)}` : est ? 'Not available yet' : 'Checking the price…') : 'Paid: the price shows when ticked'}</b></label>
              {needsWindow ? <div className="row small">The video runs {round1(duration!)} s. Analyse only this part (up to 3 minutes):
                <label className="row small" style={{margin: 0}}>from <input type="number" min={0} step={0.1} style={{width: 80}} value={win.start} onChange={e => setWin({...win, start: Number(e.target.value)})} /></label>
                <label className="row small" style={{margin: 0}}>to <input type="number" min={0} step={0.1} style={{width: 80}} value={win.end} onChange={e => setWin({...win, end: Number(e.target.value)})} /></label></div> : null}
              {winErr ? <p className="bad" style={{margin: 0}}>{winErr}</p> : null}
              {notes && est && !est.configured ? <p className="bad" style={{margin: 0}}>{est.message} Add the key in Settings, or untick the analysis to continue for free.</p> : null}
              {notes && est?.within_cap === false ? <p className="bad" style={{margin: 0}}>About {money(est.usd)}: over the {money(est.cap_usd)} limit. Analyse a shorter part, or raise the limit in Settings.</p> : null}
            </> : null}
            {tooLong ? <p className="bad" style={{margin: 0}}>The recording runs {round1(duration!)} s; a Short allows at most {SOURCE_LIMIT[format]} s.</p> : null}
          </div>}
        <div className="spread">
          <div role="radiogroup" aria-label="What to make" className="row" style={{gap: 8}}>
            {([['explainer', 'Explainer'], ['remake', 'Voiced Skit']] as const).map(([v, l]) => (
              <button key={v} type="button" role="radio" aria-checked={path === v} className={`btn sm${path === v ? ' primary' : ''}`} style={{borderRadius: 999}} onClick={() => choose(v)}>{l}</button>))}
          </div>
          <button className="btn primary" disabled={!ready || !!busy} onClick={make}>{busy ? 'Starting…' : path === 'remake' ? (notes && est?.configured ? `Generate · about ${money(est.usd)}` : 'Generate') : 'Make it'}</button>
        </div>
        {path === 'explainer' && idea.trim() ? <div className="small row" style={{gap: 8, flexWrap: 'wrap'}} aria-live="polite">
          <span>Looks like <b>{INTAKE_LABEL[intake]}</b>. {INTAKE_NEXT[intake]}</span>
          <label className="row" style={{gap: 4, margin: 0}}><span className="muted">Not right? Treat it as…</span>
            <select aria-label="Treat it as" value={treatAs === 'auto' ? detected : treatAs} onChange={e => setTreatAs(e.target.value as Intake)}>
              {(['idea', 'concept', 'story'] as Intake[]).map(k => <option key={k} value={k}>{INTAKE_LABEL[k]}</option>)}</select></label></div> : null}
        <span className="small muted">{path === 'remake' ? (notes ? 'The analysis is the only paid part; the price is on the button.' : 'Free. Paid steps always show their price first.') : 'Free to start.'}
          {path === 'explainer' ? <> <button type="button" className="btn sm" style={{marginLeft: 6}} onClick={getIdeas}>Get ideas</button>{ideasMsg ? <> {ideasMsg}</> : null}</> : null}</span>
        <input ref={pick} type="file" accept="video/*,audio/*" hidden onChange={e => { const f = e.target.files?.[0]; if (f) { setFile(f); setPath('remake'); } e.target.value = ''; }} />
        {manual ? <CopyFallback text={manual} label="the ideas prompt for ChatGPT" onClose={() => setManual(null)} /> : null}
        <ErrorBox error={error} />
      </div>
    </section>);
}
