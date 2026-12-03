'use client';
// Kit studio (docs/kit-dashboard-integration-spec.md): two-panel videos drawn by the kit, free. Idea drafting comes later; for
// now a new video starts as a copy of Video 1.
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {Empty, ErrorBox} from '@/components/ui';

export default function KitList() {
  const router = useRouter();
  const list = useApi<{projects: any[]}>('/kit/projects');
  const {busy, error, run} = useAction();
  const make = () => run('new', async () => { const p = await api('/kit/projects', {body: {}}); router.push(`/kit/${p.id}`); });
  const rows = list.data?.projects;
  return (
    <div className="stack" style={{maxWidth: 760, margin: '0 auto'}}>
      <h1>Kit studio</h1>
      <p className="sub">Two characters side by side, drawn by the studio. Making and previewing a video is free.</p>
      <div className="row"><button className="btn primary" disabled={!!busy} onClick={make}>{busy ? 'Creating…' : 'New video from Video 1'}</button>
        <span className="small muted">Free. Writing a story from your own idea is not built yet.</span></div>
      <ErrorBox error={error || list.error} />
      {!rows && !list.error ? <p className="muted">Loading…</p> : null}
      {rows && !rows.length ? <Empty>No videos yet.</Empty> : null}
      {rows && rows.length ? <div className="card home-list">{rows.map(p => (
        <div className="home-row" key={p.id}>
          <div className="home-row-text"><div className="home-row-title">{p.title}</div>
            <div className="home-row-meta"><span className="muted">{p.videos ? 'Has a preview' : 'No preview yet'}</span></div></div>
          <Link className="btn primary sm" href={`/kit/${p.id}`}>Continue</Link>
        </div>))}</div> : null}
    </div>
  );
}
