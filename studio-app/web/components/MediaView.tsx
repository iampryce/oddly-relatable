'use client';
// The media views of one shot list (milestone 2 of docs/dashboard-flow-style-plan.md): All media, Images, Clips, Uploads.
// Read-only: the pictures and clips already added on the shot cards and the References page. Nothing is generated here.
import Link from 'next/link';
import {ErrorBox, Empty} from '@/components/ui';
import {Crumbs} from '@/components/FromVideo';
import {useProject} from '@/components/ProjectFrame';
import {MEDIA_EMPTY, MediaItem, MediaKind, mediaCounts, mediaHref, mediaItems, megabytes} from '@/lib/fromVideo';

const TITLE: Record<MediaKind, string> = {media: 'All media', images: 'Images', clips: 'Clips', uploads: 'Uploads'};
const SUB: Record<MediaKind, string> = {
  media: 'Every picture and clip in this shot list, in shot order, then the reference pictures.',
  images: 'The shot pictures, then the reference pictures.',
  clips: 'The clip of each shot, in shot order.',
  uploads: 'Every file you added, newest first.',
};

export default function MediaView({kind}: {kind: MediaKind}) {
  const {p, error} = useProject();
  if (!p) return <><Crumbs /><ErrorBox error={error} />{!error ? <p className="muted">Loading…</p> : null}</>;
  const items = mediaItems(p, kind);
  const counts = mediaCounts(p);
  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>{TITLE[kind]}</h1>
    <p className="sub">{SUB[kind]}</p>
    <nav className="seg media-switch" aria-label="Show">
      {(['media', 'images', 'clips', 'uploads'] as const).map(k => <Link key={k} href={mediaHref(p.id, k)} className={k === kind ? 'on' : ''}
        aria-current={k === kind ? 'page' : undefined}>{TITLE[k]} · {counts[k]}</Link>)}
    </nav>
    {!items.length ? <Empty>{MEDIA_EMPTY[kind]}</Empty>
      : kind === 'uploads' ? <UploadList items={items} /> : <div className="media-grid">{items.map(m => <Tile key={m.key} m={m} />)}</div>}
  </>;
}

function Tile({m}: {m: MediaItem}) {
  return <figure className="media-tile">
    {m.kind === 'image'
      ? <a href={m.file.url} target="_blank" rel="noreferrer" aria-label={`Open ${m.label} ${m.what} at full size`}>
          <img src={m.file.url} alt={`${m.label}, ${m.what}`} loading="lazy" /></a>
      : <video src={m.file.url} poster={m.poster} controls playsInline preload="metadata" aria-label={`${m.label}, clip`} />}
    <figcaption><Link href={m.href}><b>{m.label}</b></Link> <span className="muted">· {m.what}</span></figcaption>
  </figure>;
}

function UploadList({items}: {items: MediaItem[]}) {
  return <div className="card" style={{padding: 0}}><div className="home-list">
    {items.map(m => <div className="home-row" key={m.key}>
      {m.kind === 'image' ? <img src={m.file.url} alt="" className="media-thumb" />
        : m.poster ? <img src={m.poster} alt="" className="media-thumb" /> : <div className="media-thumb" aria-hidden />}
      <div className="home-row-text">
        <div className="home-row-title" style={{fontSize: 14}}>{m.file.name}</div>
        <div className="home-row-meta muted"><Link href={m.href}>{m.label}</Link> · {m.what} · {megabytes(m.file.size)}
          {m.file.added_at ? ` · added ${new Date(m.file.added_at).toLocaleString()}` : ''}</div>
      </div>
      <a className="btn sm" href={m.file.url} target="_blank" rel="noreferrer">Open</a>
    </div>)}
  </div></div>;
}
