// PROPOSAL ONLY: a Voiced Skit project in the Flow-style frame, on its Shot list (the From video flow, unchanged inside).
import Link from 'next/link';
import {FlagList} from '@/components/FromVideo';
import {pasteSummary, progressText, shotHref, statusTone, timeText} from '@/lib/fromVideo';
import {PROJECT} from '../fixtures.mjs';
import {ChatBox, FlowFrame, LockedChips} from './FlowFrame';

const pad2 = (n: number) => String(n).padStart(2, '0');

export default function FlowProject() {
  const p: any = PROJECT;
  const chat = <>
    <div className="flow-chat-log">
      <div className="bubble them">Step 1 is done: name and notes. Ask ChatGPT for the shot list, then paste its whole answer here.</div>
      <div className="bubble me">(pasted ChatGPT&apos;s answer: next batch, 661 characters)</div>
      <div className="bubble them">{pasteSummary(p.last_paste)}<br /><span className="small muted">1 part was not used. Nothing was guessed.</span></div>
      <div className="bubble them">Shot 04: the line is too fast (11 words in 3 s). Ask ChatGPT for a shorter line?<div className="row" style={{marginTop: 6}}>
        <button className="btn sm">Copy the ask · Free</button></div></div>
    </div>
    <ChatBox placeholder="Paste ChatGPT's answer, or ask for something" button="Send · Free" chips={<LockedChips />} />
  </>;
  return <FlowFrame on="shots" chat={chat}>
    <div className="spread"><h1 style={{margin: 0}}>Shot list</h1><span className="small muted">{progressText(p.counts)}</span></div>
    <p className="sub"><span className={`ep-status ${p.status.tone}`}>{p.status.text}</span></p>
    <div className="chips" style={{margin: '4px 0 12px'}}>
      <span className="chip">✓ Name and notes</span><span className="chip">✓ Shot list · 2 pastes</span><span className="chip">Pictures 3/4</span><span className="chip">Clips 2/4</span><span className="chip">Scenes: after all are approved</span>
    </div>
    <div className="card" style={{padding: 0}}><div className="home-list">
      {p.shots.map((s: any) => (
        <div className="home-row" key={s.number} style={{alignItems: 'flex-start'}}>
          {s.image ? <img src={s.image.url} alt="" style={{width: 54, height: 96, objectFit: 'cover', borderRadius: 6, flex: 'none'}} />
            : <div style={{width: 54, height: 96, borderRadius: 6, border: '2px dashed var(--line)', flex: 'none'}} />}
          <div className="home-row-text">
            <div className="home-row-title">Shot {pad2(s.number)} <span className="muted small">· {timeText(s)}</span></div>
            <div className="small">{s.speaker ? <b>{s.speaker}: </b> : null}{s.line}</div>
            <div className="home-row-meta"><span className={`ep-status ${statusTone(s.status)}`}>{s.status_text}</span></div>
            <FlagList flags={s.flags} />
          </div>
          <Link className="btn primary sm" href={shotHref(p.id, s.number)}>Continue</Link>
        </div>))}
    </div></div>
    <p className="small muted">Pictures are made in Google Flow or WaveSpeed and clips in the Grok app, then added on each shot card (as today).</p>
  </FlowFrame>;
}
