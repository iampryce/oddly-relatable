// PROPOSAL ONLY: Characters as a first-class section. Made once, full body, with a voice; locked and attached to every prompt.
import {pic} from '../fixtures.mjs';
import {ChatBox, FlowFrame} from './FlowFrame';

const CAST = [
  {name: 'Kay', hue: 20, voice: 'Voice: Kay (warm, quick)', used: 3, locked: true},
  {name: 'Rob', hue: 200, voice: 'Voice: Rob (slow, dry)', used: 3, locked: true},
];

export default function FlowCharacters() {
  const chat = <>
    <div className="flow-chat-log">
      <div className="bubble me">Make a third character: Ada, Kay&apos;s sister, same style.</div>
      <div className="bubble them">I will make one clean full-body picture of Ada, 9:16, with the locked style.
        <div className="small muted" style={{margin: '4px 0'}}>One test picture first; no batch until you say so.</div>
        <div className="row"><button className="btn sm primary">Go · $0.04</button><button className="btn sm">Cancel</button></div>
        <div className="small muted">Price shown first (sample price)</div></div>
    </div>
    <ChatBox placeholder="Describe a character, or attach a picture" button="Send · Free" chips={<span className="chip lock">Style: approved master</span>} />
  </>;
  return <FlowFrame on="characters" chat={chat}>
    <div className="spread"><h1 style={{margin: 0}}>Characters</h1>
      <div className="row"><button className="btn">Upload a picture · Free</button><button className="btn primary">New character</button></div></div>
    <p className="sub">Made once, then locked: every picture and clip prompt in this project gets them attached.</p>
    <div className="tiles" style={{gridTemplateColumns: 'repeat(auto-fill, minmax(190px, 1fr))'}}>
      {CAST.map(c => <div className="tile" key={c.name}>
        <img src={pic(c.name, 'figure', 540, 960, c.hue)} alt={`${c.name}, full body (sample)`} />
        <div className="tile-body">
          <div className="spread"><b>{c.name}</b><span className="badge good">🔒 Locked</span></div>
          <span className="small">{c.voice} <button className="btn sm">▶ Play</button></span>
          <span className="small muted">Used in {c.used} shots</span>
          <div className="row"><button className="btn sm">Unlock to change</button></div>
        </div>
      </div>)}
      <div className="tile" style={{display: 'grid', placeItems: 'center', minHeight: 300, borderStyle: 'dashed'}}>
        <div className="stack" style={{textAlign: 'center', padding: 12}}>
          <b>Ada</b><span className="small muted">Waiting for you: one test picture (see the chat)</span>
          <span className="badge warn">Not locked yet</span>
        </div>
      </div>
    </div>
    <h3>Sets</h3>
    <div className="tiles"><div className="tile wide"><img src={pic('Flat living room', 'set', 540, 540, 40)} alt="Flat living room (sample)" />
      <div className="tile-body"><b>Flat living room</b><span className="badge good">🔒 Locked</span></div></div>
      <div className="tile wide" style={{display: 'grid', placeItems: 'center', borderStyle: 'dashed'}}><div className="small" style={{padding: 10, textAlign: 'center'}}><b>Kitchen</b><br /><span className="muted">No picture yet</span><br /><button className="btn sm" style={{marginTop: 6}}>Add a picture · Free</button></div></div></div>
  </FlowFrame>;
}
