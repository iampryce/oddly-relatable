'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useState} from 'react';
import {Clapperboard, FileText, Film, Home, Images, ListChecks, LogOut, Menu, Mic, Plug, Send, Settings, Video} from 'lucide-react';
import {api} from '@/lib/api';

const NAV: {title: string; items: [string, string, typeof Home][]}[] = [
  {title: '', items: [['/', 'Home', Home], ['/stories', 'My videos', Clapperboard], ['/library', 'Footage', Images], ['/published', 'Published', Send]]},
  {title: 'Tools', items: [['/scripts', 'Scripts', FileText], ['/voiceovers', 'Voices', Mic], ['/editor', 'Editor', Film], ['/queue', 'Progress', ListChecks]]},
  {title: 'Setup', items: [['/integrations', 'Connections', Plug], ['/settings', 'Settings', Settings]]},
];

export default function Shell({children}: {children: React.ReactNode}) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  return (
    <div className="min-h-screen md:flex">
      <div className="flex items-center justify-between border-b border-line bg-panel px-4 py-3 md:hidden">
        <span className="font-semibold">Barnaby Blinks</span>
        <button className="btn" onClick={() => setOpen(!open)} aria-expanded={open}><Menu size={18} />Menu</button>
      </div>
      <nav className={`${open ? 'block' : 'hidden'} shrink-0 overflow-y-auto border-line bg-panel p-4 md:sticky md:top-0 md:flex md:h-screen md:w-64 md:flex-col md:border-r`}>
        <div className="mb-6 hidden items-center gap-3 px-1 md:flex">
          <span className="grid size-10 place-items-center rounded-2xl bg-accent text-white"><Video size={20} /></span>
          <span className="leading-tight"><span className="block font-bold">Barnaby Blinks</span><span className="text-sm text-muted">True stories, real footage</span></span>
        </div>
        {NAV.map(group => (
          <div key={group.title} className="mb-4">
            {group.title && <p className="mb-1 px-3 text-xs font-semibold uppercase tracking-wider text-muted/80">{group.title}</p>}
            {group.items.map(([href, label, Icon]) => (
              <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={active(href) ? 'page' : undefined}
                className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] ${active(href) ? 'bg-accent/10 font-semibold text-accent' : 'text-text/80 hover:bg-panel2'}`}>
                <Icon size={19} aria-hidden />{label}
              </Link>
            ))}
          </div>
        ))}
        <button className="mt-auto flex items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] text-muted hover:bg-panel2"
          onClick={async () => { await api('/auth/logout', {method: 'POST'}); window.location.href = '/login'; }}><LogOut size={19} aria-hidden />Sign out</button>
      </nav>
      <main className="min-w-0 flex-1 p-4 md:p-8"><div className="mx-auto max-w-6xl">{children}</div></main>
    </div>
  );
}
