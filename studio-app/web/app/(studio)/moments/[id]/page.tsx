'use client';
import {useRef, useState} from 'react';
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {clock} from '@/lib/format';
import {Empty, Header, Jobs, Problem, Thumb} from '@/components/ui';
import Upload from '@/components/Upload';

// A long video is cut into its shots; the ticked ones go to the end of the video editor's timeline, in the order ticked.
export default function Moments() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data, error, reload} = useData<any>(`/stories/${id}/moments`);
  const action = useAction(reload);
  const [query, setQuery] = useState('');
  const [films, setFilms] = useState<any[] | null>(null);
  const [checked, setChecked] = useState<string[]>([]);
  const [video, setVideo] = useState<number | null>(null);
  const [lively, setLively] = useState(false);
  const [picked, setPicked] = useState<number[]>([]);
  const [playing, setPlaying] = useState<any>(null);
  const player = useRef<HTMLVideoElement>(null);
  const working = data?.jobs.some((j: any) => j.status === 'queued' || j.status === 'running');
  usePoll(!!working, reload, 3000);
  if (!data) return <><Problem error={error} /><p className="sub">Loading…</p></>;
  const current = data.videos.find((v: any) => v.id === video) || data.videos[data.videos.length - 1];
  const shots: any[] = current?.shots ? [...current.shots].sort((a, b) => lively ? b.move - a.move : a.n - b.n) : [];
  const play = (s: any) => { setPlaying(s); const p = player.current; if (p) { p.currentTime = s.start; p.play().catch(() => {}); p.scrollIntoView({block: 'nearest'}); } };
  const tick = (n: number) => setPicked(o => o.includes(n) ? o.filter(x => x !== n) : o.length < 40 ? [...o, n] : o);
  return (
    <>
      <Header title="Cut moments from a long video" sub={data.title}>
        <Link className="btn" href={`/stories/${id}`}>Back to story</Link>
        {!!data.clips && <Link className="btn" href={`/timeline/${id}`}>Open the video editor ({data.clips} clip{data.clips > 1 ? 's' : ''})</Link>}
      </Header>
      <Problem error={action.error || error} />

      <section className="card mb-4">
        <h2 className="h2 mb-1">1. Get a film</h2>
        <p className="sub mb-3">Feature films at the Internet Archive that are marked public domain. Uploaders set that mark, so check the film before you publish. The soundtrack is removed, because music on an online copy is often newer than the film.</p>
        <form className="mb-3 flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); action.run('find', async () => setFilms(await api(`/films?q=${encodeURIComponent(query)}`))); }}>
          <input className="input max-w-sm flex-1" value={query} onChange={e => setQuery(e.target.value)} placeholder="Keaton, chase, romance, western…" aria-label="Search films" />
          <button className="btn btn-primary" disabled={!!action.busy}>{action.busy === 'find' ? 'Searching…' : query.trim() ? 'Search films' : 'Show popular films'}</button>
        </form>
        {films && !films.length && <p className="sub">No film matched. Try one word, such as a name or a genre.</p>}
        {!!films?.length && <div className="grid-cards items-start">{films.map(f => <div key={f.identifier} className="card">
          <Thumb src={f.thumbnail_url} className="mb-2 aspect-video" />
          <p className="font-semibold leading-snug">{f.title}{f.year && ` (${f.year})`}</p>
          <a className="link tap text-sm" href={f.page_url} target="_blank" rel="noreferrer">Watch and check it ↗</a>
          <label className="my-2 flex items-center gap-3 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={checked.includes(f.identifier)}
            onChange={e => setChecked(o => e.target.checked ? [...o, f.identifier] : o.filter(x => x !== f.identifier))} />I checked that it is public domain</label>
          <button className="btn w-full" disabled={!checked.includes(f.identifier) || !!action.busy || working}
            onClick={() => action.run(f.identifier, async () => { await api(`/stories/${id}/films`, {body: {identifier: f.identifier, checked: true}}); setFilms(null); setVideo(null); setPicked([]); })}>Get this film and cut it</button>
        </div>)}</div>}
        <div className="mt-3"><p className="sub mb-2">Or cut a long video of your own, one you have permission for, or a film for your commentary:</p><Upload projectId={Number(id)} onDone={reload} /></div>
      </section>

      {!!data.jobs.length && data.jobs[0].status !== 'done' && <div className="card mb-4"><Jobs jobs={data.jobs.slice(0, 1)} retry={j => action.run('retry', () => api(`/jobs/${j}/retry`, {method: 'POST'}))} /></div>}

      <h2 className="h2 mb-2">2. Pick the moments worth watching</h2>
      {!current ? <Empty title="No long video in this story yet">Get a film or import a video of a minute or more.</Empty> : <>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          {data.videos.length > 1 && <select className="input max-w-sm" aria-label="Video" value={current.id} onChange={e => { setVideo(Number(e.target.value)); setPicked([]); setPlaying(null); }}>
            {data.videos.map((v: any) => <option key={v.id} value={v.id}>{v.title}</option>)}</select>}
          <p className="sub">{current.title} · {clock(current.duration)}{current.shots && ` · ${current.shots.length} shots`}</p>
          {current.shots && <label className="ml-auto flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" className="size-5" checked={lively} onChange={e => setLively(e.target.checked)} />Most movement first</label>}
        </div>
        {!current.shots ? <button className="btn btn-primary" disabled={!!action.busy || working} onClick={() => action.run('cut', () => api(`/stories/${id}/moments/cut`, {body: {asset_id: current.id}}))}>Cut this video into shots</button> : <>
          <video ref={player} key={current.id} src={current.url} controls preload="metadata" className="mb-3 aspect-video max-h-80 w-full rounded-xl bg-black"
            onTimeUpdate={e => { if (playing && e.currentTarget.currentTime >= playing.end) { e.currentTarget.pause(); setPlaying(null); } }} />
          <p className="sub mb-3">Press a picture to watch that shot. Movement helps to find action but misses some great moments, so look through them all.</p>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6" aria-label="Shots">
            {shots.map(s => <li key={s.n} className={`rounded-lg border p-1 ${picked.includes(s.n) ? 'border-accent bg-accent/10' : 'border-line'}`}>
              <button type="button" className="block w-full cursor-pointer" onClick={() => play(s)} aria-label={`Watch shot at ${clock(s.start)}`}><Thumb src={s.picture} className="aspect-video" /></button>
              <label className="flex min-h-11 items-center gap-2 text-xs text-muted"><input type="checkbox" className="size-5 shrink-0" checked={picked.includes(s.n)} onChange={() => tick(s.n)} />
                {clock(s.start)} · {(s.end - s.start).toFixed(0)} s{picked.includes(s.n) && <span className="ml-auto font-semibold text-accent">{picked.indexOf(s.n) + 1}</span>}</label>
            </li>)}
          </ul>
        </>}
      </>}

      {!!picked.length && <div className="card sticky bottom-3 z-20 mt-3 flex flex-wrap items-center gap-3 border-accent/60 shadow-lg" role="region" aria-label="Picked moments">
        <p className="font-semibold">{picked.length} picked · {picked.reduce((t, n) => { const s = current.shots[n]; return t + Math.min(30, s.end - s.start); }, 0).toFixed(0)} s</p>
        <button type="button" className="link tap text-sm" onClick={() => setPicked([])}>Clear</button>
        <button type="button" className="btn btn-primary ml-auto" disabled={!!action.busy}
          onClick={() => action.run('add', async () => { await api(`/stories/${id}/moments`, {body: {asset_id: current.id, shots: picked}}); router.push(`/timeline/${id}`); })}>
          {action.busy === 'add' ? 'Adding…' : 'Add to my video'}</button>
      </div>}
    </>
  );
}
