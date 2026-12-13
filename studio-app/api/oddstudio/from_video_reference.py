"""M4c of docs/production-dashboard-plan.md: the Reference pack. TEST ONLY and private. Free: ffmpeg and ffprobe on this
computer; no AI call, no network, no download.

  GET  /api/from-video/projects/{id}/reference                     the pack: video read-out, audio, peaks, sheets, cuts, transcript
  PUT  /api/from-video/projects/{id}/reference/video?name=         the reference video as the body (MP4, MOV, WebM); a new one
                                                                   keeps the old file (files_history) and clears what came from it
  POST /api/from-video/projects/{id}/reference/audio               extract the audio (ffmpeg) and compute the waveform peaks once
  POST /api/from-video/projects/{id}/reference/contact-sheets      numbered sheets, one frame per second (analysis only)
  POST /api/from-video/projects/{id}/reference/cuts                the automatic shot-cut list (ffmpeg scene detection; analysis only)
  PUT  /api/from-video/projects/{id}/reference/transcript          {text}: stored word for word, the old one kept in history
  GET  /api/from-video/projects/{id}/reference/transcript/history  every transcript, newest first

Every file is stored under private/from-video/{id}/reference/. No route can use the reference video, its audio, a frame or a
contact sheet as a production asset or a generation reference: `refuse_reference_file` is called by the one function every
production upload is stored through (from_video_routes._store), and refuses any file whose sha256 is one of this pack's files,
and any destination under private/; the references zip refuses keys under private/. Limit: a picture the owner makes by hand
from the video (a screenshot) has new bytes and cannot be recognised.
"""
from __future__ import annotations

import array
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import from_video_routes as R
from .auth import current_user
from .config import get_settings
from .db import get_db, new_session
from .models import FromVideoContactSheet, FromVideoReference, now
from .storage import sha256_file, storage

router = APIRouter(prefix="/api/from-video", dependencies=[Depends(current_user)])

PRIVATE = "private/"
LABEL = "Test only, private"
SHEET_LABEL = "Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok"
CUTS_LABEL = "Analysis only: automatic scene detection with ffmpeg. It can miss a cut or find one that is not there."
MAX_VIDEO = 500 * 1024 * 1024
PEAKS_PER_SECOND = 50
SHEET_COLS, SHEET_ROWS = 4, 4                          # 16 frames per sheet, one per second: a sheet covers 16 s
CUT_THRESHOLD = 0.3
MAX_TRANSCRIPT = 200_000
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def folder(pid: int) -> str:
    return f"{PRIVATE}from-video/{pid}/reference"


# ---------------------------------------------------------------- the guard (used by every production upload)
def is_private_key(key: str | None) -> bool:
    return bool(key) and str(key).startswith(PRIVATE)


def pack_hashes(db: Session) -> set[str]:
    """The sha256 of every file of every reference pack: videos and audio (current and replaced) and contact sheets."""
    out: set[str] = set()
    for ref in db.query(FromVideoReference).all():
        for f in [ref.video, ref.audio, *(ref.files_history or [])]:
            if f and f.get("sha256"):
                out.add(f["sha256"])
    for sheet in db.query(FromVideoContactSheet).all():
        if (sheet.file or {}).get("sha256"):
            out.add(sheet.file["sha256"])
    return out


def refuse_reference_file(path: Path, dest_folder: str) -> None:
    """Refuse (409) a production upload that is a reference-pack file, or that would be stored under private/."""
    if is_private_key(dest_folder):
        raise HTTPException(409, "That place is for the private reference pack only.")
    digest = sha256_file(path)
    with new_session() as db:
        hit = digest in pack_hashes(db)
    if hit:
        raise HTTPException(409, "That file is from the reference pack (test only, private): the reference video, its audio "
                                 "or a contact sheet. It can never be a shot picture or clip, a character, set or angle "
                                 "picture, a voice or an export file. Use your own picture, clip or recording.")


# ---------------------------------------------------------------- ffmpeg
def _tool(name: str) -> str:
    s = get_settings()
    path = (s.ffmpeg if name == "ffmpeg" else s.ffprobe) or shutil.which(name) or ""
    if not path:
        raise HTTPException(503, f"{name} is not on this computer, so the reference video cannot be read. Nothing was changed.")
    return path


