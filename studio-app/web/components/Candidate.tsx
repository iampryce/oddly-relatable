'use client';
// One suggested moment: play it from the original video, adjust where it starts and ends, then keep or reject it.
import Link from 'next/link';
import {useEffect, useRef, useState} from 'react';
import {api} from '@/lib/api';
import {stamp, type Moment} from '@/lib/clipper';
import {around, fault, length, move, STATES, STEPS, timecode, view, type Cut, type State} from '@/lib/review';
import {Badge} from '@/components/ui';

export type Candidate = Moment & {status: State; cut: Cut; adjusted: boolean; preparing: boolean; error: string;
  draft?: {caption?: string; hook?: string; template?: string}};

const BADGE: Record<State, string> = {new: 'muted', reviewing: 'running', kept: 'approved', rejected: 'failed'};
const FAILURES: Record<number, string> = {
  1: 'Loading the video was stopped.', 2: 'The connection dropped while loading the video.',
  3: 'This browser could not decode the video.', 4: 'This browser cannot play this video, or the server did not send it.'};

export default function CandidateCard({videoId, moment, kind, duration, templates, aspect, source, onChange}: {
  videoId: string; moment: Candidate; kind: string; duration: number; templates: any[]; aspect: string;
  source: {available: boolean; reason: string; warnings: string[]} | null; onChange: () => unknown}) {
  const suggested = {start: moment.start, end: moment.end};
  const [cut, setCut] = useState<Cut>(moment.cut);
  const [text, setText] = useState({caption: moment.draft?.caption ?? moment.caption ?? '', hook: moment.draft?.hook ?? '', template: moment.draft?.template ?? ''});
  const [open, setOpen] = useState(false);
  const [now, setNow] = useState(moment.cut.start);
  const [room, setRoom] = useState(30);
  const [playback, setPlayback] = useState<'loading' | 'ready' | 'failed'>('loading');
  const [failure, setFailure] = useState('');
  const [save, setSave] = useState<'saved' | 'saving' | 'failed'>('saved');
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const segment = useRef<Cut | null>(null);         // what is being replayed: playback stops at its end
  const pending = useRef<Record<string, any>>({});
  const sending = useRef<Promise<boolean> | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // What the server says wins, unless something here is still waiting to be saved.
  useEffect(() => { if (!Object.keys(pending.current).length && !sending.current) setCut(moment.cut); }, [moment.cut.start, moment.cut.end]);

  const path = `/clipper/videos/${videoId}/suggestions/${moment.id}`;
  // One save at a time, newest values; a failed one is kept and can be tried again.
  const flush = async (): Promise<boolean> => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    if (sending.current) await sending.current;
    const body = pending.current;
    if (!Object.keys(body).length) return true;
    pending.current = {};
    sending.current = (async () => {
      try {
        await api(path, {body});
        setProblem(''); setSave(Object.keys(pending.current).length ? 'saving' : 'saved');
        await onChange();
        return true;
      } catch (e: any) {
        pending.current = {...body, ...pending.current};
        setSave('failed'); setProblem(e.message);
        return false;
      } finally { sending.current = null; }
    })();
    return sending.current;
  };
  const queue = (part: Record<string, any>, wait = 700) => {
    Object.assign(pending.current, part);
    setSave('saving');
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(flush, wait);
  };
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (Object.keys(pending.current).length || sending.current) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => { window.removeEventListener('beforeunload', warn); flush(); };
  }, []);

  const trim = (edge: keyof Cut, to: number, seek = true) => {
    const next = move(cut, edge, to, duration);
    setCut(next);
    if (seek) jump(next[edge]);
    if (!fault(next)) queue({start: next.start, end: next.end});
    else { delete pending.current.start; delete pending.current.end; setSave('saved'); }
  };
  const jump = (to: number) => { const v = video.current; segment.current = null; if (v) { v.pause(); v.currentTime = to; } setNow(to); };
  const play = (what: Cut) => {
    const v = video.current;
    if (!v) return;
    segment.current = what; v.currentTime = what.start;
    v.play().catch(() => {});
  };
  // Watched every frame while playing: the player's own time events are too far apart to stop on the cut.
  useEffect(() => {
    if (!open) return;
    let frame = 0;
    const watch = () => {
      const v = video.current, s = segment.current;
      if (v && !v.paused) {
        if (s && !v.seeking && v.currentTime >= s.end) { v.pause(); v.currentTime = s.end; segment.current = null; }
        else if (s && !v.seeking && v.currentTime < s.start - 0.5) segment.current = null;      // the viewer went elsewhere
        setNow(v.currentTime);
      }
      frame = requestAnimationFrame(watch);
    };
    frame = requestAnimationFrame(watch);
    return () => cancelAnimationFrame(frame);
  }, [open]);

  const decide = async (status: State) => {
    setBusy(true);
    if (status !== 'kept') { delete pending.current.start; delete pending.current.end; }
    queue({...pending.current, status}, 0);
    if (await flush() && status !== 'kept') setOpen(false);
    setBusy(false);
  };
  const reset = async () => {
    setCut(suggested); jump(suggested.start);
    delete pending.current.start; delete pending.current.end;
    queue({reset: true}, 0);
    await flush();
  };
  const edit = async () => {
    setBusy(true);
    try {
      if (await flush()) { await api(`${path}/edit`, {body: {aspect}}); setProblem(''); await onChange(); }
    } catch (e: any) { setProblem(e.message); }
    setBusy(false);
  };
  const start = () => {
    setOpen(true); setPlayback('loading'); setFailure('');
    if (moment.status === 'new') { queue({status: 'reviewing'}, 0); flush(); }
  };

  const inEditor = !!moment.story_id;
  const wrong = fault(cut);
  const shown = view(suggested, cut, duration, room);
  const at = (t: number) => `${Math.min(100, Math.max(0, (t - shown.start) / (shown.end - shown.start) * 100))}%`;

  return (
    <li className="card">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-sm">
        <Badge value={BADGE[moment.status]} label={STATES.find(s => s[0] === moment.status)?.[1]} />
        <Badge value="muted" label={kind} />{moment.source === 'claude' && <Badge value="muted" label="chosen by Claude" />}
        <span className="text-muted">In film {timecode(cut.start)} – {timecode(cut.end)} · <b>{length(cut).toFixed(1)} s</b></span>
        {(moment.adjusted || cut.start !== moment.start || cut.end !== moment.end) && <span className="text-muted">(suggested {stamp(moment.start)} – {stamp(moment.end)})</span>}
      </div>
      <p className="font-semibold">{moment.title}</p>
      <p className="sub text-sm">{moment.description}</p>
      {moment.reason && <p className="text-sm"><span className="text-muted">Why: </span>{moment.reason}</p>}
      {text.caption && <p className="text-sm"><span className="text-muted">Caption: </span>{text.caption}</p>}
      {moment.transcript && <details className="mt-1 text-sm"><summary className="tap">Transcript</summary><p>{moment.transcript}</p></details>}

      {open && <div className="mt-3 space-y-3">
        {source && !source.available ? <p className="text-sm text-bad">{source.reason}</p> : <>
          {source?.warnings.map(w => <p key={w} className="text-sm text-accent">{w}</p>)}
          <div className="relative">
            <video ref={video} src={`/api/clipper/videos/${videoId}/stream`} controls playsInline preload="metadata" className="aspect-video max-h-[28rem] w-full rounded-lg bg-black"
              onLoadedMetadata={e => { e.currentTarget.currentTime = now; }} onCanPlay={() => setPlayback('ready')} onPlaying={() => setPlayback('ready')}
              onWaiting={() => setPlayback('loading')} onSeeked={e => { setPlayback('ready'); setNow(e.currentTarget.currentTime); }}
              onPlay={e => document.querySelectorAll('video').forEach(v => v !== e.currentTarget && v.pause())}
              onError={e => { setPlayback('failed'); setFailure(FAILURES[e.currentTarget.error?.code || 4]); }} />
            {playback === 'loading' && <span className="pointer-events-none absolute left-2 top-2 rounded bg-black/70 px-2 py-1 text-xs text-white">Loading…</span>}
          </div>
          {playback === 'failed' && <p className="text-sm text-bad">{failure} <button className="btn" onClick={() => { setPlayback('loading'); video.current?.load(); }}>Try again</button></p>}
        </>}

        <div className="flex flex-wrap gap-2">
          <button className="btn btn-primary" onClick={() => play(cut)}>▶ Play selection</button>
          <button className="btn" onClick={() => video.current?.pause()}>Pause</button>
          <button className="btn" onClick={() => play(around(cut.start, duration))}>Around the start</button>
          <button className="btn" onClick={() => play(around(cut.end, duration))}>Around the end</button>
          <button className="btn" onClick={() => play({start: Math.max(0, cut.start - 5), end: Math.min(duration, cut.end + 5)})}>With 5 s either side</button>
        </div>

        <div>
          <div className="relative h-3 rounded bg-line" aria-hidden>
            <div className="absolute h-3 rounded bg-accent/60" style={{left: at(cut.start), width: `calc(${at(cut.end)} - ${at(cut.start)})`}} />
            <div className="absolute -top-1 h-5 w-0.5 bg-current" style={{left: at(now)}} />
          </div>
          <div className="mt-1 flex justify-between text-xs text-muted"><span>{timecode(shown.start)}</span>
            <button className="tap underline" onClick={() => setRoom(room * 2)}>Show more of the film around it</button><span>{timecode(shown.end)}</span></div>
          <label className="block text-sm"><span className="label">Playhead {timecode(now)}</span>
            <input type="range" className="w-full" min={shown.start} max={shown.end} step={0.1} value={Math.min(Math.max(now, shown.start), shown.end)} onChange={e => jump(Number(e.target.value))} /></label>
          {(['start', 'end'] as const).map(edge => <fieldset key={edge} className="mt-2" disabled={inEditor || busy}>
            <label className="block text-sm"><span className="label">{edge === 'start' ? 'Start' : 'End'} {timecode(cut[edge])}</span>
              <input type="range" className="w-full" min={shown.start} max={shown.end} step={0.1} value={cut[edge]} onChange={e => trim(edge, Number(e.target.value))} /></label>
            <div className="flex flex-wrap items-center gap-1 text-sm">
              {STEPS.map(([label, by]) => <button key={label} type="button" className="btn" aria-label={`${edge} ${label}`} onClick={() => trim(edge, cut[edge] + by)}>{label}</button>)}
              <button type="button" className="btn" onClick={() => trim(edge, video.current?.currentTime ?? now, false)}>Set to playhead</button>
              <label className="flex items-center gap-1">seconds<input type="number" step={0.1} className="input w-28" value={cut[edge]} onChange={e => trim(edge, Number(e.target.value))} /></label>
            </div>
          </fieldset>)}
        </div>

        {!inEditor && <div className="grid gap-3 sm:grid-cols-3">
          <label><span className="label">Caption template</span><select className="input" value={text.template} onChange={e => {
            const caption = templates.find(t => t.name === e.target.value)?.text ?? text.caption;
            setText({...text, template: e.target.value, caption}); queue({template: e.target.value, caption}); }}>
            <option value="">None</option>{templates.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}</select></label>
          <label><span className="label">POV / top caption</span><input className="input" maxLength={80} value={text.caption} onChange={e => { setText({...text, caption: e.target.value}); queue({caption: e.target.value}); }} /></label>
          <label><span className="label">Opening hook (optional)</span><input className="input" maxLength={80} value={text.hook} onChange={e => { setText({...text, hook: e.target.value}); queue({hook: e.target.value}); }} /></label>
        </div>}
      </div>}

      {wrong && <p className="mt-2 text-sm text-bad">{wrong}. The change is not saved.</p>}
      {(problem || moment.error) && <p className="mt-2 text-sm text-bad">{problem || moment.error} {save === 'failed' && <button className="btn" onClick={() => flush()}>Try saving again</button>}</p>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button className="btn" onClick={() => open ? (video.current?.pause(), setOpen(false)) : start()}>{open ? 'Close player' : '▶ Preview'}</button>
        {!inEditor && <>
          {moment.status !== 'kept' && <button className="btn btn-primary" disabled={!!wrong || busy} onClick={() => decide('kept')}>Keep</button>}
          {moment.status !== 'rejected' && <button className="btn" disabled={busy} onClick={() => decide('rejected')}>Reject</button>}
          <button className="btn" disabled={busy} onClick={() => decide('reviewing')}>{moment.status === 'rejected' ? 'Restore' : 'Review later'}</button>
          {moment.status === 'kept' && <button className="btn btn-primary" disabled={!!wrong || busy} onClick={edit}>{busy ? 'Sending…' : 'Send to editor'}</button>}
        </>}
        {open && moment.adjusted && !inEditor && <button className="btn" disabled={busy} onClick={reset}>Reset to suggested times</button>}
        {inEditor && (moment.preparing ? <span className="text-sm text-muted">Getting it ready for the editor…</span>
          : <Link className="btn btn-primary" href={`/timeline/${moment.story_id}`}>Open in editor</Link>)}
        {save !== 'failed' && <span className="text-xs text-muted" role="status">{save === 'saving' ? 'Saving…' : ''}</span>}
      </div>
    </li>
  );
}
