'use client';
// The video editor. What is on this timeline is what gets rendered; edits are saved as they are made.
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useCallback, useEffect, useRef, useState} from 'react';
import {ChevronLeft, ChevronRight, Play, Scissors, Trash2, Undo2} from 'lucide-react';
import {api} from '@/lib/api';
import {useAction, usePoll} from '@/lib/hooks';
import {clock} from '@/lib/format';
import {add, length, MIN, move, positions, remove, split, trim, type Clip, type Doc} from '@/lib/timeline';
import {Header, Problem, Progress} from '@/components/ui';
import ClipLook from '@/components/ClipLook';

const docOf = (view: any): Doc => ({clips: view.clips.map(({start, length: _, ...c}: any) => c), muted: view.muted, fit: view.fit, captions: view.captions, look: view.look, hook: view.hook,
  headline: view.headline, caption_words: view.caption_words, intro_text: view.intro_text, outro_text: view.outro_text});

export default function TimelinePage() {
  const {id} = useParams<{id: string}>();
  const [view, setView] = useState<any>(null);       // what the server last said
  const [doc, setDoc] = useState<Doc | null>(null);  // what is on screen
  const [history, setHistory] = useState<Doc[]>([]);
  const [selected, setSelected] = useState('');
  const [saved, setSaved] = useState<'saved' | 'saving' | 'failed'>('saved');
  const [saveError, setSaveError] = useState('');
  const [zoom, setZoom] = useState(60);              // pixels per second
  const [now, setNow] = useState(0);                 // position in the selected clip's file
  const action = useAction();
  const video = useRef<HTMLVideoElement>(null);
  const revision = useRef(0);
  const pending = useRef<Doc | null>(null);
  const sending = useRef<Promise<void> | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const adopt = useCallback((v: any) => {
    revision.current = v.revision;
    setView(v); setDoc(docOf(v)); setHistory([]); setSaved('saved'); setSaveError('');
    pending.current = null;
  }, []);
  const load = useCallback(() => api(`/stories/${id}/timeline`).then(adopt).catch(e => setSaveError(e.message)), [id, adopt]);
  useEffect(() => { load(); }, [load]);

  // One save at a time, always of the newest state.
  const flush = useCallback(async () => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    if (sending.current) await sending.current;
    const next = pending.current;
    if (!next) return;
    pending.current = null;
    sending.current = (async () => {
      try {
        const v = await api(`/stories/${id}/timeline`, {method: 'PUT', body: {revision: revision.current, ...next}});
        revision.current = v.revision;
        setView(v); setSaveError('');
        if (!pending.current) setSaved('saved');
      } catch (e: any) {
        pending.current ??= next;
        setSaved('failed'); setSaveError(e.message);
        throw e;
      } finally { sending.current = null; }
    })();
    await sending.current;
    if (pending.current) await flush();
  }, [id]);

  const change = useCallback((next: Doc, remember = true) => {
    if (!doc) return;
    if (remember) setHistory(h => [...h.slice(-49), doc]);
    setDoc(next); setSaved('saving');
    pending.current = next;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => { flush().catch(() => {}); }, 700);
  }, [doc, flush]);

  const undo = () => { const last = history.at(-1); if (last) { setHistory(history.slice(0, -1)); change(last, false); } };

  // Leaving the page saves what is waiting; closing the tab before it is saved asks first.
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (pending.current || sending.current) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => { window.removeEventListener('beforeunload', warn); flush().catch(() => {}); };
  }, [flush]);

  const working = view?.jobs.some((j: any) => j.status === 'queued' || j.status === 'running');
  usePoll(!!working, useCallback(async () => {
    const v = await api(`/stories/${id}/timeline`);
    if (!pending.current && !sending.current) setView(v);
  }, [id]), 1500);

  const clips = doc?.clips || [];
  const clip = clips.find(c => c.id === selected) || clips[0];
  const assets: Record<number, any> = Object.fromEntries((view?.footage || []).map((a: any) => [a.id, a]));
  const asset = clip && assets[clip.asset_id];

  // Show the first frame of the selected window.
  useEffect(() => { if (video.current && clip) video.current.currentTime = clip.in; setNow(clip?.in ?? 0); }, [clip?.id, clip?.in, asset?.url]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!view || !doc) return <Problem error={saveError} />;
  const {starts, total} = positions(clips);
  const index = clip ? clips.indexOf(clip) : -1;
  const setClips = (next: Clip[]) => change({...doc, clips: next});
  const patch = (p: Partial<Clip>) => setClips(clips.map(c => c.id === clip.id ? {...c, ...p} : c));
  const job = view.jobs[0];
  const canSplit = clip && now - clip.in >= MIN && clip.out - now >= MIN;

  const run = (name: string, path: string, body?: unknown) => action.run(name, async () => {
    await flush();
    await api(`/stories/${id}${path}`, {method: 'POST', body});
    setView(await api(`/stories/${id}/timeline`));
  });

  // The shape is a setting of the video, not of the timeline; a render in the old shape becomes out of date.
  const reshape = (aspect: string) => action.run('shape', async () => {
    await flush();
    await api(`/stories/${id}/settings`, {method: 'PATCH', body: {aspect}});
    adopt(await api(`/stories/${id}/timeline`));
  });

  // Drag a clip's edge: the window changes while dragging and is saved once, on release.
  const drag = (e: React.PointerEvent, c: Clip, edge: 'in' | 'out') => {
    e.preventDefault(); e.stopPropagation();
    setSelected(c.id);
    const from = e.clientX, before = doc, value = c[edge];
    let latest = before;
    const onMove = (ev: PointerEvent) => {
      latest = {...before, clips: trim(before.clips, c.id, edge, value + (ev.clientX - from) / zoom, assets[c.asset_id]?.duration)};
      setDoc(latest);
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      if (latest !== before) { setHistory(h => [...h.slice(-49), before]); change(latest, false); }
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  const play = () => { const v = video.current; if (v) { if (v.currentTime >= clip.out - 0.05 || v.currentTime < clip.in) v.currentTime = clip.in; v.play(); } };

  return (
    <>
      <Header title={view.title} sub={`Video editor · ${clock(total)} · ${view.aspect}`}>
        <span role="status" className={`text-sm ${saved === 'failed' ? 'text-bad' : 'text-muted'}`}>{saved === 'saved' ? 'All changes saved' : saved === 'saving' ? 'Saving…' : 'Not saved'}</span>
        <button className="btn" onClick={undo} disabled={!history.length}><Undo2 size={16} aria-hidden />Undo</button>
        {clip?.sound && <Link className="btn" href={`/speech/${id}?clip=${clip.id}`}>Subtitles</Link>}
        {view.aspect === '1:1' && <Link className="btn" href={`/framing/${id}`}>Framing</Link>}
        <Link className="btn" href={`/stories/${id}`}>Back to story</Link>
      </Header>
      <Problem error={saveError || action.error} />
      {saved === 'failed' && <button className="btn mb-4" onClick={load}>Reload the saved timeline</button>}
      {view.script_changed && <div className="card mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm">The script changed after this timeline was saved. Narration follows scene numbers, so check the lines below.</p>
        <button className="btn" onClick={() => confirm('Replace your timeline edits with the script’s clips?') && action.run('rebuild', async () => adopt(await api(`/stories/${id}/timeline/rebuild`, {method: 'POST', body: {revision: revision.current}})))}>Rebuild from the script</button>
      </div>}

      <div className="mb-4 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="card">
          {!clip && <p className="sub">The timeline is empty. Add a clip below.</p>}
          {clip && asset && (asset.duration
            ? <video ref={video} key={asset.url} src={asset.url} preload="metadata" playsInline controls className="max-h-96 w-full rounded-lg bg-black"
                onLoadedMetadata={e => { e.currentTarget.currentTime = clip.in; }}
                onTimeUpdate={e => { const v = e.currentTarget; setNow(v.currentTime); if (!v.paused && v.currentTime >= clip.out) v.pause(); }} />
            // eslint-disable-next-line @next/next/no-img-element
            : <img src={asset.url} alt="" className="max-h-96 w-full rounded-lg bg-black object-contain" />)}
          {clip && asset && !!asset.duration && <div className="mt-3 flex flex-wrap items-center gap-2">
            <button className="btn" onClick={play}><Play size={16} aria-hidden />Play clip</button>
            <button className="btn" onClick={() => setClips(trim(clips, clip.id, 'in', now, asset.duration))}>Start here</button>
            <button className="btn" onClick={() => setClips(trim(clips, clip.id, 'out', now, asset.duration))}>End here</button>
            <button className="btn" disabled={!canSplit} onClick={() => setClips(split(clips, clip.id, now))}><Scissors size={16} aria-hidden />Split here</button>
            <span className="text-sm text-muted">at {now.toFixed(1)} s of {asset.duration.toFixed(1)} s</span>
          </div>}
        </div>

        <div className="card space-y-3">
          {clip && <>
            <p className="font-semibold">Clip {index + 1} of {clips.length}: {asset?.title}</p>
            <div className="grid grid-cols-2 gap-2">
              <label><span className="label">Start in file (s)</span><input className="input" type="number" step={0.1} min={0} value={clip.in} onChange={e => setClips(trim(clips, clip.id, 'in', Number(e.target.value), asset?.duration))} /></label>
              <label><span className="label">End in file (s)</span><input className="input" type="number" step={0.1} value={clip.out} onChange={e => setClips(trim(clips, clip.id, 'out', Number(e.target.value), asset?.duration))} /></label>
              <label><span className="label">Narration</span><select className="input" value={clip.scene ?? ''} onChange={e => patch({scene: e.target.value === '' ? null : Number(e.target.value)})}>
                <option value="">None starts here</option>{view.lines.map((l: any) => <option key={l.scene} value={l.scene}>Line {l.scene + 1}</option>)}</select></label>
              <label><span className="label">Transition</span><select className="input" value={clip.transition || 'cut'} onChange={e => patch({transition: e.target.value as 'cut' | 'fade'})}><option value="cut">Cut</option><option value="fade">Fade through black</option></select></label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="col-span-full"><span className="label">Words on screen over this clip</span><input className="input" maxLength={80} value={clip.text || ''} onChange={e => patch({text: e.target.value})} /></label>
              <label className="col-span-full flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={!!clip.sound} onChange={e => patch({sound: e.target.checked})} />Play this clip&apos;s own sound loud (a quoted line)</label>
              <label><span className="label">Framing of this clip</span><select className="input" value={clip.fit || ''} onChange={e => patch({fit: (e.target.value || null) as Clip['fit']})}>
                <option value="">Same as the video</option><option value="crop">Full screen</option><option value="blur">Blurred background</option><option value="auto">Follow faces, whole picture when there are none</option></select></label>
              {(clip.fit || doc.fit) !== 'blur' && (clip.fit || doc.fit) && <label><span className="label">Keep in view: left to right</span><input type="range" className="w-full" min={0} max={1} step={0.05} value={clip.focus ?? 0.5} onChange={e => patch({focus: Number(e.target.value)})} /></label>}
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn" disabled={index === 0} onClick={() => setClips(move(clips, clip.id, index - 1))}><ChevronLeft size={16} aria-hidden />Earlier</button>
              <button className="btn" disabled={index === clips.length - 1} onClick={() => setClips(move(clips, clip.id, index + 1))}>Later<ChevronRight size={16} aria-hidden /></button>
              <button className="btn btn-danger" onClick={() => change(remove(doc, clip.id))}><Trash2 size={16} aria-hidden />Delete</button>
            </div>
          </>}
          <label className="block"><span className="label">Add a clip from this story’s footage</span>
            <select className="input" value="" onChange={e => { const a = assets[Number(e.target.value)]; if (a) { const next = add(clips, a); setClips(next); setSelected(next.at(-1)!.id); } }}>
              <option value="">Choose footage…</option>{view.footage.map((a: any) => <option key={a.id} value={a.id}>#{a.id} {a.title}</option>)}</select></label>
          <p className="text-sm"><Link className="link" href={`/stories/${id}`}>Find or import more footage</Link></p>
        </div>
      </div>

      <div className="card mb-4 grid gap-3 sm:grid-cols-3">
        <label><span className="label">Framing</span><select className="input" value={doc.fit || 'blur'} onChange={e => change({...doc, fit: e.target.value as 'crop' | 'blur', clips: doc.clips.map(c => c.fit === 'auto' ? {...c, fit: null} : c)})}>
          <option value="crop">Full screen</option><option value="blur">Blurred background</option></select></label>
        <label><span className="label">Captions</span><select className="input" value={String(doc.captions ?? true)} onChange={e => change({...doc, captions: e.target.value === 'true'})}>
          <option value="true">On</option><option value="false">Off</option></select></label>
        <label><span className="label">Voiceover</span><select className="input" disabled={!view.lines.length} value={String(view.lines.some((l: any) => !doc.muted.includes(l.scene)))}
          onChange={e => change({...doc, muted: e.target.value === 'true' ? [] : view.lines.map((l: any) => l.scene)})}>
          <option value="true">On</option><option value="false">Off (footage sound and music)</option></select></label>
      </div>

      <ClipLook storyId={id} aspect={view.aspect} doc={doc} clip={clip} change={change} reshape={reshape} />

      <div className="card mb-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <p className="h2">Timeline</p>
          <label className="flex items-center gap-2 text-sm text-muted">Zoom<input type="range" min={20} max={160} value={zoom} onChange={e => setZoom(Number(e.target.value))} /></label>
        </div>
        <div className="overflow-x-auto pb-2">
          <div style={{width: Math.max(total * zoom, 200)}}>
            <div className="relative mb-1 h-4 text-[11px] text-muted">{Array.from({length: Math.floor(total / 2) + 1}, (_, i) => <span key={i} className="absolute" style={{left: i * 2 * zoom}}>{clock(i * 2)}</span>)}</div>
            <div className="flex h-20" aria-label="Video track">
              {clips.map((c, i) => (
                <div key={c.id} role="button" tabIndex={0} draggable aria-pressed={c.id === clip?.id} aria-label={`Clip ${i + 1}, ${length(c).toFixed(1)} seconds`}
                  onClick={() => setSelected(c.id)} onKeyDown={e => e.key === 'Enter' && setSelected(c.id)}
                  onDragStart={e => e.dataTransfer.setData('text/clip', c.id)} onDragOver={e => e.preventDefault()}
                  onDrop={e => { e.preventDefault(); const moved = e.dataTransfer.getData('text/clip'); if (moved && moved !== c.id) setClips(move(clips, moved, i)); }}
                  className={`relative shrink-0 cursor-grab overflow-hidden rounded-md border-2 bg-ink bg-cover bg-center ${c.id === clip?.id ? 'border-accent' : 'border-line'}`}
                  style={{width: length(c) * zoom, backgroundImage: assets[c.asset_id]?.thumbnail ? `url("${assets[c.asset_id].thumbnail}")` : undefined}}>
                  <span className="absolute bottom-0 left-2 rounded bg-black/70 px-1 text-[11px] text-white">{i + 1} · {length(c).toFixed(1)}s</span>
                  <span onPointerDown={e => drag(e, c, 'in')} draggable={false} aria-label="Trim the start" className="absolute inset-y-0 left-0 w-2 cursor-ew-resize touch-none bg-accent/70" />
                  <span onPointerDown={e => drag(e, c, 'out')} draggable={false} aria-label="Trim the end" className="absolute inset-y-0 right-0 w-2 cursor-ew-resize touch-none bg-accent/70" />
                </div>
              ))}
            </div>
            <div className="relative mt-1 h-9" aria-label="Narration track">
              {view.lines.filter((l: any) => !l.muted && l.start !== null).map((l: any) => (
                <div key={l.scene} title={l.text} style={{left: l.start * zoom, width: l.seconds * zoom}}
                  className={`absolute inset-y-0 truncate rounded-md border px-2 text-xs leading-9 ${l.start + l.seconds > total + 0.05 ? 'border-bad bg-bad/10 text-bad' : 'border-line bg-panel2'}`}>
                  {l.scene + 1}. {l.text}
                </div>
              ))}
            </div>
          </div>
        </div>
        {!!view.lines.length && <ul className="mt-3 space-y-1 text-sm">
          {view.lines.map((l: any) => (
            <li key={l.scene}><label className="flex items-start gap-2">
              <input type="checkbox" className="mt-1" checked={!doc.muted.includes(l.scene)} onChange={e => change({...doc, muted: e.target.checked ? doc.muted.filter(n => n !== l.scene) : [...doc.muted, l.scene]})} />
              <span><span className="font-medium">Line {l.scene + 1}</span> <span className="text-muted">({l.seconds.toFixed(1)} s{l.voiced ? '' : ', not voiced yet: estimated'})</span> {l.text}</span>
            </label></li>
          ))}
        </ul>}
        {saved === 'saved' && view.problems.map((p: string) => <p key={p} className="mt-2 text-sm text-bad">{p}</p>)}
      </div>

      <div className="card">
        <p className="h2 mb-3">Voice, preview and render</p>
        <div className="mb-3 flex flex-wrap gap-2">
          {view.has_script && clips.length > 0 && !view.script_approved && <button className="btn" disabled={!!action.busy} onClick={() => run('approve', '/script/approve', {version: view.script_version})}>Approve script</button>}
          {view.needs_voice && <button className="btn" disabled={!view.script_approved || view.voice_current || !!working || !!action.busy} onClick={() => run('voice', '/voiceover')}>{view.voice_current ? 'Voiceover ready' : 'Generate voiceover'}</button>}
          <button className="btn" disabled={!clips.length || !!working || !!action.busy} onClick={() => run('preview', '/timeline/preview')}>Preview full video</button>
          <button className="btn btn-primary" disabled={(view.has_script && !view.script_approved) || (view.needs_voice && !view.voice_current) || !!view.problems.length || !!working || !!action.busy} onClick={() => run('render', '/render')}>Render final video</button>
        </div>
        {working && <div className="mb-3"><p className="mb-1 text-sm text-muted">{job.kind === 'preview' ? 'Making the preview' : job.kind === 'render' ? 'Rendering' : 'Working'}…</p><Progress value={job.progress} /></div>}
        {job?.status === 'failed' && <p className="mb-3 text-sm text-bad">{job.error}</p>}
        <div className="flex flex-wrap gap-6">
          {view.preview?.url && <figure>
            <figcaption className="mb-1 text-sm font-medium">Preview (small){!view.preview.current && <span className="text-accent"> · out of date</span>}</figcaption>
            <video key={view.preview.url} src={view.preview.url} controls className="w-56 rounded-xl bg-black" />
            {view.preview.notes.map((n: string) => <p key={n} className="mt-1 w-56 text-xs text-muted">{n}</p>)}
          </figure>}
          {view.render && <figure>
            <figcaption className="mb-1 text-sm font-medium">Final video{!view.render.current && <span className="text-accent"> · out of date</span>}</figcaption>
            <video key={view.render.url} src={view.render.url} poster={view.render.thumbnail} controls className="w-56 rounded-xl bg-black" />
            <div className="mt-2 flex gap-2"><a className="btn" href={view.render.url} download>Download MP4</a><Link className="btn" href={`/stories/${id}`}>Approve and publish</Link></div>
          </figure>}
        </div>
      </div>
    </>
  );
}
