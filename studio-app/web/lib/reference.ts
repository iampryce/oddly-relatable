// M4c (docs/production-dashboard-plan.md): the Reference pack. TEST ONLY and private: the reference video, its audio, the
// contact sheets and the shot-cut list are for analysis (ChatGPT), never a production asset. Pure helpers, tested in
// reference.test.ts. Everything comes from the studio's own API; the page calls nothing else.
import type {FileInfo} from './fromVideo.ts';

export type Sheet = {id: number; number: number; start_s: number; end_s: number; file: FileInfo};
export type Cuts = {threshold: number; times: number[]; made_at: string; scenes: {n: number; start: number; end: number; length: number}[]; text: string};
export type ReferencePack = {
  label: string; sheet_label: string; cuts_label: string;
  video: FileInfo; duration_s?: number | null; fps?: number | null; width?: number | null; height?: number | null; aspect?: string;
  audio: FileInfo; peaks: {per_second: number; values: number[]} | null; sheets: Sheet[]; cuts: Cuts | null;
  transcript: {text: string; at: string | null; source: string; versions: number}; replaced?: number;
};

export const ASSUMED_FPS = 30;

// "0:03.20": minutes, seconds and hundredths
export function timecode(t: number): string {
  const s = Math.max(0, t);
  const m = Math.floor(s / 60);
  const rest = s - m * 60;
  return `${m}:${rest.toFixed(2).padStart(5, '0')}`;
}

// The frame at time t (counted from 0), with the fps ffprobe gave, else 30 (and the page says so).
export function frameAt(t: number, fps: number | null | undefined): number {
  return Math.floor(Math.max(0, t) * (fps || ASSUMED_FPS) + 1e-6);
}

// One-frame step: the time of the next (dir 1) or previous (dir -1) frame, kept inside the video.
export function stepFrame(t: number, dir: 1 | -1, fps: number | null | undefined, duration: number | null | undefined): number {
  const f = fps || ASSUMED_FPS;
  const frame = frameAt(t, f) + dir;
  const next = Math.max(0, frame) / f;
  return duration ? Math.min(next, Math.max(0, duration - 1 / f)) : next;
}

export function readOut(p: Pick<ReferencePack, 'duration_s' | 'fps' | 'width' | 'height' | 'aspect'>): string[] {
  const out: string[] = [];
  if (p.duration_s != null) out.push(`${timecode(p.duration_s)} long`);
  out.push(p.fps ? `${+p.fps.toFixed(3)} fps` : 'fps not given by ffprobe (one-frame steps assume 30)');
  if (p.width && p.height) out.push(`${p.width}×${p.height}`);
  if (p.aspect) out.push(`aspect ${p.aspect}`);
  return out;
}

// The waveform as one SVG path of vertical bars, mirrored around the middle line. Drawn from the peaks the server computed
// once; nothing is decoded in the browser.
export function waveformPath(values: number[], width: number, height: number): string {
  if (!values.length) return '';
  const mid = height / 2;
  const step = width / values.length;
  return values.map((v, i) => {
    const x = +(i * step + step / 2).toFixed(2);
    const h = Math.max(0.5, (Math.min(100, Math.max(0, v)) / 100) * mid);
    return `M${x} ${+(mid - h).toFixed(2)}V${+(mid + h).toFixed(2)}`;
  }).join('');
}

export function sheetRange(s: Pick<Sheet, 'start_s' | 'end_s'>): string {
  return `${timecode(s.start_s)} – ${timecode(s.end_s)}`;
}

// The page's buttons, each with "· Free" (they run ffmpeg on this computer; no paid call).
export const REFERENCE_BUTTONS = {
  video: 'Add the reference video · Free', replace: 'Replace the reference video · Free', audio: 'Extract the audio · Free',
  sheets: 'Make contact sheets · Free', sheetsAgain: 'Make the contact sheets again · Free', cuts: 'Find the shot cuts · Free',
  cutsAgain: 'Find the shot cuts again · Free', transcript: 'Save the transcript · Free',
} as const;
