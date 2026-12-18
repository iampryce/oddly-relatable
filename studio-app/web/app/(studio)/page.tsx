'use client';
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useState} from 'react';
import {ArrowRight, Sparkles} from 'lucide-react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {NEXT, TOOL, when} from '@/lib/format';
import Brand from '@/components/Brand';
import {Badge, Jobs, Problem, Thumb} from '@/components/ui';

const IDEAS = ['Volunteers helping after a flood', 'A kind moment between neighbours', 'Rescuing a stranded animal'];

export default function Home() {
  const {data, error} = useData<any>('/overview', 4000);
  const connections = useData<any>('/integrations');
  const [prompt, setPrompt] = useState('');
  const router = useRouter();
  const action = useAction();
  const start = () => action.run('new', async () => router.push(`/stories/${(await api('/stories', {body: {prompt}})).id}`));
  const running = data?.jobs.filter((j: any) => j.status === 'running' || j.status === 'queued') || [];
  return (
    <>
      <Problem error={error || action.error} />
      <div className="card mb-6 !p-7">
        <h1 className="h1">What story shall we tell today?</h1>
        <p className="sub mt-1">Describe it in a few words. You will be guided step by step.</p>
        <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={e => { e.preventDefault(); start(); }}>
          <input className="input" value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="For example: a neighbour who helped during a storm" aria-label="Story idea" />
          <button className="btn btn-primary shrink-0" disabled={!prompt.trim() || !!action.busy}>Start a video <ArrowRight size={18} /></button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {IDEAS.map(i => <button key={i} type="button" className="rounded-full border border-line px-3 py-1.5 text-sm text-muted hover:border-accent/50 hover:text-text" onClick={() => setPrompt(i)}>{i}</button>)}
        </div>
      </div>

      {connections.data && !connections.data.connections.length && (
        <Link href="/integrations" className="card mb-6 flex items-center gap-4 hover:border-accent/50">
          <Brand name="claude" size={32} />
          <span className="flex-1"><span className="block font-semibold">Connect Claude to do the heavy lifting</span><span className="sub">It finds footage, writes the script and makes the video. You approve.</span></span>
          <ArrowRight className="text-accent" />
        </Link>
      )}

      {!!running.length && <div className="card mb-6"><h2 className="h2 mb-1">Working on it now</h2><Jobs jobs={running} /></div>}

      {!!data?.stories.length && <>
        <div className="mb-3 flex items-baseline justify-between"><h2 className="h2">Continue where you left off</h2><Link className="link" href="/stories">See all</Link></div>
        <div className="grid-cards mb-8">
          {data.stories.map((s: any) => (
            <Link key={s.id} href={`/stories/${s.id}`} className="card flex flex-col hover:border-accent/50">
              <Thumb src={s.thumbnail} className="mb-3 aspect-video" />
              <p className="mb-2 font-semibold first-letter:uppercase">{s.title}</p>
              <span className="mb-3"><Badge value={s.status} /></span>
              <p className="sub mb-3 flex-1">{NEXT[s.status]}</p>
              <span className="flex items-center gap-1 text-sm font-semibold text-accent">Continue <ArrowRight size={16} /></span>
            </Link>
          ))}
        </div>
      </>}

      {!!data?.claude.length && <div className="card mb-6"><h2 className="h2 mb-3 flex items-center gap-2"><Brand name="claude" />What Claude did</h2>
        <ul className="space-y-2">{data.claude.slice(0, 6).map((c: any) => <li key={c.id} className="flex flex-wrap items-center gap-x-3 text-[15px]">
          <Sparkles size={15} className="text-accent" aria-hidden />
          {c.project_id ? <Link className="hover:underline" href={`/stories/${c.project_id}`}>{TOOL[c.tool] || c.tool}</Link> : <span>{TOOL[c.tool] || c.tool}</span>}
          <span className="text-sm text-muted">{when(c.created_at)}</span>
          {!c.ok && <span className="text-sm text-bad">{c.error}</span>}
        </li>)}</ul>
      </div>}

      {data && <p className="text-sm text-muted">{data.published} published · {data.media} media files · paid services this month ${data.spend.toFixed(2)} of ${data.limit}</p>}
    </>
  );
}
