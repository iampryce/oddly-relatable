'use client';
// The text, shape and sound of a video, inside the video editor.
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import type {Clip, Doc} from '@/lib/timeline';
import {Problem} from './ui';
import TextStyle, {type Look} from './TextStyle';

const DEFAULTS = {top: {font: 'sans', size: 50, color: '#FFFFFF', position: 0.12},
  subtitles: {font: 'sans', size: 54, color: '#FFFFFF', highlight: '#FFE426', position: 0.66}};

export default function ClipLook({storyId, aspect, doc, clip, change, reshape}: {storyId: string; aspect: string; doc: Doc; clip?: Clip;
  change: (next: Doc) => void; reshape: (aspect: string) => void}) {
  const templates = useData<any>('/clipper/templates');
  const [lines, setLines] = useState<{id: string; items: {start: number; end: number; text: string}[]} | null>(null);
  const action = useAction();
  const look = (kind: 'top' | 'subtitles') => ({...DEFAULTS[kind], ...doc.look?.[kind]});
  const style = (kind: 'top' | 'subtitles', part: Look) => change({...doc, look: {...doc.look, [kind]: {...look(kind), ...part}}});
  const patch = (part: Partial<Clip>) => change({...doc, clips: doc.clips.map(c => c.id === clip!.id ? {...c, ...part} : c)});
  const shown = clip?.subs ?? (lines && lines.id === clip?.id ? lines.items : null);
  const setSub = (n: number, part: object) => patch({subs: shown!.map((l, i) => i === n ? {...l, ...part} : l)});

  return (
    <div className="card mb-4 space-y-4">
      <p className="h2">Captions, shape and sound</p>
      <Problem error={action.error || templates.error} />
      <div className="grid gap-3 sm:grid-cols-3">
        <label><span className="label">Shape</span><select className="input" value={aspect} onChange={e => reshape(e.target.value)}>
          <option value="9:16">Vertical (9:16)</option><option value="1:1">Square (1:1)</option><option value="16:9">Wide (16:9)</option></select></label>
        <label><span className="label">Volume: {Math.round((doc.look?.volume ?? 1) * 100)}%</span><input type="range" className="w-full" min={0} max={2} step={0.05} value={doc.look?.volume ?? 1} onChange={e => change({...doc, look: {...doc.look, volume: Number(e.target.value)}})} /></label>
        <label><span className="label">Top headline (entire video)</span><input className="input" maxLength={80} value={doc.hook || ''} onChange={e => change({...doc, hook: e.target.value})} /><span className="sub text-xs">Stays in the top safe area from the first frame to the end.</span></label>
      </div>

      {clip && <div className="space-y-3 border-t border-line pt-3">
        <p className="font-semibold">Top caption of the selected clip</p>
        <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
          <label><span className="label">From a template</span><select className="input" value="" onChange={e => {
            const t = templates.data?.templates.find((x: any) => x.name === e.target.value);
            if (t) change({...doc, look: {...doc.look, top: {font: t.font, size: t.size, color: t.color, position: t.position}}, clips: doc.clips.map(c => c.id === clip.id ? {...c, text: t.text} : c)});
          }}><option value="">Choose…</option>{templates.data?.templates.map((t: any) => <option key={t.name} value={t.name}>{t.name}</option>)}</select></label>
          <label><span className="label">Words</span><input className="input" maxLength={80} value={clip.text || ''} onChange={e => patch({text: e.target.value})} /></label>
        </div>
        <TextStyle fixed={aspect === '1:1'} value={look('top')} onChange={part => style('top', part)} />
      </div>}

      <div className="space-y-3 border-t border-line pt-3">
        <p className="font-semibold">Subtitles</p>
        <TextStyle highlight value={look('subtitles')} onChange={part => style('subtitles', part)} />
        {clip && !clip.sound && <p className="sub text-sm">Subtitles show for clips that play their own sound.</p>}
        {clip?.sound && !shown && <button className="btn" disabled={!!action.busy} onClick={() => action.run('subs', async () => {
          const out = await api(`/clipper/stories/${storyId}/subtitles?clip=${encodeURIComponent(clip.id)}`);
          if (!out.heard) throw new Error('The speech in this video has not been read yet. Analyse it in the Movie Clipper first.');
          setLines({id: clip.id, items: out.lines});
        })}>Edit words and timing</button>}
        {clip?.sound && shown && <>
          <p className="sub text-sm">Times are seconds into the original video. This clip runs from {clip.in.toFixed(1)} to {clip.out.toFixed(1)}.</p>
          <ul className="max-h-80 space-y-2 overflow-y-auto">{shown.map((l, n) => <li key={n} className="grid grid-cols-[6rem_6rem_1fr_auto] gap-2">
            <input type="number" step={0.1} className="input" aria-label={`Line ${n + 1} start`} value={l.start} onChange={e => setSub(n, {start: Number(e.target.value)})} />
            <input type="number" step={0.1} className="input" aria-label={`Line ${n + 1} end`} value={l.end} onChange={e => setSub(n, {end: Number(e.target.value)})} />
            <input className="input" aria-label={`Line ${n + 1} words`} value={l.text} onChange={e => setSub(n, {text: e.target.value})} />
            <button className="btn btn-danger" aria-label={`Remove line ${n + 1}`} onClick={() => patch({subs: shown.filter((_, i) => i !== n)})}>×</button>
          </li>)}</ul>
          <div className="flex flex-wrap gap-2">
            <button className="btn" onClick={() => { const last = shown.at(-1)?.end ?? clip.in; patch({subs: [...shown, {start: last, end: last + 1.5, text: 'New line'}]}); }}>Add a line</button>
            {clip.subs && <button className="btn" onClick={() => { setLines(null); patch({subs: null}); }}>Back to the words as heard</button>}
          </div>
        </>}
      </div>
    </div>
  );
}
