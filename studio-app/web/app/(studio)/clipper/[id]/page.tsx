'use client';
// One long video: its analysis, the suggested moments, and the clips made from it.
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {BANDS, inBand, stamp} from '@/lib/clipper';
import {counts, STATES, type State} from '@/lib/review';
import CandidateCard, {type Candidate} from '@/components/Candidate';
import {Badge, Empty, Header, Jobs, Problem} from '@/components/ui';

export default function ClipperVideo() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data, error, reload} = useData<any>(`/clipper/videos/${id}`);
  const action = useAction(reload);
  const [band, setBand] = useState('all');
  const [custom, setCustom] = useState<[number, number]>([20, 40]);
  const [kind, setKind] = useState('');
  const [aspect, setAspect] = useState('1:1');
  const [state, setState] = useState<State | ''>('');
  const source = useData<any>(data?.video ? `/clipper/videos/${id}/playback` : null);
  const busy = ['waiting', 'importing', 'analysing'].includes(data?.state) || data?.suggestions.some((m: any) => m.preparing) || data?.made.some((m: any) => m.status === 'rendering');
  usePoll(!!busy, reload, 4000);
  if (!data) return <><Problem error={error} /><p className="sub">Loading…</p></>;

  const duration = data.video?.duration || 0;
  const [, , shortest, longest] = band === 'custom' ? ['', '', ...custom] as const : BANDS.find(b => b[0] === band)!;
  // lengths are filtered by the cut as it stands, not as first suggested
  const sized = data.suggestions.map((m: Candidate) => ({...m, suggested: m, ...m.cut}));
  const inSize = inBand(sized, shortest, longest, kind).map((m: any) => m.suggested as Candidate);
  const tally = counts(inSize);
  const moments = inSize.filter(m => state ? m.status === state : m.status !== 'rejected');

  return (
    <>
      <Header title={data.title} sub={data.video ? `${stamp(duration)} · transcript ${data.transcript}` : 'No file yet'}>
        <Link className="btn" href="/clipper">Back to library</Link>
        <button className="btn btn-danger" disabled={!!action.busy} onClick={() => confirm(`Delete this video and its ${data.made.length} clip${data.made.length === 1 ? '' : 's'} for good? The files are removed from the server, so download anything you want to keep first. Published clips are kept.`)
          && action.run('gone', async () => { await api(`/clipper/videos/${id}`, {method: 'DELETE'}); router.push('/clipper'); })}>Delete video</button>
      </Header>
      <Problem error={action.error || error} />
      {data.job && data.job.status !== 'done' && <div className="card mb-4"><Jobs jobs={[data.job]} retry={j => action.run('retry', () => api(`/jobs/${j}/retry`, {method: 'POST'}))} /></div>}
      {source.data && !source.data.available && <p className="card mb-4 text-bad">{source.data.reason}</p>}
      {data.video && <p className="sub mb-4 text-sm">Source: {data.video.rights?.provider || 'upload'} · rights: {data.video.rights?.status || 'none'}</p>}
      {data.video && data.state === 'imported' && <button className="btn btn-primary mb-4" disabled={!!action.busy} onClick={() => action.run('go', () => api(`/clipper/videos/${id}/analyse`, {method: 'POST'}))}>Analyse this video</button>}

      {data.state === 'ready' && <>
        <section className="card mb-4">
          <div className="flex flex-wrap items-end gap-3">
            <label><span className="label">Shape in the editor</span><select className="input" value={aspect} onChange={e => setAspect(e.target.value)}>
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
          <p className="sub mt-3 text-sm">Preview each moment, adjust where it starts and ends, then keep the good ones and send them to the editor. Nothing is rendered until you render it there.</p>
          <p className="sub mt-1 text-sm">Suggestions come from the words, loud moments and scene changes. They do not understand the story: watch before you use one. For a closer reading, ask Claude: “Suggest clips for video {id} in the clipper.”</p>
        </section>

        <div className="mb-3 flex flex-wrap gap-2" role="tablist">
          {([['', 'All'], ...STATES] as [State | '', string][]).map(([k, label]) => <button key={k} role="tab" aria-selected={state === k} className={`btn ${state === k ? 'btn-primary' : ''}`} onClick={() => setState(k)}>
            {label} {k ? tally[k] : inSize.length - tally.rejected}</button>)}
        </div>
        {!moments.length && <Empty title="No moments here">Change the tab, length or kind, or find more moments.</Empty>}
        <ul className="space-y-3">{moments.map(m => <CandidateCard key={m.id} videoId={id} moment={m} kind={data.kinds[m.kind] || m.kind} duration={duration}
          templates={data.templates} aspect={aspect} source={source.data} onChange={reload} />)}</ul>
      </>}

      {!!data.made.length && <>
        <h2 className="h2 mb-2 mt-8">Clips from this video</h2>
        <p className="sub mb-3">Open a clip to trim it, reposition it, edit subtitles and captions, then render, approve and publish.</p>
        <div className="grid-cards items-start">{data.made.map((m: any) => <div key={m.story_id} className="card">
          {m.video ? <video src={m.video} poster={m.thumbnail} controls preload="none" className="mb-2 aspect-[9/16] w-full rounded-lg bg-black" />
            : <p className="sub mb-2">{m.status === 'failed' ? m.error : m.status === 'rendering' ? 'Working on it…' : 'Not rendered yet. Open it in the editor.'}</p>}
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
