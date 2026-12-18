'use client';
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useState} from 'react';
import {ArrowRight, ChevronRight, Video} from 'lucide-react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {NEXT} from '@/lib/format';
import {Badge, Problem} from '@/components/ui';

export default function Home() {
  const {data, error} = useData<any>('/overview', 4000);
  const connections = useData<any>('/integrations');
  const [prompt, setPrompt] = useState('');
  const router = useRouter();
  const action = useAction();
  const start = () => action.run('new', async () => router.push(`/stories/${(await api('/stories', {body: {prompt}})).id}`));
  return (
    <div className="mx-auto max-w-3xl pt-6 md:pt-14">
      <Problem error={error || action.error} />
      <h1 className="h1 mb-5 text-center">What story shall we tell today?</h1>
      <form className="rounded-2xl border border-line bg-panel p-3 shadow-sm focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20" onSubmit={e => { e.preventDefault(); start(); }}>
        <textarea rows={5} className="block w-full resize-none bg-transparent px-2 py-1 text-lg outline-none" value={prompt} onChange={e => setPrompt(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (prompt.trim() && !action.busy) start(); } }}
          placeholder="Tell me the story you have in mind… for example, a neighbour who helped during a storm" aria-label="Story idea" />
        <div className="flex justify-end"><button className="btn btn-primary w-full sm:w-auto" disabled={!prompt.trim() || !!action.busy}>Start video <ArrowRight size={18} /></button></div>
      </form>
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
                  <span className="block truncate text-sm text-muted">{NEXT[s.status]}</span>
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
