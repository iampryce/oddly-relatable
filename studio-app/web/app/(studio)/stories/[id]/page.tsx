'use client';
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {nextStep, ORIGINAL_STEP, STEP, when} from '@/lib/format';
import {ArrowRight, Check, ChevronDown} from 'lucide-react';
import {Badge, Header, Jobs, Problem} from '@/components/ui';
import Search from '@/components/Search';
import Candidates from '@/components/Candidates';
import Asset from '@/components/Asset';
import Upload from '@/components/Upload';
import Publish from '@/components/Publish';

function Step({n, title, done, current, children}: {n: number; title: string; done: boolean; current: number; children: React.ReactNode}) {
  const [open, setOpen] = useState<boolean | null>(null);
  const shown = open ?? n === current;   // only the step you are on is open, unless you choose otherwise
  return (
    <section id={`step-${n}`} className="mb-3">
      <button type="button" onClick={() => setOpen(!shown)} aria-expanded={shown}
        className={`flex w-full cursor-pointer items-center gap-3 rounded-2xl border bg-panel px-4 py-3.5 text-left ${n === current ? 'border-accent/60' : 'border-line'}`}>
        <span className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-bold ${done ? 'bg-good text-white' : n === current ? 'bg-accent text-white' : 'bg-panel2 text-muted'}`}>{done ? <Check size={17} /> : n}</span>
        <span className="h2 flex-1">{title}</span>
        <ChevronDown size={20} className={`text-muted transition ${shown ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {shown && <div className="pt-3">{children}</div>}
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
  const original = s.original;
  const current = original
    ? ORIGINAL_STEP[s.status] ?? (render || s.voiceover.current ? 4 : s.script_approved ? 3 : 1)
    : STEP[s.status] ?? (render ? 5 : s.voiceover.current ? 5 : s.script_approved ? 4 : scenes.length ? 3 : footage.length ? 2 : 1);
  const at = original ? {voice: 3, video: 4, youtube: 5} : {voice: 4, video: 5, youtube: 6};
  return (
    <>
      <Header title={s.title} sub={s.prompt !== s.title ? s.prompt : undefined}>
        <span className="text-sm text-muted">{s.format_name}{s.channel && ` · ${s.channel}`} · {s.aspect}</span>
        <Badge value={s.status} />
        <button className="btn btn-danger" onClick={() => confirm('Delete this story? Downloaded media stays in the library.') && action.run('del', async () => { await api(`/stories/${id}`, {method: 'DELETE'}); router.push('/stories'); })}>Delete video</button>
      </Header>
      <Problem error={action.error || error || s.error} />
      <div className="mb-5 flex items-start gap-3 rounded-2xl border border-accent/30 bg-accent/5 p-4" role="status">
        <ArrowRight className="mt-0.5 shrink-0 text-accent" aria-hidden />
        <p><span className="font-semibold">Next: </span>{nextStep(s)}</p>
      </div>
      {!!s.jobs.length && <div className="card mb-6"><Jobs jobs={s.jobs.slice(0, 3)} retry={jid => action.run('retry', () => api(`/jobs/${jid}/retry`, {method: 'POST'}))} /></div>}

      {original ? <>
      <Step n={original ? 1 : 3} title={original ? 'Script and storyboard' : 'Script'} current={current} done={s.script_approved}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <Link className="btn" href={`/editor/${id}`}>{scenes.length ? 'Edit scenes' : 'Write it myself'}</Link>
            <span className="sub self-center">Or ask Claude: “{original ? 'Write the storyboard' : 'Write the narration'} for project {id}”.</span>
          </div>
          {scenes.map((x: any, i: number) => <p key={i} className="text-sm"><span className="text-muted">{i + 1}.</span> {x.visual && <span className="block text-muted">On screen: {x.visual}</span>}{x.narration || <em className="text-muted">no narration</em>}{!x.asset_id && <span className="text-accent"> (needs a visual)</span>}</p>)}
          {!!s.script.claims_to_check?.length && <p className="text-sm text-accent">Check before approving: {s.script.claims_to_check.join('; ')}</p>}
          {!!scenes.length && !s.script_approved && scenes.every((x: any) => x.asset_id) && <button className="btn btn-primary" onClick={() => post('approve', '/script/approve', {version: s.script_version})}>Approve script</button>}
        </div>
      </Step>

      <Step n={2} title={original ? 'Visuals' : 'Your clips'} current={current} done={!!footage.length && current > 2}>
        {original && <p className="sub mb-3">Add a picture or video for each scene, then choose it for that scene under <Link className="link" href={`/editor/${id}`}>Edit scenes</Link> (or ask Claude to). The studio does not generate pictures.</p>}
        <div className="mb-3"><Upload projectId={Number(id)} onDone={reload} /></div>
        <div className="grid-cards">{footage.map((a: any) => <Asset key={a.id} a={a} reload={reload} projectId={Number(id)} />)}</div>
      </Step>

      </> : <>
      <Step n={1} title="Find footage" current={current} done={!!footage.length}>
        <Search busy={action.busy === 'search'} initial="" onSearch={(queries, providers) => post('search', '/search', {queries, providers})} />
        {!!s.research.errors && Object.entries(s.research.errors as Record<string, string>).map(([k, v]) => <p key={k} className="sub text-bad">{k}: {v}</p>)}
        {!!s.candidates.length && <div className="mb-3 flex gap-2">
          {s.candidates.length > 6 && <button className="btn" onClick={() => setAll(!all)}>{all ? 'Show top 6' : `Show all ${s.candidates.length}`}</button>}
        </div>}
        <Candidates items={candidates} reload={reload} />
      </Step>

      <Step n={2} title={original ? 'Visuals' : 'Your clips'} current={current} done={!!footage.length && current > 2}>
        {original && <p className="sub mb-3">Add a picture or video for each scene, then choose it for that scene under <Link className="link" href={`/editor/${id}`}>Edit scenes</Link> (or ask Claude to). The studio does not generate pictures.</p>}
        <div className="mb-3"><Upload projectId={Number(id)} onDone={reload} /></div>
        <div className="grid-cards">{footage.map((a: any) => <Asset key={a.id} a={a} reload={reload} projectId={Number(id)} />)}</div>
      </Step>

      <Step n={3} title={original ? 'Script and storyboard' : 'Script'} current={current} done={s.script_approved}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <Link className="btn" href={`/editor/${id}`}>{scenes.length ? 'Edit scenes' : 'Write it myself'}</Link>
            <span className="sub self-center">Or ask Claude: “{original ? 'Write the storyboard' : 'Write the narration'} for project {id}”.</span>
          </div>
          {scenes.map((x: any, i: number) => <p key={i} className="text-sm"><span className="text-muted">{i + 1}.</span> {x.visual && <span className="block text-muted">On screen: {x.visual}</span>}{x.narration || <em className="text-muted">no narration</em>}{!x.asset_id && <span className="text-accent"> (needs a visual)</span>}</p>)}
          {!!s.script.claims_to_check?.length && <p className="text-sm text-accent">Check before approving: {s.script.claims_to_check.join('; ')}</p>}
          {!!scenes.length && !s.script_approved && scenes.every((x: any) => x.asset_id) && <button className="btn btn-primary" onClick={() => post('approve', '/script/approve', {version: s.script_version})}>Approve script</button>}
        </div>
      </Step>

      </>}

      <Step n={at.voice} title="Voice" current={current} done={s.voiceover.current}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={!s.script_approved || !!action.busy} onClick={() => post('voice', '/voiceover')}>{s.voiceover.current ? 'Regenerate changed lines' : 'Generate voiceover'}</button>
            <Link className="btn" href="/voiceovers">Change voice</Link>
          </div>
          {!s.voiceover.current && !!s.voiceover.clips.length && <p className="text-sm text-accent">The script changed since this audio was made.</p>}
          {s.voiceover.clips.filter(Boolean).map((c: any) => <div key={c.scene} className="flex flex-wrap items-center gap-3 text-sm"><audio src={c.url} controls preload="none" className="h-8" /><span className="text-muted">{c.text}</span></div>)}
        </div>
      </Step>

      <Step n={at.video} title="Video" current={current} done={!!render?.approved && render.current}>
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

      <Step n={at.youtube} title="YouTube" current={current} done={s.publications.some((p: any) => p.video_id)}><Publish s={s} reload={reload} /></Step>

      <details className="card"><summary className="h2 min-h-11 cursor-pointer py-2 md:min-h-8 md:py-0.5">History</summary>
        <ul className="mt-3 space-y-1 text-sm">{s.events.map((e: any) => <li key={e.id}><span className="text-muted">{when(e.created_at)}</span> {e.message}</li>)}</ul></details>
    </>
  );
}
