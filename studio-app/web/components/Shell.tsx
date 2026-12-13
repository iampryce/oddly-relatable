'use client';
// The studio frame (owner's UX standard, 2026-12-01): a simple menu: Home, Library, Archive, Settings. Studios are switched from the
// top. Characters (the old house cast) sit inside Library and Chat inside Settings. Everything else (Overview, Ideas, Scripts, Storyboards,
// Production, Lab, Video Library, Publishing, Bin) is still at its own address and listed under Settings › Advanced; nothing was removed.
import Link from 'next/link';
import {usePathname, useRouter} from 'next/navigation';
import {api} from '@/lib/api';
import StudioSwitcher from '@/components/StudioSwitcher';

const NAV = [['/', 'Home'], ['/explainer/library', 'Library'], ['/archive', 'Archive'], ['/settings', 'Settings']] as const;

// the pages reached from Settings › Advanced keep Settings highlighted
export const ADVANCED = [
  ['/chat', 'Chat', 'Ask the studio questions'],
  ['/overview', 'Overview', 'Studio totals, disk use and recent activity'], ['/ideas', 'Ideas', 'Script-first ideas and audio uploads'],
  ['/scripts', 'Scripts', 'Scripts waiting for approval'], ['/storyboards', 'Storyboards', 'Storyboards waiting for approval'],
  ['/production', 'Production', 'Every job: running, failed, retry'], ['/lab', 'Lab', 'Shot and model comparisons'],
  ['/library', 'Video Library', 'Finished videos'], ['/publishing', 'Publishing', 'YouTube uploads'],
  ['/bin', 'Bin', 'Deleted episodes, characters and sets'],
] as const;

function active(path: string, href: string): boolean {
  if (href === '/') return path === '/' || path.startsWith('/episodes') || path.startsWith('/kit') || (path.startsWith('/voiced') && !path.startsWith('/voiced/library')) ||
    (path.startsWith('/explainer') && !path.startsWith('/explainer/library'));
  if (href === '/explainer/library') return path.startsWith('/explainer/library') || path.startsWith('/characters') || path.startsWith('/voiced/library');
  if (href === '/settings') return path.startsWith('/settings') || ADVANCED.some(([h]) => path.startsWith(h));
  return path.startsWith(href);
}

export default function Shell({children}: {children: React.ReactNode}) {
  const path = usePathname();
  const router = useRouter();
  const toggle = () => {
    const el = document.documentElement;
    const dark = el.dataset.theme ? el.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    el.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('odd-theme', el.dataset.theme); } catch {}
  };
  const logout = async () => { await api('/auth/logout', {method: 'POST'}).catch(() => {}); router.push('/login'); };
  return (
    <div className="app">
      <header className="appbar">
        <Link href="/" className="brand"><span className="brand-mark" aria-hidden>R</span><span>Rivet AI Studio</span></Link>
        <StudioSwitcher />
        <nav className="topnav" aria-label="Main">
          {NAV.map(([href, label]) => <Link key={href} href={href} className={active(path, href) ? 'on' : ''}
            aria-current={active(path, href) ? 'page' : undefined}>{label}</Link>)}
        </nav>
        <details className="usermenu">
          <summary aria-label="Menu" title="Menu">⋯</summary>
          <div className="usermenu-panel">
            <button className="btn sm" onClick={toggle}>Switch light / dark</button>
            <button className="btn sm" onClick={logout}>Sign out</button>
          </div>
        </details>
      </header>
      <main className="main">{children}</main>
    </div>
  );
}
