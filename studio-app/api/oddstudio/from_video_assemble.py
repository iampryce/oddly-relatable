"""M10a of docs/production-dashboard-plan.md: "Build full video · Free". One 9:16 MP4 made in the worker with ffmpeg on
this computer (the same job pattern as explainer_export): no paid call, no network, no download.

- Input: for each active shot in shot order, the clip of its newest production snapshot (M4b): never a clip that was not
  approved. Each clip is trimmed to its shot's length from the timing list (end_s - start_s, else seconds): the start is
  kept and the end is cut. A clip SHORTER than its length stops the build before it starts, naming the shot (owner's
  answer, 2026-12-13: never hold the last frame, never stretch).
- The pieces are joined with hard cuts into H.264, 1080x1920, 30 fps, AAC. A clip that is not 9:16 is scaled to fit and
  padded with black, never stretched or cropped.
- Sound: without the voice track, each clip's own sound is kept (silence for a clip with none). With the project's voice
  track (M4d), the track REPLACES the clips' sound (owner's answer, 2026-12-13): laid from 0:00, cut at the video's end
  when longer, followed by silence when shorter; never looped or time-stretched.
- The result is a NEW file (from-video/{pid}/assembled/full-vN.mp4, never overwritten) with its provenance row
  (from_video_assemblies). Building changes nothing in the shots, snapshots, frames or uploads, and approves nothing.

  GET    /api/from-video/projects/{id}/assembly      what is missing (one line per shot), the button, the builds, the track
  POST   /api/from-video/projects/{id}/assemble      {voice_track: bool}: queue one build (409 with the reason when not ready)
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import from_video_routes as R
from .auth import current_user
from .config import get_settings
from .db import get_db
from .models import FromVideoAssembly, FromVideoProject, FromVideoShot, FromVideoSnapshot, FromVideoUpload, Job, now
from .storage import sha256_file, storage

router = APIRouter(prefix="/api/from-video", dependencies=[Depends(current_user)])

W, H, FPS = 1080, 1920, 30
TOLERANCE_S = 0.02                    # under one frame at 30 fps: a 2.0 s clip is long enough for a 2.0 s shot
BUTTON = "Build full video · Free"


# ---------------------------------------------------------------- ffmpeg helpers
def _tool(name: str) -> str:
    s = get_settings()
    path = (s.ffmpeg if name == "ffmpeg" else s.ffprobe) or shutil.which(name) or ""
    if not path:
        raise HTTPException(503, f"{name} is not on this computer, so the full video cannot be built. Nothing was changed.")
    return path


def probe(path: Path) -> dict:
    r = subprocess.run([_tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise HTTPException(400, "That file could not be read. Export it again and try once more.")
    return json.loads(r.stdout or b"{}")


def probe_seconds(path: Path, stream: str | None = None) -> float | None:
    """The length of the first video ('v') or audio ('a') stream, else of the file."""
    info = probe(path)
    want = {"v": "video", "a": "audio"}.get(stream or "")
    for st in info.get("streams", []):
        if want and st.get("codec_type") == want and st.get("duration") not in (None, "N/A"):
            return round(float(st["duration"]), 3)
    d = (info.get("format") or {}).get("duration")
    return round(float(d), 3) if d not in (None, "N/A") else None


def has_audio(path: Path) -> bool:
    return any(st.get("codec_type") == "audio" for st in probe(path).get("streams", []))


def shot_length(s: FromVideoShot) -> float | None:
    if s.start_s is not None and s.end_s is not None and s.end_s > s.start_s:
        return round(s.end_s - s.start_s, 3)
    return round(s.seconds, 3) if s.seconds and s.seconds > 0 else None


def _local(key: str, dest: Path) -> Path:
    st = storage()
    p = st.local_path(key) if hasattr(st, "local_path") else None
    if p is not None and p.exists():
        return p
    return st.get_to_file(key, dest)


# ---------------------------------------------------------------- readiness (the button's words and the route's 409)
def _numbers(ns: list[int]) -> str:
    xs = [f"{n:02d}" for n in ns]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _newest_snapshot(db: Session, s: FromVideoShot) -> FromVideoSnapshot | None:
    return db.query(FromVideoSnapshot).filter_by(shot_id=s.id).order_by(FromVideoSnapshot.id.desc()).first()


def plan(db: Session, p: FromVideoProject) -> dict:
    """For each active shot in order: its length and its approved clip (from its newest snapshot), or what is missing."""
    shots = (db.query(FromVideoShot).filter_by(project_id=p.id, archived_at=None).order_by(FromVideoShot.number).all())
    rows, lines, no_clip, no_len = [], [], [], []
    for s in shots:
        length = shot_length(s)
        snap = _newest_snapshot(db, s) if s.status == "approved" else None
        clip = db.get(FromVideoUpload, snap.clip_upload_id) if snap is not None else None
        row = {"number": s.number, "length": length, "snapshot_id": snap.id if snap else None,
               "clip_upload_id": clip.id if clip else None, "clip": (clip.file or {}) if clip else None, "problem": ""}
        if clip is None:
            no_clip.append(s.number)
            row["problem"] = ("not approved yet" if s.clip else "no clip") if s.status != "approved" else \
                "approved before snapshots: press Redo, then Approve again"
            lines.append(f"Shot {s.number:02d}: {row['problem']}")
        if length is None:
            no_len.append(s.number)
            lines.append(f"Shot {s.number:02d}: no length in the timing list")
            row["problem"] = (row["problem"] + "; " if row["problem"] else "") + "no length in the timing list"
        rows.append(row)
    parts = []
    if not shots:
        parts.append("paste the shot list first")
    if no_clip:
        parts.append(f"shot{'s' if len(no_clip) > 1 else ''} {_numbers(no_clip)} {'have' if len(no_clip) > 1 else 'has'} "
                     "no approved clip")
    if no_len:
        parts.append(f"shot{'s' if len(no_len) > 1 else ''} {_numbers(no_len)} {'have' if len(no_len) > 1 else 'has'} "
                     "no length")
    button = BUTTON if not parts else f"Build full video ({'; '.join(parts)})"
    return {"shots": rows, "lines": lines, "ready": not parts, "button": button,
            "seconds": round(sum(r["length"] or 0 for r in rows), 3) if not parts else None}


def check_clip_lengths(pl: dict, work: Path) -> list[dict]:
    """Probe every approved clip; a clip shorter than its shot's length stops the build (owner's answer: never hold the last
    frame). Returns the pieces with the clip's own length."""
    pieces = []
    for r in pl["shots"]:
        src = _local(r["clip"]["key"], work / f"clip-{r['number']:02d}{Path(r['clip']['key']).suffix}")
        own = probe_seconds(src, "v")
        if own is None or own + TOLERANCE_S < r["length"]:
            raise HTTPException(409, f"Shot {r['number']:02d}'s clip is {own if own is not None else 0:.1f} s, its length is "
                                     f"{r['length']:.1f} s. A clip is never stretched or held: make a longer clip, or change the "
                                     "length in the timing list. Nothing was built.")
        pieces.append({**r, "path": str(src), "clip_seconds": own})
    return pieces


