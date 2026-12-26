'use client';
import Link from 'next/link';
import {useState} from 'react';
import {useData} from '@/lib/hooks';
import {GROUPS, groupOf, type Group} from '@/lib/attention';
import {when} from '@/lib/format';
import {Badge, Empty, Header, Problem, Thumb} from '@/components/ui';

export default function Stories() {
  const {data, error} = useData<any[]>('/stories', 5000);
  const [group, setGroup] = useState<Group>('all');
  const count = (g: Group) => (data || []).filter(s => g === 'all' || groupOf(s.status) === g).length;
  const shown = (data || []).filter(s => group === 'all' || groupOf(s.status) === group);
  return (
    <>
      <Header title="My videos" sub="Every video you are working on." />
      <Problem error={error} />
      <Link className="btn btn-primary mb-6 w-full sm:w-auto" href="/">New video</Link>
      {data && !data.length && <Empty title="No projects yet">Start one with New video, or ask Claude to start one (<Link className="link" href="/integrations">connect Claude</Link>).</Empty>}
      {!!data?.length && (
        <div className="mb-5 flex flex-wrap gap-2" role="tablist" aria-label="Filter videos">
          {GROUPS.map(([g, label]) => (
            <button key={g} role="tab" aria-selected={group === g} onClick={() => setGroup(g)} className={`btn min-h-10 rounded-full ${group === g ? 'btn-primary' : ''}`}>{label} ({count(g)})</button>
          ))}
        </div>
      )}
      {!!data?.length && !shown.length && <p className="text-muted">Nothing here right now.</p>}
      <div className="grid-cards">
        {shown.map(s => (
          <Link key={s.id} href={`/stories/${s.id}`} className="card hover:border-muted">
            <Thumb src={s.thumbnail} className="mb-3 aspect-video" />
            <p className="font-medium">{s.title}</p>
            <p className="mb-2 text-xs text-muted">{s.format_name} · {s.aspect}{s.target_seconds ? ` · ${s.target_seconds} s` : ''}{s.channel && ` · ${s.channel}`} · {when(s.updated_at)}</p>
            <Badge value={s.status} />
          </Link>
        ))}
      </div>
    </>
  );
}
