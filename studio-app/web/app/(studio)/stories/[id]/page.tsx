'use client';
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {when} from '@/lib/format';
import {Badge, Header, Jobs, Problem} from '@/components/ui';
import Search from '@/components/Search';
import Candidates from '@/components/Candidates';
import Asset from '@/components/Asset';
import Upload from '@/components/Upload';
import Publish from '@/components/Publish';

function Step({n, title, done, children}: {n: number; title: string; done: boolean; children: React.ReactNode}) {
  return (
    <section className="mb-6">
      <h2 className="h2 mb-3 flex items-center gap-2"><span className={`grid size-6 place-items-center rounded-full text-xs ${done ? 'bg-good text-ink' : 'bg-panel2 text-muted'}`}>{done ? '✓' : n}</span>{title}</h2>
      {children}
    </section>
  );
}

export default function Story() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data: s, error, reload} = useData<any>(`/stories/${id}`);
  const busyJobs = s?.jobs.some((j: any) => j.status === 'queued' || j.status === 'running');
  const [all, setAll] = useState(false);
  const action = useAction(reload);
  usePoll(!!busyJobs, reload);    // live progress while a task runs
  if (!s) return <><Problem error={error} /><p className="sub">Loading…</p></>;
  const post = (name: string, path: string, body?: unknown) => action.run(name, () => api(`/stories/${id}${path}`, {method: 'POST', body}));
  const footage = s.footage.filter((a: any) => a.kind === 'footage');
  const scenes = s.script.scenes || [];
  const render = s.render;
  const candidates = all ? s.candidates : s.candidates.slice(0, 6);
  return (
    <>
      <Header title={s.title} sub={s.prompt}>
        <Badge value={s.status} />
        <button className="btn btn-danger" onClick={() => confirm('Delete this story? Downloaded media stays in the library.') && action.run('del', async () => { await api(`/stories/${id}`, {method: 'DELETE'}); router.push('/stories'); })}>Delete</button>
      </Header>
      <Problem error={action.error || error || s.error} />
      {!!s.jobs.length && <div className="card mb-6"><Jobs jobs={s.jobs.slice(0, 3)} retry={jid => action.run('retry', () => api(`/jobs/${jid}/retry`, {method: 'POST'}))} /></div>}

      <Step n={1} title="Find footage" done={!!footage.length}>
        <Search busy={action.busy === 'search'} initial="" onSearch={(queries, providers) => post('search', '/search', {queries, providers})} />
        {!!s.research.errors && Object.entries(s.research.errors as Record<string, string>).map(([k, v]) => <p key={k} className="sub text-bad">{k}: {v}</p>)}
        {!!s.candidates.length && <div className="mb-3 flex gap-2">
          {s.candidates.length > 6 && <button className="btn" onClick={() => setAll(!all)}>{all ? 'Show top 6' : `Show all ${s.candidates.length}`}</button>}
        </div>}
        <Candidates items={candidates} reload={reload} />
      </Step>

      <Step n={2} title="Retrieved footage" done={footage.some((a: any) => a.analysis.vision)}>
        <div className="mb-3"><Upload projectId={Number(id)} onDone={reload} /></div>
        <div className="grid-cards">{footage.map((a: any) => <Asset key={a.id} a={a} reload={reload} projectId={Number(id)} />)}</div>
      </Step>

      <Step n={3} title="Script" done={s.script_approved}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <Link className="btn" href={`/editor/${id}`}>{scenes.length ? 'Edit scenes' : 'Write it myself'}</Link>
            <span className="sub self-center">Or ask Claude: “Write the narration for project {id}”.</span>
          </div>
          {scenes.map((x: any, i: number) => <p key={i} className="text-sm"><span className="text-muted">{i + 1}.</span> {x.narration || <em className="text-muted">no narration</em>}</p>)}
          {!!s.script.claims_to_check?.length && <p className="text-sm text-accent">Check before approving: {s.script.claims_to_check.join('; ')}</p>}
          {!!scenes.length && !s.script_approved && <button className="btn btn-primary" onClick={() => post('approve', '/script/approve', {version: s.script_version})}>Approve script</button>}
        </div>
      </Step>

      <Step n={4} title="Voiceover" done={s.voiceover.current}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={!s.script_approved || !!action.busy} onClick={() => post('voice', '/voiceover')}>{s.voiceover.current ? 'Regenerate changed lines' : 'Generate voiceover'}</button>
            <Link className="btn" href="/voiceovers">Change voice</Link>
          </div>
          {!s.voiceover.current && !!s.voiceover.clips.length && <p className="text-sm text-accent">The script changed since this audio was made.</p>}
          {s.voiceover.clips.filter(Boolean).map((c: any) => <div key={c.scene} className="flex flex-wrap items-center gap-3 text-sm"><audio src={c.url} controls preload="none" className="h-8" /><span className="text-muted">{c.text}</span></div>)}
        </div>
      </Step>

      <Step n={5} title="Render and review" done={!!render?.approved && render.current}>
        <div className="card flex flex-wrap items-start gap-5">
          {render && <video key={render.url} src={render.url} poster={render.thumbnail} controls className="w-64 rounded-xl bg-black" />}
          <div className="space-y-3">
            <button className="btn" disabled={!s.voiceover.current || !s.script_approved || !!action.busy} onClick={() => post('render', '/render')}>{render ? 'Render again' : 'Render video'}</button>
            {render && !render.current && <p className="text-sm text-accent">This video is from an older script.</p>}
            {render?.credits && <p className="max-w-md whitespace-pre-line text-xs text-muted">{render.credits}</p>}
            {render?.current && !render.approved && <button className="btn btn-primary block" onClick={() => post('ok', '/render/approve', {render_id: render.id})}>Approve this video</button>}
            {render && <a className="btn" href={render.url} download>Download MP4</a>}
          </div>
        </div>
      </Step>

      <Step n={6} title="YouTube" done={s.publications.some((p: any) => p.video_id)}><Publish s={s} reload={reload} /></Step>

      <details className="card"><summary className="cursor-pointer h2">History</summary>
        <ul className="mt-3 space-y-1 text-sm">{s.events.map((e: any) => <li key={e.id}><span className="text-muted">{when(e.created_at)}</span> {e.message}</li>)}</ul></details>
    </>
  );
}
