'use client';
// Framing review: for each clip, the shots the picture was split into and where the square crop sits in each.
// Nothing here is used by a render until the owner presses Approve.
import Link from 'next/link';
import {useParams} from 'next/navigation';
import {useCallback, useEffect, useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {centreAt, clock, isHeld, STATE_TEXT, warning, type Shot} from '@/lib/framing';
import {Badge, Header, Problem, Progress} from '@/components/ui';

export default function Framing() {
  const {id} = useParams<{id: string}>();
  const {data, error, reload} = useData<any>(`/reframe/stories/${id}`);
  const action = useAction(reload);
  const [job, setJob] = useState<any>(null);
  const busy = job && ['queued', 'running'].includes(job.status);

  const look = useCallback(async () => {
    const jobs = await api<any[]>('/jobs');
    const j = jobs.find(x => x.kind === 'reframe' && x.project_id === +id);
    setJob(j || null);
    if (j && !['queued', 'running'].includes(j.status)) reload();
  }, [id, reload]);
  useEffect(() => { look().catch(() => {}); }, [look]);
  usePoll(!!busy, () => look().catch(() => {}), 2500);

  if (!data) return <><Header title="Framing" /><Problem error={error || action.error} /></>;
  const analyse = (clip?: string, replace = false) => action.run('analyse', async () => { await api(`/reframe/stories/${id}/analyse`, {body: {clip, replace}}); await look(); });

  return (
    <>
      <Header title="Framing" sub={`Shot by shot · ${data.aspect}`}>
        <Link className="btn" href={`/timeline/${id}`}>Back to the editor</Link>
      </Header>
      <Problem error={action.error || error} />
      {busy && <div className="card mb-4"><p className="mb-2 text-sm" role="status">{job.log?.split('\n').filter(Boolean).pop() || 'Working out the framing…'}</p><Progress value={job.progress || 5} /></div>}
      {job?.status === 'failed' && <div className="card mb-4"><p className="text-sm text-bad">{job.error}</p></div>}
      <p className="mb-4 text-sm text-muted">The picture is wider than the square, so each shot shows one part of it. Pick where the square sits for each shot. The finished video fills the square: nothing is blurred or padded.</p>
      {data.clips.map((c: any) => <Clip key={c.id} clip={c} story={id} revision={data.revision} busy={!!busy || !!action.busy} analyse={(replace: boolean) => analyse(c.id, replace)} action={action} reload={reload} />)}
    </>
  );
}

function Clip({clip, story, revision, busy, analyse, action, reload}: any) {
  const r = clip.reframe;
  const base = `/reframe/stories/${story}/clips/${clip.id}`;
  const [looked, setLooked] = useState(false);
  const [all, setAll] = useState(0.5);
  const send = (path: string, method = 'POST', body: object = {revision}) => action.run(path, async () => { await api(path, {method, body}); await reload(); });
  return (
    <section className="card mb-6" aria-label={`Clip ${clip.number}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <p className="h2">Clip {clip.number}</p><Badge value={clip.status} />
        <span className="text-sm text-muted">{clip.title} · {clock(clip.in)} to {clock(clip.out)}</span>
      </div>
      <p className="mb-3 text-sm text-muted" role="status">{STATE_TEXT[clip.status]}</p>
      <div className="mb-3 flex flex-wrap gap-2">
        <button className="btn btn-primary" disabled={busy || !clip.can_frame} onClick={() => {
          const keep = r && (clip.status === 'approved' || r.shots.some((s: Shot) => s.manual));
          if (keep && !confirm('This framing is approved or was changed by hand. Working it out again replaces it, and the new one must be approved again. The old one is kept: you can bring it back. Continue?')) return;
          analyse(!!keep);
        }}>{r ? 'Work it out again' : 'Work out the framing'}</button>
        {r?.previous && <button className="btn" disabled={busy} onClick={() => confirm('Bring back the earlier framing? It must be approved again.') && send(`${base}/restore`)}>Bring back the earlier framing</button>}
        {r && clip.status !== 'stale' && <span className="flex items-center gap-2 text-sm">
          <label>One position for every shot <input type="range" min={0} max={1} step={0.01} value={all} onChange={e => setAll(+e.target.value)} aria-label="Square position for every shot" /></label>
          <button className="btn" disabled={busy} onClick={() => confirm(`Hold the square at ${Math.round(all * 100)}% for every shot of this clip?`) && send(`${base}/shots`, 'PUT', {revision, centre: all})}>Use for all shots</button></span>}
        {r && <button className="btn btn-danger" disabled={busy} onClick={() => confirm('Throw this framing away and go back to the old cropping?') && send(`${base}/discard`)}>Throw it away</button>}
      </div>
      {r && clip.status !== 'stale' && <>
        <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {r.shots.map((s: Shot, i: number) => <ShotCard key={`${i}-${s.start}-${JSON.stringify(s.keys)}`} shot={s} n={i} base={base} revision={revision} busy={busy} send={send} />)}
        </ol>
        <div className="mt-4 border-t border-line pt-3">
          <label className="mb-3 flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={looked} onChange={e => setLooked(e.target.checked)} />
            I looked at every shot and the crop is right.</label>
          <button className="btn btn-primary" disabled={!looked || busy || clip.status === 'approved'} onClick={() => send(`${base}/approve`)}>
            {clip.status === 'approved' ? 'Approved' : 'Approve this framing'}</button>
        </div>
      </>}
    </section>
  );
}

function ShotCard({shot, n, base, revision, busy, send}: {shot: Shot; n: number; base: string; revision: number; busy: boolean; send: Function}) {
  const mid = (shot.start + shot.end) / 2;
  const [centre, setCentre] = useState(centreAt(shot, mid));
  const [shown, setShown] = useState(centre);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const slide = (v: number) => { setCentre(v); clearTimeout(timer.current); timer.current = setTimeout(() => setShown(v), 250); };
  useEffect(() => () => clearTimeout(timer.current), []);
  const warn = warning(shot);
  const src = `/api${base}/shots/${n}.jpg?at=${mid.toFixed(3)}&centre=${shown.toFixed(4)}`;
  return (
    <li className="rounded-lg border border-line p-2">
      <img src={src} alt={`Shot ${n + 1}: the square cropped at ${Math.round(shown * 100)}% from the left`} className="mb-2 w-full rounded bg-black" loading="lazy" />
      <p className="text-sm font-semibold">Shot {n + 1} · {clock(shot.start)} to {clock(shot.end)}</p>
      <p className="text-xs text-muted">{shot.faces} {shot.faces === 1 ? 'face' : 'faces'} · {isHeld(shot) ? 'held still' : 'follows the action'}{shot.manual ? ' · set by you' : ''}{shot.action ? ' · movement' : ''}</p>
      {shot.note && <p className="text-xs text-muted">{shot.note}</p>}
      {warn && <p className="text-xs text-bad">{warn}</p>}
      <label className="mt-2 block text-xs">Square position (left to right)
        <input type="range" min={0} max={1} step={0.01} value={centre} className="w-full" onChange={e => slide(+e.target.value)} />
      </label>
      <button className="btn mt-1 min-h-8 px-2 py-0 text-xs" disabled={busy || Math.abs(centre - centreAt(shot, mid)) < 0.005}
        onClick={() => send(`${base}/shots/${n}`, 'PUT', {revision, centre})}>Hold the square here for this shot</button>
    </li>
  );
}
