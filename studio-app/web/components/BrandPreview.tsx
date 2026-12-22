'use client';
// A picture of a kit's settings, drawn by the same engine as the video (POST /branding/preview), with handles to drag text
// and pictures to where they should sit.
import {useEffect, useRef, useState} from 'react';
import {clamp, getIn, SHAPE_NAMES, SHAPES, type Shape} from '@/lib/branding';

export type Moment = 'video' | 'intro' | 'end';
type Handle = {id: string; label: string; x?: string[]; y: string[]};

/** What can be dragged in each moment. A text style with only a height (headline, subtitles) moves up and down; the rest move freely. */
function handles(moment: Moment, shown: any): Handle[] {
  const out: Handle[] = [];
  if (moment === 'video') {
    out.push({id: 'headline', label: 'Headline', y: ['text', 'headline', 'position']}, {id: 'subtitles', label: 'Subtitles', y: ['text', 'subtitles', 'position']},
      {id: 'overlay', label: 'Clip text', y: ['text', 'overlay', 'position']});
    if (shown.watermark?.enabled) out.push({id: 'watermark', label: 'Watermark', x: ['watermark', 'x'], y: ['watermark', 'y']});
    if (shown.cta?.enabled) out.push({id: 'cta', label: 'Call to action', x: ['cta', 'x'], y: ['cta', 'y']});
  } else if (moment === 'intro') {
    if (shown.intro?.mode === 'custom') out.push({id: 'intro', label: 'Intro text', x: ['intro', 'x'], y: ['intro', 'y']});
  } else {
    if (shown.outro?.mode === 'custom') out.push({id: 'outro', label: 'Outro text', x: ['outro', 'x'], y: ['outro', 'y']});
    if (shown.end_screen?.enabled) out.push({id: 'logo', label: 'Logo', x: ['end_screen', 'logo_x'], y: ['end_screen', 'logo_y']});
    if (shown.cta?.enabled) out.push({id: 'cta', label: 'Call to action', x: ['cta', 'x'], y: ['cta', 'y']});
  }
  return out;
}

export default function BrandPreview({config, shape, setShape, moment, setMoment, shown, move}: {
  config: any; shape: Shape; setShape: (s: Shape) => void; moment: Moment; setMoment: (m: Moment) => void;
  shown: any;                                  // the settings as this shape sees them
  move?: (path: string[], value: number) => void;
}) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState('');
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<Handle | null>(null);
  const key = JSON.stringify([config, shape, moment]);
  useEffect(() => {                            // redrawn a moment after the last change
    const t = setTimeout(async () => {
      try {
        const res = await fetch('/api/branding/preview', {method: 'POST', headers: {'Content-Type': 'application/json'}, credentials: 'same-origin',
          body: JSON.stringify({config, aspect: shape, moment})});
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'The preview could not be drawn');
        const next = URL.createObjectURL(await res.blob());
        setUrl(old => { if (old) URL.revokeObjectURL(old); return next; });
        setError('');
      } catch (e: any) { setError(e.message); }
    }, 350);
    return () => clearTimeout(t);
  }, [key]);                                   // eslint-disable-line react-hooks/exhaustive-deps
  const place = (e: React.PointerEvent) => {
    const h = drag.current, r = box.current?.getBoundingClientRect();
    if (!h || !r || !move) return;
    if (h.x) move(h.x, Number(clamp((e.clientX - r.left) / r.width).toFixed(3)));
    move(h.y, Number(clamp((e.clientY - r.top) / r.height, h.x ? 0 : 0.02, h.x ? 1 : 0.85).toFixed(3)));
  };
  const ratio = shape === '9:16' ? '9 / 16' : shape === '16:9' ? '16 / 9' : '1 / 1';
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-2" role="tablist" aria-label="Video shape">
        {SHAPES.map(s => <button key={s} role="tab" aria-selected={s === shape} className={`btn ${s === shape ? 'btn-primary' : ''}`} onClick={() => setShape(s)}>{SHAPE_NAMES[s]}</button>)}
      </div>
      <div className="mb-3 flex flex-wrap gap-2" role="tablist" aria-label="Moment">
        {([['video', 'During the video'], ['intro', 'Intro'], ['end', 'End card']] as [Moment, string][]).map(([m, l]) =>
          <button key={m} role="tab" aria-selected={m === moment} className={`btn ${m === moment ? 'btn-primary' : ''}`} onClick={() => setMoment(m)}>{l}</button>)}
      </div>
      <div ref={box} className="relative mx-auto select-none overflow-hidden rounded-xl bg-panel2" style={{aspectRatio: ratio, maxHeight: '70vh', maxWidth: shape === '9:16' ? 360 : '100%'}}
        onPointerMove={e => drag.current && place(e)} onPointerUp={() => { drag.current = null; }} onPointerLeave={() => { drag.current = null; }}>
        {url ? <img src={url} alt={`Preview of the branding in ${SHAPE_NAMES[shape]}, ${moment}`} className="size-full" draggable={false} /> : <p className="p-6 text-sm text-muted">Drawing the preview…</p>}
        {move && handles(moment, shown).map(h => {
          const x = h.x ? getIn(shown, h.x) : 0.5, y = getIn(shown, h.y);
          if (typeof y !== 'number') return null;
          return <button key={h.id} type="button" aria-label={`Drag ${h.label}`} title={`Drag ${h.label}`}
            className="absolute z-10 grid size-7 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none place-items-center rounded-full border-2 border-white bg-accent text-[10px] font-bold text-white shadow active:cursor-grabbing"
            style={{left: h.x ? `${(x ?? 0.5) * 100}%` : '8%', top: `${y * 100}%`}}
            onPointerDown={e => { e.preventDefault(); (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId); drag.current = h; }}>↕</button>;
        })}
      </div>
      {error && <p className="mt-2 text-sm text-bad" role="alert">{error}</p>}
      <p className="mt-2 text-center text-xs text-muted">Drawn by the video engine on a stand-in picture. Drag the round handles, or use the sliders.</p>
    </div>
  );
}
