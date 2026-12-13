// PROPOSAL ONLY (docs/dashboard-flow-style-plan.md): the Flow-style frame inside one project. Left: the project menu.
// Middle: the media. Right: the chat that drives the project. Rendered with SAMPLE DATA for the owner's review.
import Link from 'next/link';
import {PROJECT} from '../fixtures.mjs';

export const MENU = [
  ['shots', 'Shot list', 4], ['media', 'All media', 9], ['images', 'Images', 3], ['clips', 'Clips', 2],
  ['characters', 'Characters', 2], ['scenes', 'Scenes', 1], ['uploads', 'Uploads', 3],
] as const;

export function FlowFrame({on, children, chat}: {on: string; children: React.ReactNode; chat: React.ReactNode}) {
  const base = `/voiced/from-video/${PROJECT.id}`;
  return <div className="flow">
    <nav className="flow-menu" aria-label="This project">
      <div className="label">Project</div>
      <b style={{padding: '2px 10px 8px', fontSize: 14}}>{PROJECT.title}</b>
      {MENU.map(([id, label, n]) => <Link key={id} href={`${base}/${id}`} className={on === id ? 'on' : ''}><span>{label}</span><span className="count">{n}</span></Link>)}
      <hr />
      <Link href={`${base}/archived`}><span>Archived</span><span className="count">1</span></Link>
      <div className="small muted" style={{padding: '4px 10px'}}>Archived items are hidden, never deleted.</div>
    </nav>
    <div className="flow-mid">{children}</div>
    <aside className="flow-chat" aria-label="Chat">
      <div className="flow-chat-head">Chat <span className="small muted">· drives this project</span></div>
      {chat}
    </aside>
    <nav className="flow-tabs" aria-label="This project">
      {[['shots', 'Shots'], ['media', 'Media'], ['characters', 'Characters'], ['scenes', 'Scenes'], ['more', 'More']].map(([id, label]) =>
        <a key={id} href="#" className={on === id ? 'on' : ''}>{label}</a>)}
    </nav>
  </div>;
}

export function ChatBox({placeholder, button, chips}: {placeholder: string; button: string; chips?: React.ReactNode}) {
  return <div className="flow-chat-input">
    {chips ? <div className="chips">{chips}</div> : null}
    <textarea rows={3} placeholder={placeholder} aria-label="Message" />
    <div className="row" style={{justifyContent: 'flex-end'}}><button className="btn primary">{button}</button></div>
  </div>;
}

export const LockedChips = () => <>
  <span className="chip lock">Kay</span><span className="chip lock">Rob</span><span className="chip lock">Style: approved master</span><span className="chip">9:16</span>
</>;
