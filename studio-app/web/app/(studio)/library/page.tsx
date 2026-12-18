'use client';
import Link from 'next/link';
import {useState} from 'react';
import {useData} from '@/lib/hooks';
import {Empty, Header, Problem} from '@/components/ui';
import Asset from '@/components/Asset';
import Upload from '@/components/Upload';

export default function Library() {
  const {data, error, reload} = useData<any[]>('/assets');
  const [kind, setKind] = useState('footage');
  const items = data?.filter(a => a.kind === kind) || [];
  return (
    <>
      <Header title="Footage" sub="Your clips, music and sounds. Each one records why you may use it.">
        <Link className="btn" href="/discover">Search the sources</Link>
        <select className="input w-40" value={kind} onChange={e => setKind(e.target.value)} aria-label="Type"><option value="footage">Footage</option><option value="music">Music</option><option value="sfx">Sound effects</option></select>
      </Header>
      <Problem error={error} />
      <div className="mb-4"><Upload onDone={reload} /></div>
      {data && !items.length && <Empty title={`No ${kind} yet`}>Approve a search result, or import a file you may use.</Empty>}
      <div className="grid-cards">{items.map(a => <Asset key={a.id} a={a} reload={reload} />)}</div>
    </>
  );
}
