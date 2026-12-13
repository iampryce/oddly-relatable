'use client';
// The project frame (docs/UX-STANDARD-v2.md; milestone 1 of docs/dashboard-flow-style-plan.md). Left: the project menu.
// Middle: the page. Right: the chat, where ChatGPT's answer is pasted. On a phone the menu is a bottom tab bar and the chat
// a one-line box above it that grows while you type or paste. The frame loads the project once and shares it with the pages.
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {createContext, useContext, useEffect, useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {RawFlag} from '@/components/FromVideo';
import {ParseFlag, Project, Ref, chatOpening, menuActive, pasteSummary, projectMenu, tabActive} from '@/lib/fromVideo';

type Shared = {
  p: Project | null; error: string; reload: () => Promise<void>; setData: (p: Project) => void;
  archivedRefs: Ref[]; reloadArchived: () => Promise<void>; pasted: number;
};
const ProjectContext = createContext<Shared | null>(null);

export function useProject(): Shared {
  const c = useContext(ProjectContext);
  if (!c) throw new Error('useProject is used outside the project frame');
  return c;
}

export function ProjectFrame({id, children}: {id: string; children: React.ReactNode}) {
  const {data: p, error, reload, setData} = useApi<Project>(`/from-video/projects/${id}`);
  const archived = useApi<Ref[]>(`/from-video/projects/${id}/refs?archived=true`);
  const [pasted, setPasted] = useState(0);
  const path = usePathname();
  // the frame stays mounted while you move between its pages: load the project again on each move (statuses may have changed)
  const first = useRef(true);
  useEffect(() => { if (first.current) { first.current = false; return; } reload(); archived.reload(); }, [path]); // eslint-disable-line react-hooks/exhaustive-deps
  const shared: Shared = {p, error, reload, setData: v => setData(v), archivedRefs: archived.data || [],
    reloadArchived: archived.reload, pasted};
  const menu = p ? projectMenu(p, archived.data?.length || 0) : [];
  const on = menuActive(path);
  return <ProjectContext.Provider value={shared}>
    <div className="pframe">
      <nav className="pframe-menu" aria-label="This shot list">
        <div className="pframe-label">Shot list from video</div>
        <b className="pframe-title">{p?.title || '…'}</b>
        {menu.map(m => <Link key={m.id} href={m.href} className={on === m.id ? 'on' : ''} aria-current={on === m.id ? 'page' : undefined}>
          <span>{m.label}</span><span className="pframe-count">{m.count ?? ''}</span></Link>)}
        <p className="small muted pframe-note">Archived items are hidden, never deleted.</p>
      </nav>
      <div className="pframe-mid">{children}</div>
      {p ? <PasteChat p={p} onRead={v => { setData(v); setPasted(n => n + 1); }} /> : <aside className="pframe-chat" aria-label="Chat" />}
      <nav className="pframe-tabs" aria-label="This shot list">
        {menu.filter(m => m.tab).map(m => <Link key={m.id} href={m.href} className={tabActive(on) === m.id ? 'on' : ''}
          aria-current={tabActive(on) === m.id ? 'page' : undefined}>{m.short}{m.count ? ` · ${m.count}` : ''}</Link>)}
      </nav>
    </div>
  </ProjectContext.Provider>;
}

// The chat. For now it reads pastes only (Free; no paid calls). What the last paste did, and what was not used, shows here.
function PasteChat({p, onRead}: {p: Project; onRead: (p: Project) => void}) {
  const [answer, setAnswer] = useState('');
  const [justPasted, setJustPasted] = useState(false);
  const act = useAction();
  const last = p.last_paste;
  const locked = p.step === 'setup' || p.archived;
  const read = () => act.run('paste', async () => {
    const r = await api<any>(`/from-video/projects/${p.id}/paste`, {body: {text: answer}});
    onRead(r.project); setAnswer(''); setJustPasted(true);
  });
  return <aside className="pframe-chat" aria-label="Chat">
    <div className="pframe-chat-head">Chat <span className="small muted">· paste ChatGPT&apos;s answer here</span></div>
    <div className="pframe-chat-log" aria-live="polite">
      <div className="bubble them">{chatOpening(p)}</div>
      {last ? <div className={`bubble them${justPasted ? ' fresh' : ''}${justPasted || (!p.shots?.length && last.flags.length) ? ' keep' : ''}`}>
        <div className="small muted">{justPasted ? 'Read it.' : 'Your last paste:'}</div>
        {pasteSummary(last)}
        {last.flags.length ? <details open={justPasted || !p.shots?.length} style={{marginTop: 6}}>
          <summary className="small">{flagSummary(last.flags)}</summary>
          {last.flags.some(f => f.kind !== 'library_match')
            ? <p className="small muted" style={{margin: '6px 0'}}>If a part matters, ask ChatGPT to send it again in the shot format, then paste the answer.</p> : null}
          <div className="stack">{last.flags.map((f, i) => <div key={i} className="stack" style={{gap: 6}}>
            <RawFlag message={f.message} raw={f.raw} />
            {f.kind === 'library_match' && last.id ? <LibraryChoice pid={p.id} pasteId={last.id} flag={f} onDone={onRead} /> : null}
          </div>)}</div>
        </details> : null}
      </div> : null}
    </div>
    <div className="pframe-chat-input">
      <ErrorBox error={act.error} />
      <textarea aria-label="Paste ChatGPT's answer" className="mono" rows={5} value={answer} disabled={locked}
        onChange={e => setAnswer(e.target.value)}
        placeholder={p.archived ? 'This shot list is archived' : p.step === 'setup' ? 'First give it a name' : "Paste ChatGPT's answer"} />
      <button className="btn primary" disabled={locked || !answer.trim() || !!act.busy} onClick={read}>
        {act.busy === 'paste' ? 'Reading…' : 'Read it · Free'}</button>
    </div>
  </aside>;
}

// A Step 1 name that is already in the shared library: nothing is linked by guess. The owner picks the library's character
// (this project then uses its newest locked version; a different Step 1 text becomes a new draft) or makes a new one.
// "2 parts were not used" for parts the parser left out; a name already in the library is a question, counted apart.
function flagSummary(flags: ParseFlag[]): string {
  const asks = flags.filter(f => f.kind === 'library_match' && !f.resolved).length;
  const unused = flags.filter(f => f.kind !== 'library_match').length;
  const bits = [];
  if (unused) bits.push(`${unused} part${unused === 1 ? ' was' : 's were'} not used.`);
  if (asks) bits.push(`${asks} name${asks === 1 ? ' is' : 's are'} already in the library: choose below.`);
  if (!bits.length) bits.push('Library names chosen.');
  return `${bits.join(' ')} Nothing was guessed.`;
}

function LibraryChoice({pid, pasteId, flag, onDone}: {pid: number; pasteId: number; flag: ParseFlag; onDone: (p: Project) => void}) {
  const act = useAction();
  if (flag.resolved) return <div className="small muted">Done: {flag.resolved}</div>;
  const choose = (choice: 'library' | 'new', gid = '') => act.run(`${choice}${gid}`, async () => {
    const r = await api<any>(`/from-video/projects/${pid}/step1/resolve`, {body: {paste_id: pasteId, name: flag.name, choice, gid}});
    onDone(r.project);
  });
  return <div className="row">
    <ErrorBox error={act.error} />
    {(flag.options || []).map(o => <button key={o.gid} className="btn sm primary" disabled={!!act.busy} onClick={() => choose('library', o.gid)}>
      Use the library&apos;s {o.name} ({o.gid})</button>)}
    <button className="btn sm" disabled={!!act.busy} onClick={() => choose('new')}>Make a new {flag.name}</button>
  </div>;
}
