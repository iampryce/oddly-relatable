'use client';
// Movie & Entertainment Clipper: the library of long videos, and ways to add one.
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {stamp} from '@/lib/clipper';
import {Badge, Empty, Header, Problem, Progress, Thumb} from '@/components/ui';
import Upload from '@/components/Upload';
import CaptionTemplates from '@/components/CaptionTemplates';

const CATEGORY: Record<string, string> = {any: 'Anything', movie: 'Movies', sitcom: 'Sitcoms', comedy: 'Comedy shows', nollywood: 'Nollywood',
  hollywood: 'Hollywood', romance: 'Romance', action: 'Action', drama: 'Drama', interview: 'Interviews', reality: 'Reality shows'};
const SCENE: Record<string, string> = {'': 'Any scene', funny_argument: 'Funny arguments', emotional: 'Emotional reactions',
  romantic: 'Romantic moments', dramatic: 'Dramatic dialogue', comedy: 'Comedy', fight: 'Action and fights'};
const TABS = [['library', 'My library'], ['find', 'Find videos'], ['captions', 'Caption templates']];

export default function Clipper() {
  const router = useRouter();
  const {data, error, reload} = useData<any>('/clipper/library');
  const [tab, setTab] = useState('library');
  usePoll(!!data?.videos.some((v: any) => ['waiting', 'importing', 'analysing'].includes(v.state)), reload, 4000);
  const action = useAction(reload);
  const created = useRef(0);
  const [address, setAddress] = useState('');
  const [query, setQuery] = useState({text: '', field: 'title', category: 'any', scene: '', full_length: true});
  const [found, setFound] = useState<any>(null);
  const [watching, setWatching] = useState<any>(null);

  // A new place for the upload, made only when a file is actually sent.
  const place = async (title: string) => created.current ||= (await api('/clipper/videos', {body: {title}})).story_id;
  const uploaded = async () => {
    const id = created.current;
    created.current = 0;
    try { await api(`/clipper/videos/${id}/analyse`, {method: 'POST'}); } catch { /* the video page says why */ }
    router.push(`/clipper/${id}`);
  };
  const find = () => action.run('find', async () => { setWatching(null); setFound(await api('/clipper/search', {body: query})); });
  const keep = (c: any, on: boolean) => action.run(`keep${c.id}`, async () => {
    await api(`/clipper/found/${c.id}/save`, {body: {keep: on}});
    if (found) setFound({...found, results: found.results.map((r: any) => r.id === c.id ? {...r, status: on ? 'saved' : 'found'} : r)});
  });

  const card = (c: any) => (
    <li key={c.id} className="card">
      {watching === c.id && c.preview_url
        ? (/youtube|archive\.org\/embed/.test(c.preview_url)
          ? <iframe src={c.preview_url} title={c.title} allowFullScreen referrerPolicy="strict-origin-when-cross-origin" className="mb-2 aspect-video w-full rounded-lg bg-black" />
          : <video src={c.preview_url} controls autoPlay className="mb-2 aspect-video w-full rounded-lg bg-black" />)
        : <Thumb src={c.thumbnail_url} className="mb-2 aspect-video" />}
      <p className="font-semibold leading-snug">{c.title}</p>
      <p className="sub text-sm">{c.duration ? stamp(c.duration) : 'Length not stated'} · {c.provider.replace('_', ' ')}{c.creator && ` · ${c.creator}`}</p>
      <p className={`mt-1 text-sm ${c.acquisition.blocked ? 'text-muted' : 'text-good'}`}>{c.acquisition.blocked ? c.acquisition.why : `Can be imported: ${c.rights.license}. Check the source page first.`}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {c.preview_url ? <button className="btn" onClick={() => setWatching(watching === c.id ? null : c.id)}>{watching === c.id ? 'Close' : 'Preview'}</button> : null}
        <a className="btn" href={c.source_url} target="_blank" rel="noreferrer noopener">Source</a>
        <button className="btn" disabled={!!action.busy} onClick={() => keep(c, c.status !== 'saved')}>{c.status === 'saved' ? 'Saved ✓' : 'Save'}</button>
        {!c.acquisition.blocked && <button className="btn btn-primary" disabled={!!action.busy}
          onClick={() => confirm(`Have you opened the source page and checked that this video may be used?\n\n${c.source_url}`)
            && action.run(`in${c.id}`, async () => router.push(`/clipper/${(await api(`/clipper/found/${c.id}/import`, {body: {checked_source: true}})).story_id}`))}>Import</button>}
      </div>
      {c.acquisition.blocked && <div className="mt-2">
        <p className="mb-2 text-sm text-muted">Have the file and the creator&apos;s permission? Upload it here.</p>
        <Upload candidate={c} prepare={() => place(c.title)} onDone={uploaded} />
      </div>}
    </li>
  );

  return (
    <>
      <Header title="Movie & Entertainment Clipper" sub="Bring in a long video, pick its best moments, and turn them into square or reel clips." />
      <div role="tablist" className="mb-5 flex flex-wrap gap-2">
        {TABS.map(([k, label]) => <button key={k} role="tab" aria-selected={tab === k} className={`btn ${tab === k ? 'btn-primary' : ''}`} onClick={() => setTab(k)}>{label}</button>)}
      </div>
      <Problem error={action.error || error} />

      {tab === 'library' && <>
        <section className="card mb-5">
          <h2 className="h2 mb-1">Add a video</h2>
          <p className="sub mb-3">Upload a video (up to 1 GB), or paste the address of a video page.</p>
          <div className="mb-3"><Upload prepare={() => place('')} onDone={uploaded} noCommentary video /></div>
          <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); action.run('url', async () => {
            const c = await api('/clipper/url', {body: {url: address}});
            setAddress(''); setFound({results: [{...c, status: 'saved'}], errors: {}, not_set_up: []}); setTab('find'); }); }}>
            <input className="input max-w-md" aria-label="Video address" placeholder="https://archive.org/details/…" value={address} onChange={e => setAddress(e.target.value)} />
            <button className="btn" disabled={address.length < 8 || !!action.busy}>{action.busy === 'url' ? 'Reading…' : 'Add from address'}</button>
          </form>
        </section>
        {data && !data.videos.length && <Empty title="No videos yet">Upload one above, or use Find videos.</Empty>}
        <ul className="grid-cards">{data?.videos.map((v: any) => <li key={v.story_id} className="card">
          <Thumb src={v.thumbnail} className="mb-2 aspect-video" />
          <p className="font-semibold leading-snug">{v.title}</p>
          <p className="sub text-sm">{v.duration ? stamp(v.duration) : 'Not downloaded yet'} · {v.source.replace('_', ' ')} · imported {new Date(v.imported).toLocaleDateString()}</p>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm"><Badge value={v.state === 'ready' ? 'approved' : v.state === 'failed' ? 'failed' : 'running'} label={v.state} />
            <span className="text-muted">Transcript {v.transcript} · {v.suggestions} suggested · {v.clips.length} clip{v.clips.length === 1 ? '' : 's'}</span></p>
          {v.progress !== null && <div className="mt-2"><Progress value={v.progress} /></div>}
          {v.error && <p className="mt-1 text-sm text-bad">{v.error}</p>}
          {!!v.clips.length && <ul className="mt-2 text-sm">{v.clips.slice(0, 4).map((c: any) => <li key={c.story_id}><Link className="link" href={`/timeline/${c.story_id}`}>{c.title}</Link></li>)}</ul>}
          <div className="mt-3 flex gap-2">
            <Link className="btn btn-primary" href={`/clipper/${v.story_id}`}>Open</Link>
            <button className="btn btn-danger" disabled={!!action.busy} onClick={() => confirm(`Delete “${v.title}” and its ${v.clips.length} clip${v.clips.length === 1 ? '' : 's'} for good? The files are removed from the server, so download anything you want to keep first. Published clips are kept.`)
              && action.run(`del${v.story_id}`, () => api(`/clipper/videos/${v.story_id}`, {method: 'DELETE'}))}>Delete</button>
          </div>
        </li>)}</ul>
        {!!data?.saved.length && <>
          <h2 className="h2 mb-2 mt-8">Saved videos</h2>
          <ul className="grid-cards items-start">{data.saved.map(card)}</ul>
        </>}
      </>}

      {tab === 'find' && <>
        <form className="card mb-5 space-y-3" onSubmit={e => { e.preventDefault(); find(); }}>
          <div className="grid gap-3 sm:grid-cols-[2fr_1fr_1fr_1fr]">
            <label><span className="label">Title, actor, creator or genre</span><input className="input" maxLength={100} value={query.text} onChange={e => setQuery({...query, text: e.target.value})} /></label>
            <label><span className="label">That is a</span><select className="input" value={query.field} onChange={e => setQuery({...query, field: e.target.value})}>
              <option value="title">Title</option><option value="person">Actor or creator</option><option value="genre">Genre</option></select></label>
            <label><span className="label">Type</span><select className="input" value={query.category} onChange={e => setQuery({...query, category: e.target.value})}>
              {data?.categories.map((k: string) => <option key={k} value={k}>{CATEGORY[k] || k}</option>)}</select></label>
            <label><span className="label">Scene</span><select className="input" value={query.scene} onChange={e => setQuery({...query, scene: e.target.value})}>
              {data?.scenes.map((k: string) => <option key={k} value={k}>{SCENE[k] ?? k}</option>)}</select></label>
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5" checked={query.full_length} onChange={e => setQuery({...query, full_length: e.target.checked})} />Full-length videos only (10 minutes or more)</label>
          <button className="btn btn-primary" disabled={!!action.busy}>{action.busy === 'find' ? 'Searching…' : 'Search'}</button>
          <p className="sub text-sm">Internet Archive and Wikimedia files can be downloaded when their licence allows it. YouTube and Dailymotion are for finding only: nothing is downloaded from them.</p>
        </form>
        {found && <>
          {!!found.not_set_up.length && <p className="sub mb-2">Not searched (no key in Settings): {found.not_set_up.join(', ')}</p>}
          {Object.entries(found.errors).map(([k, v]) => <p key={k} className="mb-2 text-sm text-bad">{k}: {String(v)}</p>)}
          {!found.results.length && <Empty title="Nothing found">Try fewer words, or untick full-length only.</Empty>}
          <ul className="grid-cards items-start">{found.results.map(card)}</ul>
        </>}
      </>}

      {tab === 'captions' && <CaptionTemplates />}
    </>
  );
}
