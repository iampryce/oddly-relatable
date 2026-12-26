'use client';
import Link from 'next/link';
import {api} from '@/lib/api';
import {kindName, STATUS, tone, took} from '@/lib/format';

const TONES = {good: 'bg-good/15 text-good', bad: 'bg-bad/15 text-bad', busy: 'bg-busy/15 text-busy', warn: 'bg-accent/15 text-accent', muted: 'bg-panel2 text-muted'};

export function Badge({value, label}: {value: string; label?: string}) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${TONES[tone(value)]}`}>{label || STATUS[value] || value.replace(/_/g, ' ')}</span>;
}

export function Header({title, sub, children}: {title: string; sub?: string; children?: React.ReactNode}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="h1">{title}</h1>{sub && <p className="sub mt-1">{sub}</p>}</div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

export function Problem({error}: {error?: string}) {
  return error ? <div role="alert" className="mb-4 rounded-lg border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-bad">{error}</div> : null;
}

export function Empty({title, children}: {title: string; children?: React.ReactNode}) {
  return <div className="card border-dashed text-center"><p className="font-medium">{title}</p><div className="sub mt-2">{children}</div></div>;
}

export function Progress({value}: {value: number}) {
  return <div className="h-1.5 w-full overflow-hidden rounded bg-panel2"><div className="h-full bg-accent transition-all" style={{width: `${value}%`}} /></div>;
}

export function Thumb({src, className = ''}: {src?: string; className?: string}) {
  return src
    // eslint-disable-next-line @next/next/no-img-element
    ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" className={`w-full rounded-lg bg-ink object-cover ${className}`} />
    : <div className={`grid w-full place-items-center rounded-lg bg-ink text-xs text-muted ${className}`}>No preview</div>;
}

function duration(j: any): string {
  const live = j.status === 'running' || j.status === 'queued';
  if (!live && !j.finished_at) return '';
  const t = took(j.created_at, live ? null : j.finished_at);
  return t ? `${j.status === 'running' ? 'running for' : j.status === 'queued' ? 'waiting for' : 'took'} ${t} · ` : '';
}

export function Jobs({jobs, retry}: {jobs: any[]; retry?: (id: number) => void}) {
  return (
    <ul className="divide-y divide-line">
      {jobs.map(j => (
        <li key={j.id} className="py-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge value={j.status} />
            <span className="font-medium">{kindName(j.kind)}</span>
            {j.story && <Link className="link" href={`/stories/${j.project_id}`}>{j.story}</Link>}
            <span className="ml-auto text-xs text-muted">{duration(j)}{j.log?.trim().split('\n').pop()}</span>
            {(j.status === 'failed' || j.status === 'cancelled') && retry && <button className="btn" onClick={() => retry(j.id)}>Retry</button>}
            {(j.status === 'queued' || j.status === 'running') && <button className="btn btn-danger" onClick={() => api(`/jobs/${j.id}/cancel`, {method: 'POST'})}>Cancel</button>}
          </div>
          {j.status === 'running' && <div className="mt-2"><Progress value={j.progress} /></div>}
          {j.error && <details className="mt-1 text-sm"><summary className="cursor-pointer text-bad">This did not finish. Press Retry, or open for details.</summary><p className="mt-1 text-muted">{j.error}</p></details>}
        </li>
      ))}
    </ul>
  );
}
