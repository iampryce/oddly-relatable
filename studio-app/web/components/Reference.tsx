'use client';
// M4c: the reference player and its waveform. TEST ONLY, private. Play and pause, one-frame steps, scrubbing and the current
// timecode; the waveform is drawn from the peaks the studio computed once (nothing is decoded here); a click on it moves
// the player there. The video is shown for analysis; it is never offered for use anywhere else.
import {useEffect, useRef, useState} from 'react';
import {ASSUMED_FPS, frameAt, stepFrame, timecode, waveformPath} from '@/lib/reference';

export function Waveform({values, perSecond, duration, at, onSeek, label}: {values: number[]; perSecond: number; duration: number;
    at: number; onSeek?: (t: number) => void; label: string}) {
  const W = 1000, H = 80;
  const total = duration || values.length / perSecond || 1;
  const x = Math.min(W, (at / total) * W);
  return <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label} className="waveform"
    style={{width: '100%', height: 80, background: 'var(--panel-2)', borderRadius: 6, cursor: onSeek ? 'pointer' : 'default'}}
    onClick={e => { if (!onSeek) return; const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); onSeek(((e.clientX - r.left) / r.width) * total); }}>
    <path d={waveformPath(values, (values.length / perSecond / total) * W, H)} stroke="var(--accent, #c2410c)" strokeWidth={W / Math.max(values.length, 1) * 0.7} fill="none" />
    <line x1={x} x2={x} y1={0} y2={H} stroke="currentColor" strokeWidth={2} />
  </svg>;
}

export function ReferencePlayer({src, fps, duration, peaks}: {src: string; fps: number | null | undefined; duration: number | null | undefined;
    peaks: {per_second: number; values: number[]} | null}) {
  const v = useRef<HTMLVideoElement>(null);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const len = duration || 0;
  useEffect(() => {
    const el = v.current;
    if (!el) return;
    const tick = () => setT(el.currentTime);
    const on = () => setPlaying(true), off = () => setPlaying(false);
    el.addEventListener('timeupdate', tick); el.addEventListener('seeked', tick);
    el.addEventListener('play', on); el.addEventListener('pause', off);
    return () => { el.removeEventListener('timeupdate', tick); el.removeEventListener('seeked', tick); el.removeEventListener('play', on); el.removeEventListener('pause', off); };
  }, []);
  const seek = (to: number) => { if (v.current) { v.current.currentTime = Math.max(0, Math.min(to, len || to)); setT(v.current.currentTime); } };
  const step = (dir: 1 | -1) => { v.current?.pause(); seek(stepFrame(t, dir, fps, len)); };
  return <div className="stack">
    <video ref={v} src={src} playsInline preload="metadata" style={{width: '100%', maxHeight: 460, background: '#000', borderRadius: 8}} />
    <div className="row" style={{alignItems: 'center'}}>
      <button className="btn sm primary" onClick={() => (playing ? v.current?.pause() : v.current?.play())}>{playing ? 'Pause' : 'Play'}</button>
      <button className="btn sm" aria-label="One frame back" onClick={() => step(-1)}>◀ 1 frame</button>
      <button className="btn sm" aria-label="One frame forward" onClick={() => step(1)}>1 frame ▶</button>
      <span className="mono small" aria-live="off">{timecode(t)} / {timecode(len)} · frame {frameAt(t, fps)}{fps ? '' : ` (${ASSUMED_FPS} fps assumed)`}</span>
    </div>
    <input type="range" aria-label="Scrub" min={0} max={len || 0} step={1 / (fps || ASSUMED_FPS)} value={t} onChange={e => seek(Number(e.target.value))} style={{width: '100%'}} />
    {peaks ? <Waveform values={peaks.values} perSecond={peaks.per_second} duration={len} at={t} onSeek={seek} label="Waveform of the reference audio (test only, private)" />
      : <p className="small muted" style={{margin: 0}}>The waveform shows here after Extract the audio.</p>}
  </div>;
}
