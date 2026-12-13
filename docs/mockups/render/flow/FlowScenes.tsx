// PROPOSAL ONLY: Scenes. Approved clips in order; the studio adds captions (current word highlighted), end card and music,
// then exports per platform. Export opens only after the owner approves every clip.
import {SHOTS} from '../fixtures.mjs';
import {ChatBox, FlowFrame} from './FlowFrame';

export default function FlowScenes() {
  const chat = <>
    <div className="flow-chat-log">
      <div className="bubble me">Put shot 3 before shot 2.</div>
      <div className="bubble them">Done: the order is now 1, 3, 2, 4. Captions moved with their lines.</div>
      <div className="bubble them">Export opens when all 4 clips are approved (1 of 4 so far).</div>
    </div>
    <ChatBox placeholder="Ask to reorder, trim, or change the music" button="Send · Free" />
  </>;
  const order = [SHOTS[0], SHOTS[2], SHOTS[1], SHOTS[3]];
  return <FlowFrame on="scenes" chat={chat}>
    <div className="spread"><h1 style={{margin: 0}}>Scenes</h1><span className="ep-status warn">Waiting for you: approve 3 more clips</span></div>
    <p className="sub">Drag the clips into order. 12 s in all.</p>
    <div className="timeline">
      {order.map((s: any, i) => <div className="tile" key={s.number}>
        {s.image ? <img src={s.image.url} alt="" /> : <div style={{aspectRatio: '9 / 16', background: 'var(--panel-2)', display: 'grid', placeItems: 'center'}} className="small muted">No clip yet</div>}
        <div className="tile-body"><b>{i + 1} · Shot {String(s.number).padStart(2, '0')}</b><span className="small muted">{s.seconds} s · {s.status_label}</span></div>
      </div>)}
      <div className="tile"><div style={{aspectRatio: '9 / 16', background: 'var(--accent-soft)', display: 'grid', placeItems: 'center', textAlign: 'center'}} className="small"><b>End card</b><br />Follow for more</div>
        <div className="tile-body"><b>End card</b><span className="small muted">2 s</span></div></div>
    </div>
    <div className="grid cols-2" style={{marginTop: 14}}>
      <section className="card stack"><b>Captions</b>
        <div style={{background: '#111', color: '#fff', borderRadius: 8, padding: '18px 10px', textAlign: 'center', fontWeight: 800, fontSize: 20}}>
          IT&apos;S <span style={{color: '#ffd23f'}}>PLASTIC,</span> ROB.</div>
        <span className="small muted">The word being said is highlighted. Words come from the shot lines.</span>
        <div className="row"><button className="btn sm">Change the look · Free</button></div></section>
      <section className="card stack"><div><b>Music and end card</b></div>
        <div className="small">Music: Light comedy loop (library) · −18 dB under voices</div>
        <div className="small">End card: Oddly Relatable · Follow for more</div>
        <div className="row"><button className="btn sm">Change music · Free</button><button className="btn sm">Change end card · Free</button></div></section>
    </div>
    <section className="card stack" style={{marginTop: 14}}><b>Export</b>
      <div className="row">
        <button className="btn primary" disabled>TikTok 9:16 · Free</button><button className="btn" disabled>YouTube Shorts · Free</button><button className="btn" disabled>Instagram Reels · Free</button></div>
      <span className="small muted">Opens when all clips are approved. Exports run on this computer: no cost.</span></section>
  </FlowFrame>;
}
