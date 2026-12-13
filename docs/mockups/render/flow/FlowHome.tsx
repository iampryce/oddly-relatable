// PROPOSAL ONLY: Home in the Flow style. No project open: one chat box in the middle, recent projects below, nothing else.
import Link from 'next/link';
import {projectHref} from '@/lib/fromVideo';
import {API} from '../fixtures.mjs';

export default function FlowHome() {
  const lists: any[] = API['/from-video/projects'];
  return <>
    <div className="home-chat stack">
      <h1 style={{margin: 0}}>What do you want to make?</h1>
      <textarea rows={3} placeholder="Type an idea, paste a link note, or attach a video" aria-label="What do you want to make?" />
      <div className="spread">
        <div className="chips"><span className="chip">Explainer</span><span className="chip" style={{borderColor: 'var(--accent)', color: 'var(--accent)'}}>Voiced Skit · From video</span><span className="chip">Attach a recording</span></div>
        <button className="btn primary">Make it · Free</button>
      </div>
    </div>
    <section className="card" style={{padding: 0, maxWidth: 760, margin: '18px auto'}}>
      <div className="spread" style={{padding: '10px 14px', borderBottom: '1px solid var(--line)'}}><b>Recent projects</b><Link href="/archive" className="small">Archive</Link></div>
      <div className="home-list">
        {lists.map(p => <div className="home-row" key={p.id}>
          <div className="home-row-text"><div className="home-row-title">{p.title}</div>
            <div className="home-row-meta"><span className="muted">Voiced Skit · From video · </span><span className={`ep-status ${p.status.tone}`}>{p.status.text}</span></div></div>
          <Link className="btn primary sm" href={projectHref(p.id)}>Continue</Link></div>)}
        <div className="home-row"><div className="home-row-text"><div className="home-row-title">Sample: savers vs spenders</div>
          <div className="home-row-meta"><span className="muted">Explainer · </span><span className="ep-status warn">Waiting for you: approve the story</span></div></div>
          <a className="btn primary sm" href="#">Continue</a></div>
      </div>
    </section>
  </>;
}
