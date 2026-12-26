'use client';
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useState} from 'react';
import {ArrowRight, ChevronRight, Scissors, Video} from 'lucide-react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {nextStep} from '@/lib/format';
import {failedJobs, needsYou} from '@/lib/attention';
import {Badge, Problem} from '@/components/ui';

export default function Home() {
  const {data, error} = useData<any>('/overview', 4000);
  const connections = useData<any>('/integrations');
  const all = useData<any[]>('/stories', 6000);
  const jobs = useData<any[]>('/jobs', 6000);
  const todo = needsYou(all.data || []).filter(s => s.status !== 'failed');
  const failed = failedJobs(jobs.data || []).slice(0, 3);
  const [prompt, setPrompt] = useState('');
  const options = useData<any>('/formats');
  const [kind, setKind] = useState('comedy');
  const [title, setTitle] = useState('');
  const [channel, setChannel] = useState('');
  const [seconds, setSeconds] = useState(45);
  const [aspect, setAspect] = useState('9:16');
  const kits = useData<any>('/branding/kits');
  const [kit, setKit] = useState<string | null>(null);      // null: not chosen yet, so the channel's default is offered
  const offered = channel && kits.data?.defaults?.[channel] ? String(kits.data.defaults[channel]) : '';
  const chosenKit = kit ?? offered;
  const format = options.data?.formats.find((f: any) => f.key === kind);
  const router = useRouter();
  const action = useAction();
  const start = () => action.run('new', async () => router.push(`/stories/${(await api('/stories', {body: {prompt, title, content_format: kind, channel, target_seconds: seconds, aspect, branding_kit_id: chosenKit ? Number(chosenKit) : null}})).id}`));
  return (
    <div className="mx-auto max-w-3xl pt-6 md:pt-14">
      <Problem error={error || action.error} />
      {(!!todo.length || !!failed.length) && (
        <section className="mb-8 rounded-2xl border border-accent/40 bg-panel p-4" aria-label="Needs you">
          <h2 className="mb-2 text-base font-semibold">Needs you ({todo.length + failed.length})</h2>
          <ul className="divide-y divide-line">
            {todo.slice(0, 5).map(s => (
              <li key={s.id}><Link href={`/stories/${s.id}`} className="flex min-h-12 items-center gap-3 py-2 hover:text-accent">
                <span className="min-w-0 flex-1"><span className="block truncate font-medium first-letter:uppercase">{s.title}</span><span className="block text-sm text-muted">{s.ask}</span></span>
                <ChevronRight size={18} className="text-muted" aria-hidden /></Link></li>
            ))}
            {failed.map(j => (
              <li key={`j${j.id}`}><Link href="/queue" className="flex min-h-12 items-center gap-3 py-2 hover:text-accent">
                <span className="min-w-0 flex-1"><span className="block truncate font-medium">{j.story || 'A task'} did not finish</span><span className="block text-sm text-muted">Open Progress to see what happened and try again</span></span>
                <ChevronRight size={18} className="text-muted" aria-hidden /></Link></li>
            ))}
          </ul>
        </section>
      )}
      <div className="mb-6 flex justify-center"><Link href="/clipper" className="btn btn-primary min-h-12 px-6 text-base"><Scissors size={18} aria-hidden />Make a clip from a film or video</Link></div>
      <h1 className="h1 mb-5 text-center">Or start a new video from an idea</h1>
      <div className="mb-3 flex flex-wrap justify-center gap-2" role="radiogroup" aria-label="Content format">
        {options.data?.formats.map((f: any) => (
          <button key={f.key} type="button" role="radio" aria-checked={kind === f.key} onClick={() => setKind(f.key)}
            className={`btn rounded-full ${kind === f.key ? 'btn-primary' : ''}`}>{f.name}</button>
        ))}
      </div>
      {format && <p className="mb-3 text-center text-sm text-muted">{format.about}</p>}
      <form className="rounded-2xl border border-line bg-panel p-3 shadow-sm focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20" onSubmit={e => { e.preventDefault(); start(); }}>
        <textarea rows={5} className="block w-full resize-none bg-transparent px-2 py-1 text-lg outline-none" value={prompt} onChange={e => setPrompt(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (prompt.trim() && !action.busy) start(); } }}
          placeholder="Describe your idea… for example, a goose who walks into a bank and asks for the manager" aria-label="Video idea" />
        <div className="flex justify-end"><button className="btn btn-primary w-full sm:w-auto" disabled={!prompt.trim() || !!action.busy}>Start video <ArrowRight size={18} /></button></div>
      </form>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label><span className="label">Title (optional)</span><input className="input" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label><span className="label">Channel</span><input className="input" list="channels" maxLength={80} value={channel} onChange={e => setChannel(e.target.value)} placeholder="Where it goes" /></label>
        <datalist id="channels">{options.data?.channels.map((c: string) => <option key={c} value={c} />)}</datalist>
        <label><span className="label">Length</span><select className="input" value={seconds} onChange={e => setSeconds(Number(e.target.value))}>{[15, 30, 45, 60, 90, 120].map(n => <option key={n} value={n}>{n} seconds</option>)}</select></label>
        {!!kits.data?.kits.length && <label><span className="label">Branding kit{!kit && offered ? ' (channel default)' : ''}</span><select className="input" value={chosenKit} onChange={e => setKit(e.target.value)}>
          <option value="">No kit</option>{kits.data.kits.map((k: any) => <option key={k.id} value={k.id}>{k.name}</option>)}</select></label>}
        <label><span className="label">Shape</span><select className="input" value={aspect} onChange={e => setAspect(e.target.value)}><option value="9:16">Vertical (9:16)</option><option value="16:9">Wide (16:9)</option><option value="1:1">Square (1:1)</option></select></label>
      </div>
      <p className="mt-4 text-center text-sm text-muted">Have a film, sitcom, podcast or interview? <Link className="link tap" href="/clipper">Cut it into short clips</Link></p>
      {connections.data && !connections.data.connections.length && <p className="mt-3 text-center text-sm text-muted"><Link className="link" href="/integrations">Connect Claude</Link> to have it do the work for you.</p>}
      {!!data?.stories.length && (
        <div className="mt-12">
          <div className="mb-2 flex items-baseline justify-between"><h2 className="text-sm font-semibold text-muted">Recent videos</h2><Link className="link text-sm" href="/stories">See all</Link></div>
          <div className="divide-y divide-line rounded-xl border border-line bg-panel">
            {data.stories.map((s: any) => (
              <Link key={s.id} href={`/stories/${s.id}`} className="flex items-center gap-4 p-3 hover:bg-panel2/60">
                <span className="grid h-14 w-20 shrink-0 place-items-center overflow-hidden rounded-lg bg-panel2 text-muted">
                  {s.thumbnail ? <img src={s.thumbnail} alt="" className="size-full object-cover" /> : <Video size={20} aria-hidden />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-semibold first-letter:uppercase">{s.title}</span>
                  <span className="block truncate text-sm text-muted">{s.format_name} · {nextStep(s)}</span>
                </span>
                <span className="hidden sm:block"><Badge value={s.status} /></span>
                <ChevronRight size={18} className="text-muted" aria-hidden />
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
