'use client';
import Link from 'next/link';
import {useData} from '@/lib/hooks';
import {watchLink, when} from '@/lib/format';
import {Badge, Empty, Header, Problem, Thumb} from '@/components/ui';

export default function Published() {
  const {data, error} = useData<any[]>('/published', 5000);
  return (
    <>
      <Header title="Published" sub="Upload history." />
      <Problem error={error} />
      {data && !data.length && <Empty title="Nothing published yet">Approve a finished video, then publish it from its story page.</Empty>}
      <div className="grid-cards">
        {data?.map(p => (
          <div key={p.id} className="card">
            <Thumb src={p.thumbnail} className="mb-3 aspect-[9/16] max-h-80" />
            <p className="font-medium">{p.title}</p>
            <p className="mb-2 text-xs text-muted">{when(p.created_at)} · {p.privacy}{p.publish_at ? ` · scheduled ${when(p.publish_at)}` : ''} · approved by {p.approved_by}</p>
            <div className="flex gap-3 text-sm"><Badge value={p.status} />
              {watchLink(p.video_id) && <a className="link" href={watchLink(p.video_id)} target="_blank" rel="noreferrer">Watch ↗</a>}
              <Link className="link" href={`/stories/${p.story_id}`}>Story</Link></div>
            {p.error && <p className="mt-2 text-sm text-bad">{p.error}</p>}
          </div>
        ))}
      </div>
    </>
  );
}