def _track_problem(track: dict | None) -> str:
    from . import from_video_reference as RF
    if not track or not track.get("key"):
        return "This project has no voice track. Add it under Build full video, or build without it."
    if RF.is_private_key(track["key"]):
        return "That track is from the reference pack (test only, private). It can never be laid over a video."
    from .db import new_session
    with new_session() as db:
        if track.get("sha256") in RF.pack_hashes(db):
            return "That track is from the reference pack (test only, private). It can never be laid over a video."
    return ""


# ---------------------------------------------------------------- routes
def assembly_out(a: FromVideoAssembly, db: Session) -> dict:
    job = db.get(Job, a.job_id) if a.job_id else None
    status = a.status
    if job is not None and a.status in ("queued", "building"):
        status = {"queued": "queued", "running": "building", "failed": "failed"}.get(job.status, a.status)
    return {"id": a.id, "number": a.number, "status": status, "error": a.error or (job.error if job and job.status == "failed" else ""),
            "file": R._file_out(a.file), "sha256": (a.file or {}).get("sha256", ""), "duration_s": a.duration_s,
            "pieces": a.pieces or [], "audio": a.audio, "created_by": a.created_by,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "finished_at": a.finished_at.isoformat() if a.finished_at else None}


@router.get("/projects/{pid}/assembly")
def get_assembly(pid: int, db: Session = Depends(get_db)):
    from . import from_video_frames as FR
    p = R._project(db, pid)
    pl = plan(db, p)
    builds = db.query(FromVideoAssembly).filter_by(project_id=pid).order_by(FromVideoAssembly.id.desc()).all()
    out = [assembly_out(a, db) for a in builds]
    return {"ready": pl["ready"], "button": pl["button"], "lines": pl["lines"], "seconds": pl["seconds"],
            "shots": [{k: v for k, v in r.items() if k != "clip"} for r in pl["shots"]],
            "running": any(b["status"] in ("queued", "building") for b in out), "builds": out, "voice": FR.voice_out(p),
            "note": "Hard cuts, 1080×1920, 30 fps. With the voice track, the track replaces the clips' own sound. "
                    "A clip shorter than its shot stops the build."}


