'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useState} from 'react';
import {ChevronDown, Clapperboard, FileText, Film, Home, Images, ListChecks, LogOut, Menu, Mic, Palette, Plug, Scissors, Send, Settings, Video} from 'lucide-react';
import {api} from '@/lib/api';

type Item = [string, string, typeof Home];
const MAIN: Item[] = [['/', 'Home', Home], ['/stories', 'My videos', Clapperboard], ['/clipper', 'Movie Clipper', Scissors], ['/library', 'Footage', Images], ['/branding', 'Branding kits', Palette], ['/published', 'Published', Send]];
const MORE: Item[] = [['/scripts', 'Scripts', FileText], ['/voiceovers', 'Voices', Mic], ['/editor', 'Editor', Film], ['/queue', 'Progress', ListChecks]];
const SETUP: Item[] = [['/integrations', 'Connections', Plug], ['/settings', 'Settings', Settings]];

export default function Shell({children}: {children: React.ReactNode}) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  const [more, setMore] = useState(false);
  const item = ([href, label, Icon]: Item) => (
    <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={active(href) ? 'page' : undefined}
      className={`flex items-center gap-3 rounded-lg px-3 py-3 text-base md:py-2 md:text-[15px] ${active(href) ? 'bg-panel2 font-semibold text-accent' : 'text-muted hover:text-text'}`}>
      <Icon size={18} aria-hidden />{label}
    </Link>
  );
  return (
    <div className="min-h-screen md:flex">
      <div className="flex items-center justify-between border-b border-line bg-panel px-4 py-3 md:hidden">
        <span className="font-semibold">Barnaby Blinks</span>
        <button className="btn" onClick={() => setOpen(!open)} aria-expanded={open}><Menu size={18} />Menu</button>
      </div>
      <nav className={`${open ? 'block' : 'hidden'} shrink-0 overflow-y-auto border-line bg-panel p-4 md:sticky md:top-0 md:flex md:h-screen md:w-56 md:flex-col md:border-r`}>
        <div className="mb-6 hidden items-center gap-3 px-1 md:flex">
          <span className="grid size-9 place-items-center rounded-xl bg-accent text-white"><Video size={20} /></span>
          <span className="font-bold">Barnaby Blinks</span>
        </div>
        {MAIN.map(item)}
        <button type="button" onClick={() => setMore(!more)} aria-expanded={more} className="mt-1 flex w-full cursor-pointer items-center gap-3 rounded-lg px-3 py-3 text-base text-muted hover:text-text md:py-2 md:text-[15px]">
          <ChevronDown size={18} className={`transition ${more || MORE.some(m => active(m[0])) ? 'rotate-180' : ''}`} aria-hidden />More
        </button>
        {(more || MORE.some(m => active(m[0]))) && <div className="pl-3">{MORE.map(item)}</div>}
        <div className="mt-auto pt-4">{SETUP.map(item)}</div>
        <button className="flex items-center gap-3 rounded-lg px-3 py-3 text-left text-base text-muted hover:text-text md:py-2 md:text-[15px]"
          onClick={async () => { await api('/auth/logout', {method: 'POST'}); window.location.href = '/login'; }}><LogOut size={19} aria-hidden />Sign out</button>
      </nav>
      <main className="min-w-0 flex-1 p-4 md:p-10"><div className="mx-auto max-w-5xl">{children}</div></main>
    </div>
  );
}
