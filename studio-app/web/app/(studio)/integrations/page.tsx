'use client';
import Link from 'next/link';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {when} from '@/lib/format';
import {Badge, Header, Problem} from '@/components/ui';
import Brand from '@/components/Brand';
import {TOOL} from '@/lib/format';

export default function Integrations() {
  const {data, error, reload} = useData<any>('/integrations', 5000);
  const action = useAction(reload);
  if (!data) return <><Header title="Connections" /><Problem error={error} /></>;
  return (
    <>
      <Header title="Connections" sub="Claude runs the studio through this connector, on your own Claude subscription." />
      <Problem error={action.error || error} />
      <div className="card mb-4 space-y-3">
        <h2 className="h2 flex items-center gap-2"><Brand name="claude" size={22} />Claude connector
          <Badge value={data.connections.length ? 'done' : 'awaiting'} label={data.connections.length ? 'connected' : 'not connected'} /></h2>
        <label className="block"><span className="label">Connector address</span><input className="input" readOnly value={data.mcp_url} onFocus={e => e.target.select()} /></label>
        {!data.mcp_public && <p className="text-sm text-accent">This address only works on this computer. Claude needs the public https address, set as MCP_PUBLIC_URL on the server.</p>}
        {!data.password_ready && <p className="text-sm text-accent">Set OWNER_EMAIL and OWNER_PASSWORD_HASH on the server: connecting asks for that password.</p>}
        <ol className="list-decimal space-y-1 pl-5 text-sm">
          <li>In Claude, open Settings, then Connectors, then Add custom connector.</li>
          <li>Name it Barnaby Studio and paste the connector address.</li>
          <li>Press Connect and sign in with your studio email and password.</li>
          <li>In a new chat, turn the connector on and say: “Find three videos of volunteers helping after a flood and show me the best candidates.”</li>
        </ol>
        {data.connections.map((c: any) => <p key={c.client_id} className="text-sm">Signed in: {c.name}</p>)}
        {!!data.connections.length && <button className="btn btn-danger" onClick={() => confirm('Sign Claude out of the studio?') && action.run('off', () => api('/integrations/disconnect', {method: 'POST'}))}>Disconnect Claude</button>}
      </div>
      <div className="card mb-4 space-y-2">
        <h2 className="h2">Footage sources and services</h2>
        {data.providers.map((p: any) => <div key={p.key} className="flex flex-wrap items-center gap-2 text-sm">
          <Badge value={p.configured ? 'done' : 'awaiting'} label={p.configured ? (p.needs ? 'key saved' : 'no key needed') : 'awaiting key'} />
          <Brand name={p.key} /><span className="font-medium">{p.name}</span><span className="text-muted">{p.downloads ? '' : 'search only. '}{p.note}</span></div>)}
        <div className="flex items-center gap-2 text-sm"><Badge value={data.elevenlabs ? 'done' : 'awaiting'} label={data.elevenlabs ? 'key saved' : 'awaiting key'} /><Brand name="elevenlabs" /><span className="font-medium">ElevenLabs voices (paid, optional)</span></div>
        <div className="flex items-center gap-2 text-sm"><Badge value={data.youtube_upload ? 'done' : 'awaiting'} label={data.youtube_upload ? 'credentials saved' : 'awaiting credentials'} /><Brand name="youtube" /><span className="font-medium">YouTube upload</span></div>
        <p className="sub">Enter keys in <Link className="link" href="/settings">Settings</Link>. A saved key shows it is present, not that it works.</p>
      </div>
      <div className="card"><h2 className="h2 mb-2">What Claude did</h2>
        {!data.operations.length ? <p className="sub">No tool calls yet.</p> : <ul className="space-y-1 text-sm">{data.operations.map((o: any) => <li key={o.id} className="flex flex-wrap gap-2">
          <span className="text-muted">{when(o.created_at)}</span><span className="font-medium">{TOOL[o.tool] || o.tool}</span>
          {o.project_id && <Link className="link" href={`/stories/${o.project_id}`}>project {o.project_id}</Link>}
          <span className={o.ok ? 'text-muted' : 'text-bad'}>{o.ok ? `${o.milliseconds} ms` : o.error}</span></li>)}</ul>}
      </div>
    </>
  );
}
