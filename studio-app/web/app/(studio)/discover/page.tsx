'use client';
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Header, Problem} from '@/components/ui';
import Search from '@/components/Search';
import Candidates from '@/components/Candidates';

export default function Discover() {
  const stories = useData<any[]>('/stories');
  const [id, setId] = useState<number | null>(null);
  const story = useData<any>(id ? `/stories/${id}` : null);
  const [notes, setNotes] = useState<string[]>([]);
  const action = useAction(() => story.reload());
  const search = (queries: string[], providers: string[]) => action.run('search', async () => {
    let target = id;
    if (!target) target = (await api('/stories', {body: {prompt: queries.join(', ')}})).id;
    const out = await api(`/stories/${target}/search`, {body: {queries, providers}});
    setNotes([`${out.added} new result(s)`, ...Object.entries(out.errors as Record<string, string>).map(([k, v]) => `${k}: ${v}`)]);
    stories.reload(); setId(target);
  });
  return (
    <>
      <Header title="Discover Footage" sub="Search public sources. Finding a video does not mean you may use it: check the rights on each card.">
        <select className="input w-64" value={id ?? ''} onChange={e => setId(Number(e.target.value) || null)} aria-label="Story">
          <option value="">New story from this search</option>
          {stories.data?.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
        </select>
        {id && <Link className="btn" href={`/stories/${id}`}>Open story</Link>}
      </Header>
      <Problem error={action.error || story.error} />
      <Search busy={action.busy === 'search'} onSearch={search} />
      {notes.map(n => <p key={n} className="sub mb-2">{n}</p>)}
      <Candidates items={story.data?.candidates || []} reload={story.reload} />
    </>
  );
}
