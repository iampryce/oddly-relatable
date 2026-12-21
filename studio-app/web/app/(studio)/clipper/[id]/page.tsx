'use client';
// One long video: its analysis, the suggested moments, and the clips made from it.
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {BANDS, inBand, problem, stamp, type Moment} from '@/lib/clipper';
import {Badge, Empty, Header, Jobs, Problem} from '@/components/ui';

export default function ClipperVideo() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data, error, reload} = useData<any>(`/clipper/videos/${id}`);
  const action = useAction(reload);
  const player = useRef<HTMLVideoElement>(null);
  const stop = useRef<number | null>(null);
  const [band, setBand] = useState('all');
  const [custom, setCustom] = useState<[number, number]>([20, 40]);
  const [kind, setKind] = useState('');
  const [aspect, setAspect] = useState('1:1');
  const [edits, setEdits] = useState<Record<string, any>>({});
  const busy = ['waiting', 'importing', 'analysing'].includes(data?.state) || data?.made.some((m: any) => m.status === 'rendering');
  usePoll(!!busy, reload, 4000);
  if (!data) return <><Problem error={error} /><p className="sub">Loading…</p></>;

  const duration = data.video?.duration || 0;
  const [, , shortest, longest] = band === 'custom' ? ['', '', ...custom] as const : BANDS.find(b => b[0] === band)!;
  const moments = inBand(data.suggestions, shortest, longest, kind);
  const play = (from: number, to: number) => {
    const p = player.current;
    if (!p) return;
    p.currentTime = from; stop.current = to; p.play().catch(() => {}); p.scrollIntoView({block: 'nearest'});
  };
  const draft = (m: Moment) => ({start: m.start, end: m.end, headline: m.caption || '', hook: '', template: '', ...edits[m.id]});
  const change = (m: Moment, part: object) => setEdits({...edits, [m.id]: {...draft(m), ...part}});
  const make = (m: Moment) => {
    const d = draft(m), t = data.templates.find((x: any) => x.name === d.template);
    return action.run(`make${m.id}`, () => api(`/clipper/videos/${id}/clips`, {body: {start: d.start, end: d.end, title: m.title, headline: d.headline,
      hook: d.hook, suggestion_id: m.id, aspect, look: t ? {top: t} : null}}));
  };

  return (
    <>
      <Header title={data.title} sub={data.video ? `${stamp(duration)} · transcript ${data.transcript}` : 'No file yet'}>
        <Link className="btn" href="/clipper">Back to library</Link>
        <button className="btn btn-danger" disabled={!!action.busy} onClick={() => confirm(`Delete this video and its ${data.made.length} clip${data.made.length === 1 ? '' : 's'} for good? The files are removed from the server, so download anything you want to keep first. Published clips are kept.`)
          && action.run('gone', async () => { await api(`/clipper/videos/${id}`, {method: 'DELETE'}); router.push('/clipper'); })}>Delete video</button>
      </Header>
      <Problem error={action.error || error} />
      {data.job && data.job.status !== 'done' && <div className="card mb-4"><Jobs jobs={[data.job]} retry={j => action.run('retry', () => api(`/jobs/${j}/retry`, {method: 'POST'}))} /></div>}
      {data.video && <video ref={player} src={data.video.url} controls preload="metadata" className="mb-4 aspect-video max-h-96 w-full rounded-xl bg-black"
        onTimeUpdate={e => { if (stop.current !== null && e.currentTarget.currentTime >= stop.current) { e.currentTarget.pause(); stop.current = null; } }} />}
      {data.video && data.state === 'imported' && <button className="btn btn-primary mb-4" disabled={!!action.busy} onClick={() => action.run('go', () => api(`/clipper/videos/${id}/analyse`, {method: 'POST'}))}>Analyse this video</button>}

      {data.state === 'ready' && <>
        <section className="card mb-4">
          <div className="flex flex-wrap items-end gap-3">
            <label><span className="label">Shape of new clips</span><select className="input" value={aspect} onChange={e => setAspect(e.target.value)}>
              <option value="1:1">Square video, caption on black</option><option value="9:16">Full reel (9:16)</option></select></label>
            <label><span className="label">Length</span><select className="input" value={band} onChange={e => setBand(e.target.value)}>
              {BANDS.map(b => <option key={b[0]} value={b[0]}>{b[1]}</option>)}<option value="custom">Custom…</option></select></label>
            {band === 'custom' && [0, 1].map(i => <label key={i}><span className="label">{i ? 'Longest (s)' : 'Shortest (s)'}</span>
              <input type="number" className="input w-28" min={5} max={90} value={custom[i]} onChange={e => setCustom(i ? [custom[0], Number(e.target.value)] : [Number(e.target.value), custom[1]])} /></label>)}
            <label><span className="label">Kind</span><select className="input" value={kind} onChange={e => setKind(e.target.value)}>
              <option value="">All kinds</option>{Object.entries(data.kinds).map(([k, v]) => <option key={k} value={k}>{String(v)}</option>)}</select></label>
            <button className="btn" disabled={!!action.busy} onClick={() => action.run('more', async () => {
              const out = await api(`/clipper/videos/${id}/more`, {body: band === 'all' ? {} : {shortest, longest}});
              if (!out.added) throw new Error('No further passages of that length. Try another length, or choose from the transcript.');
            })}>{action.busy === 'more' ? 'Looking…' : 'Find more moments'}</button>
            <Link className="btn" href={`/clips/${id}`}>Choose from the transcript</Link>
          </div>
          <p className="sub mt-3 text-sm">Suggestions come from the words, loud moments and scene changes. They do not understand the story: watch before you use one. For a closer reading, ask Claude: “Suggest clips for video {id} in the clipper.”</p>
        </section>

        {!moments.length && <Empty title="No suggestions of that kind">Change the length or kind, or find more moments.</Empty>}
        <ul className="space-y-3">{moments.map((m: Moment) => {
          const d = draft(m), wrong = problem(d.start, d.end, duration);
          return <li key={m.id} className="card">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-sm">
              <Badge value="muted" label={data.kinds[m.kind] || m.kind} />{m.source === 'claude' && <Badge value="running" label="chosen by Claude" />}
              <span className="text-muted">{stamp(m.start)} – {stamp(m.end)} · {(m.end - m.start).toFixed(0)} s</span>
              {m.story_id && <Link className="link" href={`/timeline/${m.story_id}`}>Clip made: open it</Link>}
            </div>
            <p className="font-semibold">{m.title}</p>
            <p className="sub text-sm">{m.description}</p>
            <p className="text-sm"><span className="text-muted">Why: </span>{m.reason}</p>
            {m.transcript && <details className="mt-1 text-sm"><summary className="tap">Transcript</summary><p>{m.transcript}</p></details>}
            <div className="mt-3 grid gap-3 sm:grid-cols-[7rem_7rem_1fr]">
              <label><span className="label">Start (s)</span><input type="number" step={0.5} className="input" value={d.start} onChange={e => change(m, {start: Number(e.target.value)})} /></label>
              <label><span className="label">End (s)</span><input type="number" step={0.5} className="input" value={d.end} onChange={e => change(m, {end: Number(e.target.value)})} /></label>
              <label><span className="label">Caption template</span><select className="input" value={d.template} onChange={e => change(m, {template: e.target.value,
                headline: data.templates.find((t: any) => t.name === e.target.value)?.text ?? d.headline})}>
                <option value="">None</option>{data.templates.map((t: any) => <option key={t.name} value={t.name}>{t.name}</option>)}</select></label>
            </div>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label><span className="label">Top caption</span><input className="input" maxLength={80} value={d.headline} onChange={e => change(m, {headline: e.target.value})} /></label>
              <label><span className="label">Opening hook (first 2.5 s, optional)</span><input className="input" maxLength={80} value={d.hook} onChange={e => change(m, {hook: e.target.value})} /></label>
            </div>
            {wrong && <p className="mt-2 text-sm text-bad">{wrong}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn" onClick={() => play(d.start, d.end)}>Preview</button>
              <button className="btn btn-primary" disabled={!!wrong || !!action.busy} onClick={() => make(m)}>{action.busy === `make${m.id}` ? 'Starting…' : aspect === '1:1' ? 'Make square clip' : 'Make reel'}</button>
              <button className="btn" disabled={!!action.busy} onClick={() => action.run('no', () => api(`/clipper/videos/${id}/suggestions/${m.id}/dismiss`, {method: 'POST'}))}>Not this one</button>
            </div>
          </li>;
        })}</ul>
      </>}

      {!!data.made.length && <>
        <h2 className="h2 mb-2 mt-8">Clips from this video</h2>
        <p className="sub mb-3">Open a clip to trim it, reposition it, edit subtitles and captions, then approve and publish.</p>
        <div className="grid-cards items-start">{data.made.map((m: any) => <div key={m.story_id} className="card">
          {m.video ? <video src={m.video} poster={m.thumbnail} controls preload="none" className="mb-2 aspect-[9/16] w-full rounded-lg bg-black" />
            : <p className="sub mb-2">{m.status === 'failed' ? m.error : 'Making this clip…'}</p>}
          <p className="mb-2 font-semibold leading-snug">{m.title}</p>
          <button className="btn btn-danger mb-2" disabled={!!action.busy} onClick={() => confirm(`Delete the clip “${m.title}” for good? Download it first if you want to keep it.`)
            && action.run(`del${m.story_id}`, () => api(`/clipper/clips/${m.story_id}`, {method: 'DELETE'}))}>Delete clip</button>
          {m.out_of_date && <p className="mb-2 text-sm text-accent">Edited since this was rendered.</p>}
          <div className="flex flex-wrap items-center gap-2"><Badge value={m.approved ? 'approved' : m.status} />
            <Link className="btn btn-primary" href={`/timeline/${m.story_id}`}>Edit</Link>
            {m.video && <a className="btn" href={m.video} download>Download</a>}
            <Link className="btn" href={`/stories/${m.story_id}`}>Publish</Link></div>
        </div>)}</div>
      </>}
    </>
  );
}
