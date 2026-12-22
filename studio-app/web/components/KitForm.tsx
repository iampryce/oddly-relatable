'use client';
// The editor's fields: seven sections of one branding kit. Reads and writes one shape's own copy of a setting, or the
// shared one, so a layout made for vertical video never has to be forced on landscape.
import {useState} from 'react';
import {Upload as UploadIcon} from 'lucide-react';
import {getIn, percent, setIn, target, forShape, type Shape} from '@/lib/branding';

type Props = {config: any; onChange: (c: any) => void; shape: Shape | 'all'; fonts: Record<string, string>; images?: boolean; error?: (m: string) => void};


type Ctx = {val: (p: string[]) => any; set: (p: string[], v: unknown) => void; tag: (p: string[]) => React.ReactNode};
// Defined here, not inside KitForm: a component made during a render is a new one on the next, and its field would lose focus.
const Slide = ({c, p, label, min, max, step, text}: {c: Ctx; p: string[]; label: string; min: number; max: number; step: number; text?: (v: number) => string}) => (
  <label><span className="label">{label}: {text ? text(c.val(p)) : c.val(p)}{c.tag(p)}</span>
    <input type="range" className="w-full" min={min} max={max} step={step} value={c.val(p) ?? min} onChange={e => c.set(p, Number(e.target.value))} /></label>);
const Pos = ({c, p, label}: {c: Ctx; p: string[]; label: string}) => <Slide c={c} p={p} label={label} min={0} max={1} step={0.01} text={percent} />;
const Color = ({c, p, label}: {c: Ctx; p: string[]; label: string}) => (
  <label><span className="label">{label}{c.tag(p)}</span><input type="color" className="h-10 w-16 cursor-pointer" value={c.val(p) || '#FFFFFF'} onChange={e => c.set(p, e.target.value.toUpperCase())} /></label>);
