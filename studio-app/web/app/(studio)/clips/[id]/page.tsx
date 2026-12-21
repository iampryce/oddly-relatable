'use client';
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {clock} from '@/lib/format';
import {MOST, problem, request, seconds, silence, span, type Passage, type Sentence} from '@/lib/clips';
import {Badge, Empty, Header, Jobs, Problem} from '@/components/ui';
import Upload from '@/components/Upload';

// Upload a long video, read its speech, choose passages (or ask Claude to), and get a short video of each.
export default function Clips() {
  const {id} = useParams<{id: string}>();
  const {data, error, reload} = useData<any>(`/stories/${id}/clips`);
  const action = useAction(reload);
  const [video, setVideo] = useState<number | null>(null);
  const [list, setList] = useState<Passage[]>([]);
  const [aspect, setAspect] = useState('9:16');
  const [first, setFirst] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  const stop = useRef<number | null>(null);
  const reading = data?.jobs.some((j: any) => j.status === 'queued' || j.status === 'running');
  const rendering = data?.made.some((m: any) => m.status === 'rendering');
  usePoll(!!(reading || rendering), reload, 4000);
  if (!data) return <><Problem error={error} /><p className="sub">Loading…</p></>;
  const current = data.videos.find((v: any) => v.id === video) || data.videos[data.videos.length - 1];
  const lines: Sentence[] = current?.sentences || [];
  const play = (from: number, to: number) => { const p = player.current; if (p) { p.currentTime = lines[from].start; stop.current = lines[to].end; p.play().catch(() => {}); p.scrollIntoView({block: 'nearest'}); } };
  const tap = (i: number) => {
    if (first === null) { setFirst(i); return; }
    const [from, to] = span(first, i);
    setList([...list, {from, to, title: lines[from].text.slice(0, 60), headline: ''}]);
    setFirst(null);
  };
  const change = (n: number, part: Partial<Passage>) => setList(list.map((p, i) => i === n ? {...p, ...part} : p));
  const ask = current ? `Make 5 short clips from video ${current.id} in story ${id}. Read the whole transcript first.` : '';
  return (
    <>
      <Header title="Make short clips" sub="From a long video of yours, or one its creator lets you clip.">
        <Link className="btn" href={`/stories/${id}`}>Back to story</Link>
      </Header>
      <Problem error={action.error || error} />

      <section className="card mb-4">
        <h2 className="h2 mb-1">1. Your long video</h2>
        <p className="sub mb-3">A podcast, stream or interview, up to 500 MB. Choose “I made it”, or record the creator&apos;s written permission. The studio does not download videos from YouTube or other platforms.</p>
        <Upload projectId={Number(id)} onDone={() => { setList([]); setVideo(null); reload(); }} />
      </section>

      {!current ? <Empty title="No video yet">Import a video with speech in it.</Empty> : <>
        {data.videos.length > 1 && <select className="input mb-3 max-w-sm" aria-label="Video" value={current.id} onChange={e => { setVideo(Number(e.target.value)); setList([]); setFirst(null); }}>
          {data.videos.map((v: any) => <option key={v.id} value={v.id}>{v.title}</option>)}</select>}
        <video ref={player} key={current.id} src={current.url} controls preload="metadata" className="mb-3 aspect-video max-h-80 w-full rounded-xl bg-black"
          onTimeUpdate={e => { if (stop.current !== null && e.currentTarget.currentTime >= stop.current) { e.currentTarget.pause(); stop.current = null; } }} />

        {!!data.jobs.length && data.jobs[0].status !== 'done' && <div className="card mb-4"><Jobs jobs={data.jobs} retry={j => action.run('retry', () => api(`/jobs/${j}/retry`, {method: 'POST'}))} /></div>}

        {!current.sentences ? <section className="card mb-4">
          <h2 className="h2 mb-1">2. Read what is said</h2>
          <p className="sub mb-3">Free, on your own server. A long video takes a while; you can leave this page.</p>
          <button className="btn btn-primary" disabled={!!action.busy || reading} onClick={() => action.run('read', () => api(`/stories/${id}/speech`, {body: {asset_id: current.id}}))}>{reading ? 'Reading…' : 'Read the speech'}</button>
        </section> : <>
          <section className="card mb-4 border-accent/40">
            <h2 className="h2 mb-1">2. Let Claude choose</h2>
            <p className="sub mb-2">Send this to Claude, then watch the clips it makes below.</p>
            <p className="mb-2 rounded-lg bg-panel2 p-3 text-sm">{ask}</p>
            <button type="button" className="btn" onClick={() => navigator.clipboard.writeText(ask).then(() => setCopied(true))}>{copied ? 'Copied' : 'Copy'}</button>
          </section>
          <section className="card mb-4">
            <h2 className="h2 mb-1">Or choose yourself</h2>
            <p className="sub mb-3">{first === null ? 'Tap the first sentence of a clip.' : 'Now tap its last sentence.'}</p>
            <ol className="max-h-96 overflow-y-auto" aria-label="Transcript">
              {lines.map((l, i) => <li key={i}><button type="button" onClick={() => tap(i)} aria-pressed={first === i}
                className={`flex w-full cursor-pointer gap-3 rounded-lg px-2 py-2.5 text-left text-sm ${first === i ? 'bg-accent/15' : list.some(p => i >= p.from && i <= p.to) ? 'bg-panel2' : 'hover:bg-panel2/60'}`}>
                <span className="w-12 shrink-0 text-muted">{clock(l.start)}</span><span>{l.text}</span></button></li>)}
            </ol>
          </section>
          {!!list.length && <section className="card mb-4">
            <h2 className="h2 mb-3">Your clips</h2>
            <ul className="space-y-3">{list.map((p, n) => <li key={`${p.from}-${p.to}-${n}`} className="rounded-xl border border-line p-3">
              <div className="mb-2 flex flex-wrap items-center gap-3 text-sm"><span className="text-muted">{clock(lines[p.from].start)} · {seconds(lines, p).toFixed(0)} s</span>
                <button type="button" className="link tap" onClick={() => play(p.from, p.to)}>Listen</button>
                <button type="button" className="tap ml-auto text-muted hover:text-bad" onClick={() => setList(list.filter((_, i) => i !== n))}>Remove</button></div>
              <label className="mb-2 block"><span className="label">Title</span><input className="input" maxLength={100} value={p.title} onChange={e => change(n, {title: e.target.value})} /></label>
              <label className="block"><span className="label">Headline on the video (optional)</span><input className="input" maxLength={80} value={p.headline} onChange={e => change(n, {headline: e.target.value})} /></label>
              {problem(lines, p) && <p className="mt-2 text-sm text-bad">{problem(lines, p)}</p>}
              {silence(lines, p) > 3 && <p className="mt-2 text-sm text-bad">{silence(lines, p).toFixed(0)} s in this clip has no talking. Listen before you make it.</p>}
            </li>)}</ul>
            <label className="mt-3 block max-w-xs"><span className="label">Shape</span><select className="input" value={aspect} onChange={e => setAspect(e.target.value)}>
              <option value="9:16">Full reel (9:16)</option><option value="1:1">Square video, caption on black</option></select></label>
            <button type="button" className="btn btn-primary mt-3" disabled={!!action.busy || list.length > MOST || list.some(p => !!problem(lines, p))}
              onClick={() => action.run('make', async () => { await api(`/stories/${id}/clips`, {body: {asset_id: current.id, clips: request(lines, list).map(c => ({...c, aspect}))}}); setList([]); })}>
              {action.busy === 'make' ? 'Starting…' : `Make ${list.length} clip${list.length > 1 ? 's' : ''}`}</button>
          </section>}
        </>}
      </>}

      {!!data.made.length && <>
        <h2 className="h2 mb-2">Clips from this video</h2>
        <p className="sub mb-3">Watch each one. Open it to change the framing, approve it and publish.</p>
        <div className="grid-cards items-start">{data.made.map((m: any) => <div key={m.story_id} className="card">
          {m.video ? <video src={m.video} poster={m.thumbnail} controls preload="none" className="mb-2 aspect-[9/16] w-full rounded-lg bg-black" />
            : <p className="sub mb-2">{m.status === 'failed' ? m.error : 'Making this clip…'}</p>}
          <p className="mb-2 font-semibold leading-snug">{m.title}</p>
          <div className="flex flex-wrap items-center justify-between gap-2"><Badge value={m.approved ? 'approved' : m.status} />
            <Link className="btn" href={`/stories/${m.story_id}`}>Open</Link></div>
        </div>)}</div>
      </>}
    </>
  );
}
