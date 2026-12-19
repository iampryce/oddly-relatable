'use client';
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Header, Problem} from '@/components/ui';
import Search from '@/components/Search';
import Candidates from '@/components/Candidates';
import {DEFAULT_SEARCH, describe, inView, type SearchSettings} from '@/lib/recency';

export default function Discover() {
  const stories = useData<any[]>('/stories');
  const [id, setId] = useState<number | null>(null);
  const story = useData<any>(id ? `/stories/${id}` : null);
  const [notes, setNotes] = useState<string[]>([]);
  const [choice, setChoice] = useState<Partial<SearchSettings>>({});
  const action = useAction(() => story.reload());
  const last: SearchSettings | null = story.data?.search.settings ?? null;
  const settings: SearchSettings = {...DEFAULT_SEARCH, ...last, ...choice};
  const latest: number[] = story.data?.search.latest || [];
  const place = (c: any) => latest.includes(c.id) ? latest.indexOf(c.id) : latest.length;
  const results = (story.data?.candidates || []).filter((c: any) => inView(c)).sort((a: any, b: any) => place(a) - place(b));
  const search = (queries: string[], providers: string[]) => action.run('search', async () => {
    let target = id;
    if (!target) target = (await api('/stories', {body: {prompt: queries.join(', ')}})).id;
    const out = await api(`/stories/${target}/search`, {body: {queries, providers, ...settings}});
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
      <Search busy={action.busy === 'search'} onSearch={search} settings={settings} onSettings={c => setChoice({...choice, ...c})} />
      {notes.map(n => <p key={n} className="sub mb-2">{n}</p>)}
      {last && <p className="sub mb-2">{describe(last)}</p>}
      <Candidates items={results} reload={story.reload} />
    </>
  );
}
