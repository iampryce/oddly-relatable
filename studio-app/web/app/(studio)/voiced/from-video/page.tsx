'use client';
// Stick Man Studio › Voiced Skit › From video: every shot list in progress, each with one plain status and Continue.
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {Crumbs} from '@/components/FromVideo';
import {Project, progressText, projectHref} from '@/lib/fromVideo';

export default function FromVideoList() {
  const router = useRouter();
  const {data, error} = useApi<Project[]>('/from-video/projects');
  const act = useAction();
  const start = () => act.run('new', async () => {
    const p = await api<Project>('/from-video/projects', {body: {}});
    router.push(projectHref(p.id));
  });
  return <>
    <Crumbs />
    <div className="spread"><h1 style={{margin: 0}}>From video</h1>
      <button className="btn primary" disabled={!!act.busy} onClick={start}>{act.busy ? 'Starting…' : 'Start a shot list · Free'}</button></div>
    <p className="sub">ChatGPT writes the shot table for your reference video; you paste its answer here once per batch, and the dashboard keeps every shot, picture and clip.</p>
    <ErrorBox error={error || act.error} />
    {!data ? <p className="muted">Loading…</p> : !data.length
      ? <div className="card empty">No shot lists yet. Press <b>Start a shot list</b>.</div>
      : <div className="card home-list">{data.map(p => (
        <div className="home-row" key={p.id}>
          <div className="home-row-text">
            <div className="home-row-title">{p.title}</div>
            <div className="home-row-meta"><span className={`ep-status ${p.status.tone}`}>{p.status.text}</span>
              {p.counts.shots ? <span className="muted"> · {progressText(p.counts)}</span> : null}</div>
          </div>
          <Link className="btn primary sm" href={projectHref(p.id)}>Continue</Link>
        </div>))}</div>}
    <p className="small muted" style={{marginTop: 16}}>Archived shot lists are on the <Link href="/archive">Archive</Link> page.</p>
  </>;
}
