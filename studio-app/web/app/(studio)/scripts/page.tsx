'use client';
import Link from 'next/link';
import {useData} from '@/lib/hooks';
import {Badge, Empty, Header, Problem} from '@/components/ui';

export default function Scripts() {
  const {data, error} = useData<any[]>('/scripts', 6000);
  return (
    <>
      <Header title="Story Scripts" sub="Every narration script, newest first. Nothing is voiced until you approve it." />
      <Problem error={error} />
      {data && !data.length && <Empty title="No scripts yet">Ask Claude to write one, or write it yourself from a project.</Empty>}
      <div className="space-y-4">
        {data?.map(s => (
          <div key={s.story_id} className="card">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <Link className="h2 link" href={`/stories/${s.story_id}`}>{s.title}</Link>
              <span className="text-xs text-muted">version {s.version}</span>
              <Badge value={s.approved ? 'approved' : 'awaiting'} label={s.approved ? 'approved' : 'awaiting your approval'} />
            </div>
            <ol className="list-decimal space-y-1 pl-5 text-sm">{s.scenes.map((t: string, i: number) => <li key={i}>{t || <em className="text-muted">no narration</em>}</li>)}</ol>
          </div>
        ))}
      </div>
    </>
  );
}
