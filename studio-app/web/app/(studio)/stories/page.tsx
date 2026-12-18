'use client';
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {when} from '@/lib/format';
import {Badge, Empty, Header, Problem, Thumb} from '@/components/ui';

export default function Stories() {
  const {data, error} = useData<any[]>('/stories', 5000);
  const [prompt, setPrompt] = useState('');
  const router = useRouter();
  const action = useAction();
  return (
    <>
      <Header title="My videos" sub="Every video you are working on." />
      <Problem error={error || action.error} />
      <form className="mb-6 flex flex-col gap-2 sm:flex-row" onSubmit={e => { e.preventDefault(); action.run('new', async () => router.push(`/stories/${(await api('/stories', {body: {prompt}})).id}`)); }}>
        <input className="input" value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="What is the story?" aria-label="New story" />
        <button className="btn btn-primary shrink-0" disabled={!prompt.trim()}>Create</button>
      </form>
      {data && !data.length && <Empty title="No projects yet">Describe one above, or ask Claude to start one (<Link className="link" href="/integrations">connect Claude</Link>).</Empty>}
      <div className="grid-cards">
        {data?.map(s => (
          <Link key={s.id} href={`/stories/${s.id}`} className="card hover:border-muted">
            <Thumb src={s.thumbnail} className="mb-3 aspect-video" />
            <p className="font-medium">{s.title}</p><p className="mb-2 text-xs text-muted">{when(s.updated_at)}</p><Badge value={s.status} />
          </Link>
        ))}
      </div>
    </>
  );
}
