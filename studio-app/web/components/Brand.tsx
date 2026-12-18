/** The services' own logos (Simple Icons), so people recognise them at a glance. */
import {siClaude, siDailymotion, siElevenlabs, siInternetarchive, siPexels, siPixabay, siWikimediacommons, siYoutube} from 'simple-icons';
import {Film, HardDriveUpload, Mic} from 'lucide-react';

const BRANDS: Record<string, {name: string; icon: {path: string; hex: string}}> = {
  claude: {name: 'Claude', icon: siClaude},
  wikimedia: {name: 'Wikimedia Commons', icon: siWikimediacommons},
  internet_archive: {name: 'Internet Archive', icon: siInternetarchive},
  pexels: {name: 'Pexels', icon: siPexels},
  pixabay: {name: 'Pixabay', icon: siPixabay},
  youtube: {name: 'YouTube', icon: siYoutube},
  dailymotion: {name: 'Dailymotion', icon: siDailymotion},
  elevenlabs: {name: 'ElevenLabs', icon: siElevenlabs},
};

export const brandName = (key: string) => BRANDS[key]?.name || (key === 'coverr' ? 'Coverr' : key === 'upload' ? 'Your file' : key === 'piper' ? 'Piper' : key.replace(/_/g, ' '));

export default function Brand({name, size = 18, className = ''}: {name: string; size?: number; className?: string}) {
  const b = BRANDS[name];
  if (!b) {
    const Fallback = name === 'piper' ? Mic : name === 'coverr' ? Film : HardDriveUpload;
    return <Fallback size={size} className={`shrink-0 text-muted ${className}`} aria-hidden />;
  }
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill={`#${b.icon.hex}`} className={`shrink-0 ${className}`} role="img" aria-label={b.name}>
      <path d={b.icon.path} />
    </svg>
  );
}
