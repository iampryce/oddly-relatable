'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useState} from 'react';
import {api} from '@/lib/api';

const NAV = [
  ['/', 'Overview'], ['/stories', 'Projects'], ['/library', 'Footage Library'], ['/scripts', 'Story Scripts'],
  ['/voiceovers', 'Voiceovers'], ['/editor', 'Video Editor'], ['/queue', 'Render Queue'], ['/published', 'Published Videos'],
  ['/integrations', 'Integrations'], ['/settings', 'Settings'],
];

export default function Shell({children}: {children: React.ReactNode}) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  return (
    <div className="min-h-screen md:flex">
      <div className="flex items-center justify-between border-b border-line px-4 py-3 md:hidden">
        <span className="font-semibold">Barnaby Blinks Studio</span>
        <button className="btn" onClick={() => setOpen(!open)} aria-expanded={open}>Menu</button>
      </div>
      <nav className={`${open ? 'block' : 'hidden'} shrink-0 border-line bg-panel p-4 md:sticky md:top-0 md:flex md:h-screen md:w-60 md:flex-col md:border-r`}>
        <div className="mb-6 hidden items-center gap-3 md:flex">
          <span className="grid size-9 place-items-center rounded-xl bg-accent font-bold text-ink">B</span>
          <span className="leading-tight"><span className="block font-semibold">Barnaby Blinks</span><span className="text-xs text-muted">Studio</span></span>
        </div>
        {NAV.map(([href, label]) => (
          <Link key={href} href={href} onClick={() => setOpen(false)}
            className={`block rounded-lg px-3 py-2 text-sm ${active(href) ? 'bg-panel2 font-medium text-accent' : 'text-muted hover:text-text'}`}>{label}</Link>
        ))}
        <button className="mt-auto px-3 py-2 text-left text-sm text-muted hover:text-text"
          onClick={async () => { await api('/auth/logout', {method: 'POST'}); window.location.href = '/login'; }}>Sign out</button>
      </nav>
      <main className="min-w-0 flex-1 p-4 md:p-8"><div className="mx-auto max-w-6xl">{children}</div></main>
    </div>
  );
}