class AssembleIn(BaseModel):
    voice_track: bool = False


@router.post("/projects/{pid}/assemble")
def assemble(pid: int, body: AssembleIn, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Queue one build. Refused (409) with the button's words when a shot has no approved clip or no length, when a clip is
    shorter than its shot, when a build is already running, or when the chosen track is not allowed. Changes nothing else."""
    from .queue import enqueue
    p = R._project(db, pid)
    pl = plan(db, p)
    if not pl["ready"]:
        raise HTTPException(409, pl["button"] + ". " + " ".join(f"{x}." for x in pl["lines"]))
    running = [a for a in db.query(FromVideoAssembly).filter_by(project_id=pid).all()
               if assembly_out(a, db)["status"] in ("queued", "building")]
    if running:
        raise HTTPException(409, f"Build {running[0].number} is still running. Wait for it to finish.")
    work = Path(get_settings().work_dir) / "from-video-assemble" / f"check-{pid}"
    work.mkdir(parents=True, exist_ok=True)
    check_clip_lengths(pl, work)
    track = None
    if body.voice_track:
        problem = _track_problem(p.voice_track)
        if problem:
            raise HTTPException(409, problem)
        track = dict(p.voice_track)
    n = 1 + max([a.number for a in db.query(FromVideoAssembly).filter_by(project_id=pid).all()] or [0])
    a = FromVideoAssembly(project_id=pid, number=n, status="queued", error="", pieces=[], created_by=user,
                          audio=({"key": track["key"], "name": track.get("name", ""), "sha256": track.get("sha256", ""),
                                  "seconds": track.get("seconds")} if track else None))
    db.add(a)
    db.commit()
    job = enqueue(db, "from_video_assemble", payload={"project_id": pid, "assembly_id": a.id})
    a.job_id = job.id
    db.commit()
    return get_assembly(pid, db)


# ---------------------------------------------------------------- the worker job
def build_command(pieces: list[dict], out: Path, track: Path | None) -> tuple[list[str], float]:
    """One ffmpeg run: each clip trimmed to its length (start kept, end cut; whole frames at 30 fps), scaled to fit 1080x1920
    and padded with black, then joined with hard cuts. Sound: the track (replacing the clips' sound) or each clip's own."""
    args = [_tool("ffmpeg"), "-nostdin", "-v", "error", "-y"]
    chains, labels, total = [], [], 0.0
    idx = 0
    audio_inputs = {}
    for i, pc in enumerate(pieces):
        args += ["-i", pc["path"]]
        pc["_v"] = idx
        idx += 1
    if track is None:
        for i, pc in enumerate(pieces):
            if not has_audio(Path(pc["path"])):
                args += ["-f", "lavfi", "-t", f"{pc['length'] + 1:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
                audio_inputs[i] = f"{idx}:a"
                idx += 1
            else:
                audio_inputs[i] = f"{pc['_v']}:a"
    else:
        args += ["-i", str(track)]
        track_idx = idx
        idx += 1
    for i, pc in enumerate(pieces):
        frames = max(1, round(pc["length"] * FPS))
        secs = frames / FPS
        pc["used_seconds"] = round(secs, 3)
        total += secs
        chains.append(f"[{pc['_v']}:v]setpts=PTS-STARTPTS,fps={FPS},trim=end_frame={frames},setpts=PTS-STARTPTS,"
                      f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,"
                      f"setsar=1,format=yuv420p[v{i}]")
        if track is None:
            chains.append(f"[{audio_inputs[i]}]aresample=48000,aformat=channel_layouts=stereo,atrim=duration={secs:.6f},"
                          f"asetpts=PTS-STARTPTS,apad=whole_dur={secs:.6f},atrim=duration={secs:.6f}[a{i}]")
            labels.append(f"[v{i}][a{i}]")
        else:
            labels.append(f"[v{i}]")
    n = len(pieces)
    if track is None:
        chains.append("".join(labels) + f"concat=n={n}:v=1:a=1[v][a]")
    else:
        chains.append("".join(labels) + f"concat=n={n}:v=1:a=0[v]")
        chains.append(f"[{track_idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,"
                      f"apad=whole_dur={total:.6f},atrim=duration={total:.6f}[a]")
    args += ["-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
             "-movflags", "+faststart", str(out)]
    return args, round(total, 3)


def _new_key(a: FromVideoAssembly) -> str:
    """A key no earlier file has: full-vN.mp4 (N = the build number), bumped while a local file already has it. Where the
    store cannot be checked (S3), the build's own id is added, so an old file is never overwritten."""
    st = storage()
    v = a.number
    while True:
        key = f"from-video/{a.project_id}/assembled/full-v{v}.mp4"
        try:
            local = st.local_path(key)
        except ValueError:
            local = None
        if local is None:
            return f"from-video/{a.project_id}/assembled/full-v{a.number}-b{a.id}.mp4"
        if not local.exists():
            return key
        v += 1


def run_build(ctx) -> dict:
    db = ctx.db
    a = db.get(FromVideoAssembly, int(ctx.job.payload["assembly_id"]))
    if a is None:
        raise RuntimeError("the build record no longer exists")
    try:
        p = db.get(FromVideoProject, a.project_id)
        a.status = "building"
        db.commit()
        pl = plan(db, p)
        if not pl["ready"]:
            raise RuntimeError(pl["button"] + ". " + " ".join(pl["lines"]))
        work = ctx.folder("from-video-assemble", f"job{ctx.job.id}")
        try:
            pieces = check_clip_lengths(pl, work)
        except HTTPException as e:
            raise RuntimeError(e.detail) from None
        track = None
        if a.audio:
            problem = _track_problem(a.audio)
            if problem:
                raise RuntimeError(problem)
            track = _local(a.audio["key"], work / ("track" + Path(a.audio["key"]).suffix))
        out = work / "full.mp4"
        args, total = build_command(pieces, out, track)
        ctx.log(f"Build full video: {len(pieces)} shots, {total:.2f} s, {'voice track' if track else 'the clips own sound'}")
        r = subprocess.run(args, capture_output=True, timeout=3600, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg could not build the video: " + (r.stderr or b"").decode("utf-8", "replace")[-600:])
        key = _new_key(a)
        storage().put_file(key, out, "video/mp4")
        a.file = {"key": key, "name": f"full-video-{a.number}.mp4", "size": out.stat().st_size, "sha256": sha256_file(out),
                  "type": "video/mp4", "added_at": now().isoformat()}
        a.duration_s = probe_seconds(out)
        a.pieces = [{"shot": pc["number"], "snapshot_id": pc["snapshot_id"], "clip_upload_id": pc["clip_upload_id"],
                     "clip_sha256": (pc["clip"] or {}).get("sha256", ""), "clip_name": (pc["clip"] or {}).get("name", ""),
                     "length_s": pc["length"], "used_s": pc["used_seconds"], "clip_seconds": pc["clip_seconds"]}
                    for pc in pieces]
        a.status, a.finished_at = "done", now()
        db.commit()
        return {"assembly_id": a.id, "key": key, "seconds": a.duration_s, "pieces": len(pieces), "voice_track": bool(track)}
    except Exception as e:  # recorded on the build too, so the page says why; the job records it as well
        db.rollback()
        a = db.get(FromVideoAssembly, int(ctx.job.payload["assembly_id"]))
        a.status, a.error, a.finished_at = "failed", str(e)[:2000], now()
        db.commit()
        raise


from .tasks import task  # noqa: E402  (registers the job kind)


@task
def from_video_assemble(ctx) -> dict:
    return run_build(ctx)
