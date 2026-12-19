'use client';
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData, usePoll} from '@/lib/hooks';
import {nextStep, ORIGINAL_STEP, STEP, when} from '@/lib/format';
import {ArrowRight, Check, ChevronDown} from 'lucide-react';
import {Badge, Header, Jobs, Problem} from '@/components/ui';
import Search from '@/components/Search';
import Candidates from '@/components/Candidates';
import SelectionBar from '@/components/SelectionBar';
import {obtainable, selectable, stillPicking} from '@/lib/picking';
import Asset from '@/components/Asset';
import Upload from '@/components/Upload';
import Publish from '@/components/Publish';
import SearchOptions from '@/components/SearchOptions';
import {DEFAULT_SEARCH, describe, inView, type SearchSettings} from '@/lib/recency';

function Step({n, title, done, current, children}: {n: number; title: string; done: boolean; current: number; children: React.ReactNode}) {
  const [open, setOpen] = useState<boolean | null>(null);
  const shown = open ?? n === current;   // only the step you are on is open, unless you choose otherwise
  // A step that has been open stays open when the story moves on: what you were looking at does not vanish.
  useEffect(() => { if (n === current) setOpen(o => o ?? true); }, [n, current]);
  return (
    <section id={`step-${n}`} className="mb-3">
      <button type="button" onClick={() => setOpen(!shown)} aria-expanded={shown}
        className={`flex w-full cursor-pointer items-center gap-3 rounded-2xl border bg-panel px-4 py-3.5 text-left ${n === current ? 'border-accent/60' : 'border-line'}`}>
        <span className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-bold ${done ? 'bg-good text-white' : n === current ? 'bg-accent text-white' : 'bg-panel2 text-muted'}`}>{done ? <Check size={17} /> : n}</span>
        <span className="h2 flex-1">{title}</span>
        <ChevronDown size={20} className={`text-muted transition ${shown ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {shown && <div className="pt-3">{children}</div>}
    </section>
  );
}

function Settings({s, reload}: {s: any; reload: () => void}) {
  const options = useData<any>('/formats');
  const [draft, setDraft] = useState<any>({});
  const action = useAction(reload);
  const value = (k: string) => draft[k] ?? s[k] ?? '';
  const set = (k: string, v: unknown) => setDraft({...draft, [k]: v});
  return (
    <details className="card mb-5">
      <summary className="min-h-11 cursor-pointer py-2 font-semibold md:min-h-8 md:py-0.5">Video settings</summary>
      {s.script_approved ? <p className="sub mt-2">Locked because the script is approved. Saving a changed script reopens them.</p> : (
        <form className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={e => { e.preventDefault(); action.run('settings', async () => { await api(`/stories/${s.id}/settings`, {method: 'PATCH', body: draft}); setDraft({}); }); }}>
          <label><span className="label">Format</span><select className="input" value={value('content_format')} onChange={e => set('content_format', e.target.value)}>{options.data?.formats.map((f: any) => <option key={f.key} value={f.key}>{f.name}</option>)}</select></label>
          <label><span className="label">Channel</span><input className="input" maxLength={80} value={value('channel')} onChange={e => set('channel', e.target.value)} /></label>
          <label><span className="label">Length (seconds)</span><input className="input" type="number" min={10} max={180} value={value('target_seconds')} onChange={e => set('target_seconds', Number(e.target.value) || undefined)} /></label>
          <label><span className="label">Shape</span><select className="input" value={value('aspect')} onChange={e => set('aspect', e.target.value)}>{options.data?.aspects.map((a: string) => <option key={a}>{a}</option>)}</select></label>
          <button className="btn btn-primary sm:w-fit" disabled={!Object.keys(draft).length || !!action.busy}>Save settings</button>
          <div className="sm:col-span-2 lg:col-span-3"><Problem error={action.error} /></div>
        </form>
      )}
    </details>
  );
}

export default function Story() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data: s, error, reload} = useData<any>(`/stories/${id}`);
  const busyJobs = s?.jobs.some((j: any) => j.status === 'queued' || j.status === 'running');
  const [all, setAll] = useState(false);
  const [opened, setOpened] = useState<number[]>([]);      // scenes showing every result
  const [none, setNone] = useState<number | null>();         // where the sources had nothing further
  const action = useAction(reload);
  const [ids, setIds] = useState<number[]>([]);          // ticked clips, remembered while you look elsewhere
  useEffect(() => { try { setIds(JSON.parse(localStorage.getItem(`picked-${id}`) || '[]')); } catch { setIds([]); } }, [id]);
  const keepIds = (change: (old: number[]) => number[]) => setIds(old => {
    const next = change(old);
    localStorage.setItem(`picked-${id}`, JSON.stringify(next));
    return next;
  });
  const picks = {ids, toggle: (c: number) => keepIds(o => o.includes(c) ? o.filter(x => x !== c) : [...o, c])};
  const [mine, setMine] = useState(false);                // show only clips that can be downloaded
  useEffect(() => { setMine(localStorage.getItem('only-downloadable') === '1'); }, []);
  const [choice, setChoice] = useState<Partial<SearchSettings>>({});   // only what you changed
  usePoll(!!busyJobs, reload);    // live progress while a task runs
  if (!s) return <><Problem error={error} /><p className="sub">Loading…</p></>;
  const post = (name: string, path: string, body?: unknown) => action.run(name, () => api(`/stories/${id}${path}`, {method: 'POST', body}));
  const footage = s.footage.filter((a: any) => a.kind === 'footage');
  const scenes = s.script.scenes || [];
  const render = s.render;
  // The last search first, in its own order; older results after it.
  const latest: number[] = s.search.latest || [];
  const place = (c: any) => latest.includes(c.id) ? latest.indexOf(c.id) : latest.length;
  const last: SearchSettings | null = s.search.settings ?? null;
  const settings: SearchSettings = {...DEFAULT_SEARCH, ...last, ...choice};
  const setSettings = (change: Partial<SearchSettings>) => setChoice({...choice, ...change});
  const inPeriod = s.candidates.filter((c: any) => inView(c, ids));
  const ordered = inPeriod.filter((c: any) => !mine || obtainable(c)).sort((a: any, b: any) => place(a) - place(b));
  const candidates = all ? ordered : ordered.slice(0, 6);
  const original = s.original;
  const current = stillPicking(s, footage.length) ? (original ? 2 : 1)
    : original
    ? ORIGINAL_STEP[s.status] ?? (render || s.voiceover.current ? 4 : s.script_approved ? 3 : 1)
    : STEP[s.status] ?? (render ? 5 : s.voiceover.current ? 5 : s.script_approved ? 4 : scenes.length ? 3 : footage.length ? 2 : 1);
  const at = original ? {voice: 3, video: 4, youtube: 5} : {voice: 4, video: 5, youtube: 6};
  // Search results, scene by scene. Every format shows them here, whoever searched (this button or Claude).
  // None of these will do: ask the sources for further results, keeping what is here.
  const findMore = (scene: number | null) => <button type="button" className="btn" disabled={!!action.busy}
    onClick={() => action.run(`more${scene}`, async () => {
      const {added} = await api(`/stories/${id}/search-more`, {body: {scene, ...choice}});
      setNone(added ? undefined : scene);
      if (scene === null) setAll(true); else setOpened(o => o.includes(scene) ? o : [...o, scene]);
    })}>{action.busy === `more${scene}` ? 'Asking the sources…' : none === scene ? 'Nothing further, try other words' : 'Find more'}</button>;
  const sources = !!s.search.report.length && (
    <ul className="card mb-3 grid gap-1 text-sm sm:grid-cols-2" aria-label="Sources searched">
      {s.search.report.map((r: any) => <li key={r.key}><span className="font-medium">{r.name}</span> <span className="text-muted">({r.kind})</span>: {
        r.status === 'searched' ? `${r.results} result(s)${r.older_left_out ? `, ${r.older_left_out} older left out` : ''}${
          r.date_filter === 'no_dates' ? ', gives no publication dates' : ''}${r.popularity === '' ? ', no popularity numbers' : ''}` : r.status === 'not_asked' ? 'not asked'
          : <span className="text-bad">{r.status === 'not_set_up' ? 'not searched. ' : r.status === 'failed' ? 'failed. ' : `${r.results} result(s), then failed. `}{r.detail}</span>}</li>)}
    </ul>
  );
  const usable = inPeriod.filter(obtainable).length;
  const onlyMine = !!s.candidates.length && (
    <label className="mb-3 flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={mine}
      onChange={e => { setMine(e.target.checked); localStorage.setItem('only-downloadable', e.target.checked ? '1' : '0'); }} />
      Show only clips I can download ({usable} of {inPeriod.length}). The others are for looking: you would need the creator&apos;s permission and file.</label>
  );
  const sceneSearch = (
    <>
    {last && <p className="sub mb-2">{describe(last)}{s.candidates.length > inPeriod.length && ` ${s.candidates.length - inPeriod.length} older result(s) from earlier searches are put away.`}</p>}
    {sources}
    {!!s.scene_plan.length && onlyMine}
    {original && <div className="mb-3"><SearchOptions value={settings} onChange={setSettings} /></div>}
    <div className="mb-3"><button type="button" className="btn" disabled={!!action.busy} onClick={() => post('scenes', '/search-scenes', settings)}>{action.busy === 'scenes' ? 'Searching each scene…' : scenes.length ? 'Find footage for each scene' : 'Find footage for this idea'}</button></div>
    {s.scene_plan.map((plan: any) => {
      const found = plan.results.map((r: any) => s.candidates.find((c: any) => c.id === r.candidate_id)).filter((c: any) => c && c.status !== 'rejected' && inView(c, ids) && (!mine || obtainable(c)));
      return (
        <div key={plan.scene} className="mb-6">
          <h3 className="h2">Scene {plan.scene}</h3>
          <p className="sub mb-3">{plan.description || plan.queries.join(', ')}</p>
          {found.length ? <Candidates items={opened.includes(plan.scene) ? found : found.slice(0, 3)} reload={reload} picks={picks} /> : <p className="sub">{mine ? 'Nothing you can download for this scene yet. Untick the box above to see the rest, or press Find more.' : 'Nothing was found for this scene.'}</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            {found.length > 3 && <button type="button" className="btn" onClick={() => setOpened(opened.includes(plan.scene) ? opened.filter(n => n !== plan.scene) : [...opened, plan.scene])}>
              {opened.includes(plan.scene) ? 'Show top 3' : `Show all ${found.length}`}</button>}
            {findMore(plan.scene)}
          </div>
        </div>
      );
    })}
    </>
  );
  return (
    <>
      <Header title={s.title} sub={s.prompt !== s.title ? s.prompt : undefined}>
        <span className="text-sm text-muted">{s.format_name}{s.channel && ` · ${s.channel}`} · {s.aspect}</span>
        <Badge value={s.status} />
        <Link className="btn" href={`/moments/${id}`}>Cut moments from a long video</Link>
        <button className="btn btn-danger" onClick={() => confirm('Delete this story? Downloaded media stays in the library.') && action.run('del', async () => { await api(`/stories/${id}`, {method: 'DELETE'}); router.push('/stories'); })}>Delete video</button>
      </Header>
      <Problem error={action.error || error || s.error} />
      <div className="mb-5 flex items-start gap-3 rounded-2xl border border-accent/30 bg-accent/5 p-4" role="status">
        <ArrowRight className="mt-0.5 shrink-0 text-accent" aria-hidden />
        <p><span className="font-semibold">Next: </span>{nextStep(s)}</p>
      </div>
      <Settings s={s} reload={reload} />
      {!!s.jobs.length && <div className="card mb-6"><Jobs jobs={s.jobs.slice(0, 3)} retry={jid => action.run('retry', () => api(`/jobs/${jid}/retry`, {method: 'POST'}))} /></div>}

      {original ? <>
      <Step n={original ? 1 : 3} title={original ? 'Script and storyboard' : 'Script'} current={current} done={s.script_approved}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <Link className="btn" href={`/editor/${id}`}>{scenes.length ? 'Edit scenes' : 'Write it myself'}</Link>
            <span className="sub self-center">Or ask Claude: “{original ? 'Write the storyboard' : 'Write the narration'} for project {id}”.</span>
          </div>
          {scenes.map((x: any, i: number) => <p key={i} className="text-sm"><span className="text-muted">{i + 1}.</span> {x.visual && <span className="block text-muted">On screen: {x.visual}</span>}{x.narration || <em className="text-muted">no narration</em>}{!x.asset_id && <span className="text-accent"> (needs a visual)</span>}</p>)}
          {!!s.script.claims_to_check?.length && <p className="text-sm text-accent">Check before approving: {s.script.claims_to_check.join('; ')}</p>}
          {!!scenes.length && !s.script_approved && scenes.every((x: any) => x.asset_id) && <button className="btn btn-primary" onClick={() => post('approve', '/script/approve', {version: s.script_version})}>Approve script</button>}
        </div>
      </Step>

      <Step n={2} title={original ? 'Visuals' : 'Your clips'} current={current} done={!!footage.length && current > 2}>
        {original && <p className="sub mb-3">Find footage below or add your own picture or video for each scene, then choose it for that scene under <Link className="link" href={`/editor/${id}`}>Edit scenes</Link> (or ask Claude to). The studio does not generate pictures.</p>}
        {!s.scene_plan.length && onlyMine}
        {sceneSearch}
        {!s.scene_plan.length && ordered.length > 6 && <button className="btn mb-3" onClick={() => setAll(!all)}>{all ? 'Show top 6' : `Show all ${ordered.length}`}</button>}
        {!s.scene_plan.length && !!s.candidates.length && <Candidates items={candidates} reload={reload} picks={picks} />}
        {!s.scene_plan.length && !!s.search.latest && <div className="mb-3">{findMore(null)}</div>}
        <div className="mb-3"><Upload projectId={Number(id)} onDone={reload} /></div>
        <div className="grid-cards">{footage.map((a: any) => <Asset key={a.id} a={a} reload={reload} projectId={Number(id)} />)}</div>
      </Step>

      </> : <>
      <Step n={1} title="Find footage" current={current} done={!!footage.length}>
        <Search busy={action.busy === 'search'} initial="" settings={settings} onSettings={setSettings}
          onSearch={(queries, providers) => post('search', '/search', {queries, providers, ...settings})} />
        {Object.entries(s.search.errors as Record<string, string>).map(([k, v]) => <p key={k} className="sub text-bad">{k}: {v}</p>)}
        {!!s.candidates.length && !s.scene_plan.length && <div className="mb-3 flex gap-2">
          {ordered.length > 6 && <button className="btn" onClick={() => setAll(!all)}>{all ? 'Show top 6' : `Show all ${ordered.length}`}</button>}
        </div>}
        {!s.scene_plan.length && onlyMine}
        {sceneSearch}
        {!s.scene_plan.length && <Candidates items={candidates} reload={reload} picks={picks} />}
        {!s.scene_plan.length && !!s.search.latest && <div className="mt-3">{findMore(null)}</div>}
      </Step>

      <Step n={2} title={original ? 'Visuals' : 'Your clips'} current={current} done={!!footage.length && current > 2}>
        {original && <p className="sub mb-3">Find footage below or add your own picture or video for each scene, then choose it for that scene under <Link className="link" href={`/editor/${id}`}>Edit scenes</Link> (or ask Claude to). The studio does not generate pictures.</p>}
        <div className="mb-3"><Upload projectId={Number(id)} onDone={reload} /></div>
        <div className="grid-cards">{footage.map((a: any) => <Asset key={a.id} a={a} reload={reload} projectId={Number(id)} />)}</div>
      </Step>

      <Step n={3} title={original ? 'Script and storyboard' : 'Script'} current={current} done={s.script_approved}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <Link className="btn" href={`/editor/${id}`}>{scenes.length ? 'Edit scenes' : 'Write it myself'}</Link>
            <span className="sub self-center">Or ask Claude: “{original ? 'Write the storyboard' : 'Write the narration'} for project {id}”.</span>
          </div>
          {scenes.map((x: any, i: number) => <p key={i} className="text-sm"><span className="text-muted">{i + 1}.</span> {x.visual && <span className="block text-muted">On screen: {x.visual}</span>}{x.narration || <em className="text-muted">no narration</em>}{!x.asset_id && <span className="text-accent"> (needs a visual)</span>}</p>)}
          {!!s.script.claims_to_check?.length && <p className="text-sm text-accent">Check before approving: {s.script.claims_to_check.join('; ')}</p>}
          {!!scenes.length && !s.script_approved && scenes.every((x: any) => x.asset_id) && <button className="btn btn-primary" onClick={() => post('approve', '/script/approve', {version: s.script_version})}>Approve script</button>}
        </div>
      </Step>

      </>}

      <Step n={at.voice} title="Voice" current={current} done={s.voiceover.current}>
        <div className="card space-y-3">
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={!s.script_approved || !!action.busy} onClick={() => post('voice', '/voiceover')}>{s.voiceover.current ? 'Regenerate changed lines' : 'Generate voiceover'}</button>
            <Link className="btn" href="/voiceovers">Change voice</Link>
          </div>
          {!s.voiceover.current && !!s.voiceover.clips.length && <p className="text-sm text-accent">The script changed since this audio was made.</p>}
          {s.voiceover.clips.filter(Boolean).map((c: any) => <div key={c.scene} className="flex flex-wrap items-center gap-3 text-sm"><audio src={c.url} controls preload="none" className="h-8" /><span className="text-muted">{c.text}</span></div>)}
        </div>
      </Step>

      <Step n={at.video} title="Video" current={current} done={!!render?.approved && render.current}>
        <div className="card flex flex-wrap items-start gap-5">
          {render && <video key={render.url} src={render.url} poster={render.thumbnail} controls className="w-64 rounded-xl bg-black" />}
          <div className="space-y-3">
            {!!footage.length && <Link className="btn btn-primary" href={`/timeline/${id}`}>Open the video editor</Link>}
            {!!s.timeline_revision && <p className="text-sm text-muted">Rendering uses your saved timeline.</p>}
            <button className="btn" disabled={!s.voiceover.current || !s.script_approved || !!action.busy} onClick={() => post('render', '/render')}>{render ? 'Render again' : 'Render video'}</button>
            {render && !render.current && <p className="text-sm text-accent">This video is from an older script or timeline.</p>}
            {render?.credits && <p className="max-w-md whitespace-pre-line text-xs text-muted">{render.credits}</p>}
            {render?.current && !render.approved && <button className="btn btn-primary block" onClick={() => post('ok', '/render/approve', {render_id: render.id})}>Approve this video</button>}
            {render && <a className="btn" href={render.url} download>Download MP4</a>}
          </div>
        </div>
      </Step>

      <Step n={at.youtube} title="YouTube" current={current} done={s.publications.some((p: any) => p.video_id)}><Publish s={s} reload={reload} /></Step>

      <details className="card"><summary className="h2 min-h-11 cursor-pointer py-2 md:min-h-8 md:py-0.5">History</summary>
        <ul className="mt-3 space-y-1 text-sm">{s.events.map((e: any) => <li key={e.id}><span className="text-muted">{when(e.created_at)}</span> {e.message}</li>)}</ul></details>
      <SelectionBar items={s.candidates.filter((c: any) => ids.includes(c.id) && selectable(c))} reload={reload}
        remove={c => keepIds(o => c === undefined ? [] : o.filter(x => x !== c))} />
    </>
  );
}
