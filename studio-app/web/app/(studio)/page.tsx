'use client';
import Link from 'next/link';
import {useData} from '@/lib/hooks';
import {when, STATUS} from '@/lib/format';
import {Badge, Empty, Header, Jobs, Problem, Thumb} from '@/components/ui';

export default function Overview() {
  const {data, error} = useData<any>('/overview', 4000);
  if (!data) return <><Header title="Overview" /><Problem error={error} /></>;
  const stats = [['Projects', Object.values(data.counts as Record<string, number>).reduce((a, b) => a + b, 0)], ['Media files', data.media],
    ['Published', data.published], ['API spend this month', `$${data.spend.toFixed(2)} / $${data.limit}`]];
  return (
    <>
      <Header title="Overview" sub="Where every story stands."><Link className="btn btn-primary" href="/stories">New project</Link></Header>
      <Problem error={error} />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map(([k, v]) => <div key={k as string} className="card"><p className="label">{k}</p><p className="text-2xl font-semibold">{v}</p></div>)}
      </div>
      <div className="mb-6 flex flex-wrap gap-2">{Object.entries(data.counts as Record<string, number>).map(([s, n]) => <Badge key={s} value={s} label={`${STATUS[s]} ${n}`} />)}</div>
      {!data.stories.length ? <Empty title="No projects yet">Ask Claude to start one, or create it under <Link className="link" href="/stories">Projects</Link>.</Empty> : (
        <div className="grid-cards mb-6">
          {data.stories.map((s: any) => (
            <Link key={s.id} href={`/stories/${s.id}`} className="card hover:border-muted">
              <Thumb src={s.thumbnail} className="mb-3 aspect-video" />
              <p className="mb-2 font-medium">{s.title}</p><Badge value={s.status} />
            </Link>
          ))}
        </div>
      )}
      <div className="card mb-4"><h2 className="h2 mb-2">Done by Claude</h2>
        {!data.claude.length ? <p className="sub">Nothing yet. <Link className="link" href="/integrations">Connect Claude</Link> to run the studio from a conversation.</p>
          : <ul className="space-y-1 text-sm">{data.claude.map((c: any) => <li key={c.id} className="flex flex-wrap items-center gap-2">
              <span className="text-muted">{when(c.created_at)}</span><code>{c.tool}</code>
              {c.project_id && <Link className="link" href={`/stories/${c.project_id}`}>project {c.project_id}</Link>}
              {!c.ok && <span className="text-bad">{c.error}</span>}
            </li>)}</ul>}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card"><h2 className="h2 mb-2">Tasks</h2>{data.jobs.length ? <Jobs jobs={data.jobs} /> : <p className="sub">Nothing has run yet.</p>}</div>
        <div className="card"><h2 className="h2 mb-2">Activity</h2>
          <ul className="space-y-2 text-sm">{data.events.map((e: any) => <li key={e.id}><span className="text-muted">{when(e.created_at)}</span> {e.message}</li>)}</ul>
        </div>
      </div>
    </>
  );
}
