'use client';
import Link from 'next/link';
import {useData} from '@/lib/hooks';
import {Badge, Empty, Header, Problem} from '@/components/ui';

export default function Editor() {
  const {data, error} = useData<any[]>('/stories');
  const items = data?.filter(s => s.status !== 'draft' && s.status !== 'research') || [];
  return (
    <>
      <Header title="Video Editor" sub="Scenes, narration, framing, captions and music." />
      <Problem error={error} />
      {data && !items.length && <Empty title="Nothing to edit yet">A story appears here once it has footage.</Empty>}
      <div className="card divide-y divide-line">{items.map(s => <Link key={s.id} href={`/editor/${s.id}`} className="flex items-center justify-between py-3"><span>{s.title}</span><Badge value={s.status} /></Link>)}</div>
    </>
  );
}
