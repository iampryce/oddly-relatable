'use client';
import Link from 'next/link';
import {useData} from '@/lib/hooks';
import {when} from '@/lib/format';
import {Badge, Empty, Header, Problem, Thumb} from '@/components/ui';

export default function Stories() {
  const {data, error} = useData<any[]>('/stories', 5000);
  return (
    <>
      <Header title="My videos" sub="Every video you are working on." />
      <Problem error={error} />
      <Link className="btn btn-primary mb-6 w-full sm:w-auto" href="/">New video</Link>
      {data && !data.length && <Empty title="No projects yet">Start one with New video, or ask Claude to start one (<Link className="link" href="/integrations">connect Claude</Link>).</Empty>}
      <div className="grid-cards">
        {data?.map(s => (
          <Link key={s.id} href={`/stories/${s.id}`} className="card hover:border-muted">
            <Thumb src={s.thumbnail} className="mb-3 aspect-video" />
            <p className="font-medium">{s.title}</p><p className="mb-2 text-xs text-muted">{s.format_name}{s.channel && ` · ${s.channel}`} · {when(s.updated_at)}</p><Badge value={s.status} />
          </Link>
        ))}
      </div>
    </>
  );
}
