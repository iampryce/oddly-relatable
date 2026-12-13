// M10a (docs/production-dashboard-plan.md): "Build full video · Free". Pure helpers, tested in assemble.test.ts. The button's
// words and the missing lines come from the server (the same words as its 409), never guessed here.
import type {FileInfo} from './fromVideo.ts';
import type {VoiceTrack} from './frames.ts';

export type Piece = {shot: number; snapshot_id: number; clip_upload_id: number; clip_sha256: string; clip_name: string;
  length_s: number; used_s: number; clip_seconds: number};
export type Build = {id: number; number: number; status: 'queued' | 'building' | 'done' | 'failed'; error: string; file: FileInfo;
  sha256: string; duration_s: number | null; pieces: Piece[]; audio: {name: string; sha256: string; seconds: number | null} | null;
  created_by: string; created_at: string | null; finished_at: string | null};
export type Assembly = {ready: boolean; button: string; lines: string[]; seconds: number | null; running: boolean; builds: Build[];
  voice: VoiceTrack; note: string; shots: {number: number; length: number | null; snapshot_id: number | null; problem: string}[]};

// The one main button: enabled only when every shot has an approved clip and a length, and no build is running.
export function buildButton(a: Pick<Assembly, 'ready' | 'button' | 'running'>, busy = false): {label: string; enabled: boolean} {
  if (busy) return {label: 'Queuing…', enabled: false};
  if (a.running) return {label: 'Building… (free, on this computer)', enabled: false};
  return {label: a.button, enabled: a.ready};
}

// One plain status per build.
export function buildStatus(b: Pick<Build, 'status' | 'error' | 'duration_s' | 'audio'>): {text: string; tone: 'good' | 'warn' | 'bad' | 'busy'} {
  if (b.status === 'queued') return {text: 'Waiting for the worker', tone: 'busy'};
  if (b.status === 'building') return {text: 'Building (ffmpeg on this computer)', tone: 'busy'};
  if (b.status === 'failed') return {text: `Failed: ${b.error || 'no reason given'}`, tone: 'bad'};
  const len = b.duration_s != null ? `${b.duration_s.toFixed(1)} s` : '';
  return {text: `Done · ${len}${b.audio ? ` · voice track ${b.audio.name}` : " · the clips' own sound"}`, tone: 'good'};
}

// "Shot 01: 2.0 s of clip 1 (sha256 3f2a…)": what each piece is made from.
export function pieceText(p: Piece): string {
  return `Shot ${String(p.shot).padStart(2, '0')}: first ${p.used_s.toFixed(2)} s of ${p.clip_name || 'the approved clip'} (${p.clip_seconds.toFixed(1)} s), snapshot ${p.snapshot_id}, sha256 ${p.clip_sha256.slice(0, 12)}…`;
}