const Choice = ({c, p, label, options}: {c: Ctx; p: string[]; label: string; options: [string, string][]}) => (
  <label><span className="label">{label}{c.tag(p)}</span><select className="input" value={c.val(p) ?? ''} onChange={e => c.set(p, e.target.value)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>);
const Check = ({c, p, label}: {c: Ctx; p: string[]; label: string}) => (
  <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" checked={!!c.val(p)} onChange={e => c.set(p, e.target.checked)} />{label}{c.tag(p)}</label>);
const Words = ({c, p, label, max}: {c: Ctx; p: string[]; label: string; max: number}) => (
  <label className="sm:col-span-2"><span className="label">{label}{c.tag(p)}</span><input className="input" maxLength={max} value={c.val(p) ?? ''} onChange={e => c.set(p, e.target.value)} /></label>);

export default function KitForm({config, onChange, shape, fonts, images = true, error}: Props) {
  const shown = shape === 'all' ? config : forShape(config, shape);
  const val = (p: string[]) => getIn(shown, p);
  const set = (p: string[], v: unknown) => onChange(setIn(config, target(shape, p), v));
  const own = (p: string[]) => shape !== 'all' && getIn(config, target(shape, p)) !== undefined;
  const [busy, setBusy] = useState('');

  const c: Ctx = {val, set, tag: p => (own(p) ? <span className="ml-1 text-xs text-accent">own to this shape</span> : null)};
  const fontOptions = Object.entries(fonts).map(([k, v]) => [k, v] as [string, string]);
  const alignOptions: [string, string][] = [['left', 'Left'], ['center', 'Centre'], ['right', 'Right']];

  const textBlock = (name: 'headline' | 'subtitles' | 'overlay', title: string) => {
    const b = ['text', name];
    return (
      <div className="rounded-xl border border-line p-3">
        <p className="mb-2 font-semibold">{title}</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <Choice c={c} p={[...b, 'font']} label="Font" options={fontOptions} />
          <Slide c={c} p={[...b, 'size']} label="Size" min={36} max={140} step={2} />
          <Slide c={c} p={[...b, 'outline']} label="Outline" min={0} max={12} step={1} />
          <Slide c={c} p={[...b, 'position']} label="Height (down from the top)" min={0.02} max={0.85} step={0.01} text={percent} />
          <Choice c={c} p={[...b, 'align']} label="Line up" options={alignOptions} />
          <Slide c={c} p={[...b, 'margin']} label="Space at the sides" min={0} max={400} step={10} text={v => `${v} px`} />
          <div className="flex flex-wrap gap-3">
            <Color c={c} p={[...b, 'color']} label="Text" /><Color c={c} p={[...b, 'outline_color']} label="Outline" />
            {name === 'subtitles' && <Color c={c} p={[...b, 'highlight']} label="Spoken word" />}
          </div>
        </div>
      </div>);
  };
  const boxFields = (b: string[]) => (
    <div className="grid gap-3 sm:grid-cols-3">
      <Choice c={c} p={[...b, 'font']} label="Font" options={fontOptions} />
      <Slide c={c} p={[...b, 'size']} label="Size" min={20} max={200} step={2} />
      <Slide c={c} p={[...b, 'outline']} label="Outline" min={0} max={12} step={1} />
      <Pos c={c} p={[...b, 'x']} label={'Across (from the left)'} />
      <Pos c={c} p={[...b, 'y']} label={'Down (from the top)'} />
      <div className="flex flex-wrap items-end gap-3"><Color c={c} p={[...b, 'color']} label="Text" /><Color c={c} p={[...b, 'outline_color']} label="Outline" /></div>
      <Check c={c} p={[...b, 'box']} label="Put it on a coloured box" />
      {val([...b, 'box']) && <><Color c={c} p={[...b, 'box_color']} label="Box" /><Slide c={c} p={[...b, 'box_opacity']} label="Box opacity" min={0} max={1} step={0.05} text={percent} /></>}
    </div>);
  const modes: [string, string][] = [['inherit', 'Keep the video’s own'], ['off', 'None'], ['custom', 'Use the kit’s']];

  const send = async (kind: 'logo' | 'watermark', file: File) => {
    setBusy(kind);
    try {
      const res = await fetch(`/api/branding/images?kind=${kind}`, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': file.type || 'application/octet-stream'}, body: file});
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'The picture was not accepted');
      onChange(setIn(config, ['identity', kind === 'logo' ? 'logo' : 'watermark_image'], {key: body.key, name: file.name.slice(0, 100), width: body.width, height: body.height}));
    } catch (e: any) { error?.(e.message); } finally { setBusy(''); }
  };
  const picture = (kind: 'logo' | 'watermark', name: 'logo' | 'watermark_image', label: string, hint: string) => {
    const image = config.identity?.[name];
    return (
      <div className="rounded-xl border border-line p-3">
        <p className="font-semibold">{label}</p><p className="mb-2 text-xs text-muted">{hint}</p>
        {image ? <p className="mb-2 text-sm">{image.name || 'Picture'} · {image.width}×{image.height}</p> : <p className="mb-2 text-sm text-muted">None yet.</p>}
        <div className="flex gap-2">
          <label className="btn cursor-pointer"><UploadIcon size={16} aria-hidden />{busy === kind ? 'Uploading…' : image ? 'Replace' : 'Upload'}
            <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" disabled={!!busy} onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) send(kind, f); }} /></label>
          {image && <button type="button" className="btn" onClick={() => onChange(setIn(config, ['identity', name], null))}>Remove</button>}
        </div>
      </div>);
  };

  return (
    <div className="space-y-4">
      {images && <section className="card"><h2 className="h2 mb-3">1. Brand identity</h2>
        <div className="grid gap-3 sm:grid-cols-2">{picture('logo', 'logo', 'Logo', 'PNG, JPEG or WebP, up to 5 MB. Shown on the end card.')}
          {picture('watermark', 'watermark_image', 'Watermark picture (optional)', 'If empty, the logo is used as the watermark.')}</div></section>}
      <section className="card"><h2 className="h2 mb-3">2. Colours and typography</h2>
        <div className="flex flex-wrap items-end gap-4">
          {(['primary', 'secondary', 'accent', 'background'] as const).map(k => <label key={k}><span className="label capitalize">{k}</span>
            <input type="color" className="h-10 w-16 cursor-pointer" value={config.identity?.colors?.[k] || '#FFFFFF'} onChange={e => onChange(setIn(config, ['identity', 'colors', k], e.target.value.toUpperCase()))} /></label>)}
          <label><span className="label">Brand font</span><select className="input" value={config.identity?.font || 'sans'} onChange={e => onChange(setIn(config, ['identity', 'font'], e.target.value))}>{fontOptions.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        <p className="mt-2 text-xs text-muted">Colours are kept with the kit; choose where each is used below. Fonts are the ones installed on the studio server.</p></section>
      <section className="card space-y-3"><h2 className="h2">3. Headlines and subtitles</h2>
        {textBlock('headline', 'Headline')}{textBlock('subtitles', 'Subtitles (the spoken word is highlighted)')}{textBlock('overlay', 'Text on a clip')}</section>
      <section className="card space-y-3"><h2 className="h2">4. Watermark</h2>
        <Check c={c} p={['watermark', 'enabled']} label="Show a watermark on the whole video" />
        <div className="grid gap-3 sm:grid-cols-2">
          <Pos c={c} p={['watermark', 'x']} label={'Across (from the left)'} /><Pos c={c} p={['watermark', 'y']} label={'Down (from the top)'} />
          <Slide c={c} p={['watermark', 'size']} label="Size (share of the width)" min={0.04} max={0.6} step={0.01} text={percent} />
          <Slide c={c} p={['watermark', 'opacity']} label="Opacity" min={0.1} max={1} step={0.05} text={percent} />
        </div></section>
      <section className="card space-y-4"><h2 className="h2">5. Intro and outro</h2>
        <div className="rounded-xl border border-line p-3 space-y-3"><p className="font-semibold">Intro (text over the first seconds)</p>
          <Choice c={c} p={['intro', 'mode']} label="Intro" options={modes} />
          {val(['intro', 'mode']) === 'custom' && <><div className="grid gap-3 sm:grid-cols-3"><Words c={c} p={['intro', 'text']} label="Text" max={80} /><Slide c={c} p={['intro', 'seconds']} label="For" min={0.5} max={6} step={0.5} text={v => `${v} s`} /></div>{boxFields(['intro'])}</>}</div>
        <div className="rounded-xl border border-line p-3 space-y-3"><p className="font-semibold">Outro (an end card after the video)</p>
          <Choice c={c} p={['outro', 'mode']} label="Outro" options={modes} />
          {val(['outro', 'mode']) === 'custom' && <><div className="grid gap-3 sm:grid-cols-3"><Words c={c} p={['outro', 'text']} label="Text" max={80} /><Slide c={c} p={['outro', 'seconds']} label="For" min={1} max={8} step={0.5} text={v => `${v} s`} /><Color c={c} p={['outro', 'background']} label="Card colour" /></div>{boxFields(['outro'])}</>}</div>
        <div className="rounded-xl border border-line p-3 space-y-3"><p className="font-semibold">Call to action</p>
          <Check c={c} p={['cta', 'enabled']} label="Show a call to action at the end" />
          {val(['cta', 'enabled']) && <><div className="grid gap-3 sm:grid-cols-3"><Words c={c} p={['cta', 'text']} label="Text, for example Follow for more" max={60} /><Slide c={c} p={['cta', 'seconds']} label="Last" min={1} max={10} step={0.5} text={v => `${v} s`} /></div>{boxFields(['cta'])}</>}</div>
        <div className="rounded-xl border border-line p-3 space-y-3"><p className="font-semibold">End screen (logo on the end card)</p>
          <Check c={c} p={['end_screen', 'enabled']} label="Add an end screen" />
          {val(['end_screen', 'enabled']) && <div className="grid gap-3 sm:grid-cols-3"><Slide c={c} p={['end_screen', 'seconds']} label="For" min={2} max={10} step={0.5} text={v => `${v} s`} /><Check c={c} p={['end_screen', 'logo']} label="Show the logo" />
            <Pos c={c} p={['end_screen', 'logo_x']} label={'Logo across'} /><Pos c={c} p={['end_screen', 'logo_y']} label={'Logo down'} /><Slide c={c} p={['end_screen', 'logo_size']} label="Logo size" min={0.1} max={0.8} step={0.01} text={percent} /></div>}</div>
      </section>
    </div>);
}