def _run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


def read_out(path: Path) -> dict:
    """Duration, fps (when ffprobe gives it), size and whether there is sound."""
    r = _run([_tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)], 120)
    if r.returncode != 0:
        raise HTTPException(400, "That video could not be read. Export it again as MP4 and try once more.")
    info = json.loads(r.stdout or b"{}")
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise HTTPException(400, "That file has no picture track. Choose the reference video itself.")
    fps = None
    for k in ("avg_frame_rate", "r_frame_rate"):
        num, _, den = str(video.get(k) or "").partition("/")
        try:
            if float(num) > 0 and float(den or 1) > 0:
                fps = round(float(num) / float(den or 1), 3)
                break
        except ValueError:
            continue
    try:
        duration = float(info.get("format", {}).get("duration") or video.get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {"duration_s": duration, "fps": fps, "width": int(video.get("width") or 0) or None,
            "height": int(video.get("height") or 0) or None,
            "has_audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


def peaks_of(audio: Path) -> dict:
    """The waveform: the loudest sample in each 1/50 s, 0 to 100. Computed once, locally, from the extracted audio."""
    rate = 8000
    r = _run([_tool("ffmpeg"), "-nostdin", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"])
    if r.returncode != 0:
        raise HTTPException(500, "The waveform could not be computed from the audio.")
    samples = array.array("h")
    samples.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    step = rate // PEAKS_PER_SECOND
    values = []
    for i in range(0, len(samples), step):
        chunk = samples[i:i + step]
        values.append(round(100 * max((abs(x) for x in chunk), default=0) / 32768))
    return {"per_second": PEAKS_PER_SECOND, "values": values}


def scene_cuts(video: Path) -> list[float]:
    r = _run([_tool("ffmpeg"), "-nostdin", "-v", "info", "-i", str(video), "-an", "-vf",
              f"select='gt(scene,{CUT_THRESHOLD})',showinfo", "-f", "null", "-"])
    if r.returncode != 0:
        raise HTTPException(500, "The shot-cut list could not be made from this video.")
    return sorted({round(float(m), 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr.decode("utf-8", "replace"))})


# ---------------------------------------------------------------- helpers
def _project(db: Session, pid: int):
    return R._project(db, pid)


def _ref(db: Session, pid: int, need_video: bool = False) -> FromVideoReference | None:
    ref = db.query(FromVideoReference).filter_by(project_id=pid).one_or_none()
    if need_video and (ref is None or not ref.video):
        raise HTTPException(409, "Add the reference video first.")
    return ref


def _local(ref_file: dict, td: str, name: str) -> Path:
    st = storage()
    p = st.local_path(ref_file["key"])
    if p is None or not p.exists():
        p = st.get_to_file(ref_file["key"], Path(td) / name)
    return p


def _private_store(tmp: Path, pid: int, stem: str, ext: str, name: str, existing: list) -> dict:
    return R._store(tmp, folder(pid), stem, ext, name, existing, allow_private=True)


def clock(s: float) -> str:
    m = int(s // 60)
    return f"{m}:{s - 60 * m:04.1f}"


def scenes(times: list[float], duration: float | None) -> list[dict]:
    """The shots between cuts: [{n, start, end, length}], the last one ending at the video's end."""
    edges = [0.0, *[t for t in times if t > 0 and (duration is None or t < duration)]]
    ends = [*edges[1:], duration if duration is not None else edges[-1]]
    return [{"n": i + 1, "start": a, "end": b, "length": round(b - a, 3)} for i, (a, b) in enumerate(zip(edges, ends)) if b > a]


def cuts_text(ref: FromVideoReference) -> str:
    """The text the Copy button copies: plain, numbered, with the analysis-only warning on top."""
    c = ref.cuts or {}
    name = (ref.video or {}).get("name", "reference video")
    lines = [f"Shot-cut list (analysis only: automatic scene detection with ffmpeg, threshold {c.get('threshold', CUT_THRESHOLD)}; "
             "it can miss a cut or find one that is not there)",
             f"Reference video: {name}, {clock(ref.duration_s or 0)} long"]
    for sc in scenes(c.get("times") or [], ref.duration_s):
        lines.append(f"{sc['n']}. {clock(sc['start'])} – {clock(sc['end'])} ({sc['length']:.1f} s)")
    return "\n".join(lines)


def aspect(w: int | None, h: int | None) -> str:
    if not w or not h:
        return ""
    g = math.gcd(w, h)
    return f"{w // g}:{h // g}"


def ref_out(db: Session, pid: int) -> dict:
    ref = _ref(db, pid)
    base = {"label": LABEL, "sheet_label": SHEET_LABEL, "cuts_label": CUTS_LABEL}
    if ref is None:
        return {**base, "video": None, "audio": None, "sheets": [], "cuts": None, "peaks": None,
                "transcript": {"text": "", "at": None, "source": "", "versions": 0}}
    sheets = (db.query(FromVideoContactSheet).filter_by(reference_id=ref.id, archived_at=None)
              .order_by(FromVideoContactSheet.number).all())
    return {**base,
            "video": R._file_out(ref.video), "duration_s": ref.duration_s, "fps": ref.fps, "width": ref.width, "height": ref.height,
            "aspect": aspect(ref.width, ref.height), "audio": R._file_out(ref.audio), "peaks": ref.peaks,
            "sheets": [{"id": x.id, "number": x.number, "start_s": x.start_s, "end_s": x.end_s, "file": R._file_out(x.file)}
                       for x in sheets],
            "cuts": {**(ref.cuts or {}), "scenes": scenes((ref.cuts or {}).get("times") or [], ref.duration_s),
                     "text": cuts_text(ref)} if ref.cuts else None,
            "transcript": {"text": ref.transcript or "", "at": (ref.transcript_history or [{}])[-1].get("at"),
                           "source": ref.transcript_source or "", "versions": len(ref.transcript_history or [])},
            "replaced": len(ref.files_history or [])}


# ---------------------------------------------------------------- routes
@router.get("/projects/{pid}/reference")
def get_reference(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    return ref_out(db, pid)


@router.put("/projects/{pid}/reference/video")
async def put_video(pid: int, request: Request, name: str = "", db: Session = Depends(get_db)):
    """The private reference video. A new one keeps the old file stored and clears the audio, waveform, sheets and cuts
    that came from the old one (the sheets are archived, never deleted). The transcript stays."""
    _project(db, pid)
    tmp = await R._body_to_file(request, MAX_VIDEO, "reference video")
    try:
        k = R._kind_of(tmp)
        if k is None or k[0] != "clip":
            raise HTTPException(400, "That file is not an MP4, MOV or WebM video. Choose the reference video itself.")
        info = read_out(tmp)
        ref = _ref(db, pid)
        if ref is None:
            ref = FromVideoReference(project_id=pid, transcript="", transcript_source="", transcript_history=[], files_history=[])
            db.add(ref)
            db.flush()
        stored = _private_store(tmp, pid, "video", k[1], name, [*(ref.files_history or []), ref.video])
    finally:
        tmp.unlink(missing_ok=True)
    old = [f for f in (ref.video, ref.audio) if f]
    if old:
        ref.files_history = [*(ref.files_history or []), *[{**f, "replaced_at": now().isoformat()} for f in old]]
    for sheet in db.query(FromVideoContactSheet).filter_by(reference_id=ref.id, archived_at=None).all():
        sheet.archived_at = now()
    ref.video, ref.audio, ref.peaks, ref.cuts = stored, None, None, None
    ref.duration_s, ref.fps, ref.width, ref.height = info["duration_s"], info["fps"], info["width"], info["height"]
    ref.updated_at = now()
    db.commit()
    return ref_out(db, pid)


@router.post("/projects/{pid}/reference/audio")
def extract_audio(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    ref = _ref(db, pid, need_video=True)
    with tempfile.TemporaryDirectory() as td:
        src = _local(ref.video, td, "video")
        if not read_out(src)["has_audio"]:
            raise HTTPException(409, "This reference video has no sound, so there is no audio to extract.")
        out = Path(td) / "audio.m4a"
        r = _run([_tool("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "44100",
                  "-c:a", "aac", "-b:a", "128k", str(out)])
        if r.returncode != 0 or not out.exists():
            raise HTTPException(500, "The audio could not be extracted from this video.")
        peaks = peaks_of(out)
        old = [f for f in [ref.audio] if f]
        stored = _private_store(out, pid, "audio", "m4a", f"{Path(ref.video.get('name') or 'reference').stem}-audio.m4a",
                                [*(ref.files_history or []), *old])
    if old:
        ref.files_history = [*(ref.files_history or []), *[{**f, "replaced_at": now().isoformat()} for f in old]]
    ref.audio, ref.peaks = stored, peaks
    ref.updated_at = now()
    db.commit()
    return ref_out(db, pid)


@router.post("/projects/{pid}/reference/contact-sheets")
def make_sheets(pid: int, db: Session = Depends(get_db)):
    """Numbered sheets of 16 frames, one per second (left to right, top to bottom), each with its time range. Making them
    again archives the earlier sheets (kept, never deleted)."""
    _project(db, pid)
    ref = _ref(db, pid, need_video=True)
    per = SHEET_COLS * SHEET_ROWS
    with tempfile.TemporaryDirectory() as td:
        src = _local(ref.video, td, "video")
        vf = "fps=1,scale=360:-2"
        if FONT.exists():
            vf += (f",drawtext=fontfile={FONT}:text='%{{pts\\:hms}}':x=6:y=6:fontsize=18:fontcolor=white"
                   ":box=1:boxcolor=black@0.6:boxborderw=3")
        vf += f",tile={SHEET_COLS}x{SHEET_ROWS}:padding=4:margin=4:color=white"
        r = _run([_tool("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(src), "-an", "-vf", vf, "-q:v", "4",
                  str(Path(td) / "sheet-%03d.jpg")])
        files = sorted(Path(td).glob("sheet-*.jpg"))
        if r.returncode != 0 or not files:
            raise HTTPException(500, "The contact sheets could not be made from this video.")
        olds = db.query(FromVideoContactSheet).filter_by(reference_id=ref.id).all()
        for sheet in olds:
            sheet.archived_at = sheet.archived_at or now()
        existing = [s.file for s in olds]
        duration = ref.duration_s or len(files) * per
        for i, f in enumerate(files, 1):
            stored = _private_store(f, pid, f"sheet-{i:03d}", "jpg", f"contact-sheet-{i:02d}.jpg", existing)
            existing.append(stored)
            db.add(FromVideoContactSheet(reference_id=ref.id, number=i, start_s=float((i - 1) * per),
                                         end_s=float(min(i * per, duration)), file=stored))
    ref.updated_at = now()
    db.commit()
    return ref_out(db, pid)


@router.post("/projects/{pid}/reference/cuts")
def make_cuts(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    ref = _ref(db, pid, need_video=True)
    with tempfile.TemporaryDirectory() as td:
        times = scene_cuts(_local(ref.video, td, "video"))
    ref.cuts = {"threshold": CUT_THRESHOLD, "times": times, "made_at": now().isoformat()}
    ref.updated_at = now()
    db.commit()
    return ref_out(db, pid)


class TranscriptIn(BaseModel):
    text: str


@router.put("/projects/{pid}/reference/transcript")
def put_transcript(pid: int, body: TranscriptIn, db: Session = Depends(get_db)):
    """Stored word for word (no trimming, no edits). Every saved transcript is kept in the history (the newest is the one in
    use); an unchanged one adds none."""
    _project(db, pid)
    if len(body.text) > MAX_TRANSCRIPT:
        raise HTTPException(413, f"That transcript is over {MAX_TRANSCRIPT:,} characters. Paste a shorter one.")
    ref = _ref(db, pid)
    if ref is None:
        ref = FromVideoReference(project_id=pid, transcript="", transcript_source="", transcript_history=[], files_history=[])
        db.add(ref)
    if (ref.transcript or "") != body.text:
        ref.transcript, ref.transcript_source = body.text, "pasted"
        ref.transcript_history = [*(ref.transcript_history or []), {"text": body.text, "source": "pasted", "at": now().isoformat()}]
        ref.updated_at = now()
    db.commit()
    return ref_out(db, pid)


@router.get("/projects/{pid}/reference/transcript/history")
def transcript_history(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    ref = _ref(db, pid)
    if ref is None:
        return []
    return list(reversed(ref.transcript_history or []))
