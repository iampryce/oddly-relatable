"""The video engine: trims and reframes real footage to 9:16, syncs narration, captions, music and effects (FFmpeg)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import captions, emoji, media

W, H, FPS = 1080, 1920, 30
OUTRO = 2.0


@dataclass
class Scene:
    source: Path
    start: float
    end: float
    has_audio: bool
    focus: float = 0.5
    fit: str | None = None        # this clip's own framing; None follows the video
    transition: str = "cut"
    sfx: Path | None = None
    text: str = ""                # words shown over this clip
    sound: bool = False           # this clip's own sound at full level, not the quiet background level
    words: list | None = None     # what is said in it, timed from its start: captions for its own sound
    track: list | None = None     # [[seconds from its start, focus]]: the framing follows from shot to shot
    text_from: float = 0.0        # when `text` shows, in seconds from the clip's start; None to its end
    text_to: float | None = None
    text_style: dict | None = None
    lines: list | None = None     # the owner's own subtitle lines: {start, end, words, style}, timed from the clip's start
    reframe: list | None = None   # the approved shot-by-shot crop path: [(from, to, centre at from, centre at to)], seconds from the start

    @property
    def seconds(self) -> float:
        # the chosen window, and nothing else: narration never stretches or cuts a clip
        return round(round((self.end - self.start) * FPS) / FPS, 3)


def whole(width: int, height: int, source: str = "[0:v]", tag: str = "") -> str:
    """The whole picture over a blurred copy of itself."""
    small = f"{width // 4}:{height // 4}"
    return (f"{source}split[a{tag}][b{tag}];[a{tag}]scale={small}:force_original_aspect_ratio=increase,crop={small},"
            f"gblur=sigma=12,scale={width}:{height},eq=brightness=-0.08[bg{tag}];"
            f"[b{tag}]scale={width}:{height}:force_original_aspect_ratio=decrease[fg{tag}];"
            f"[bg{tag}][fg{tag}]overlay=(W-w)/2:(H-h)/2")


def filled(width: int, height: int, focus: float, track: list | None) -> str:
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:{position(focus, width, track)}:(ih-{height})/2")


def moving(width: int, height: int, path: list, at: float = 0.0) -> str:
    """The filled picture with a crop that follows `path`: straight lines between the planned positions, a jump only at a cut.
    The position is the centre of the crop as a share of the picture's width, so it does not depend on the picture's size."""
    def piece(a: float, b: float, x0: float, x1: float, last: bool) -> str:
        span = f"gte(t,{a - at:.3f})" + ("" if last else f"*lt(t,{b - at:.3f})")
        return f"{span}*({x0:.5f}+{x1 - x0:.5f}*(t-{a - at:.3f})/{max(b - a, 0.001):.3f})" if abs(x1 - x0) > 1e-5 else f"{span}*{x0:.5f}"
    where = "+".join(piece(a, b, x0, x1, i == len(path) - 1) for i, (a, b, x0, x1) in enumerate(path))
    return (f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:'max(0,min(iw-{width},({where})*iw-{width}/2))':(ih-{height})/2")


def video_filter(fit: str, focus: float, seconds: float, fade: bool, size: tuple[int, int] = (W, H),
                 track: list | None = None, reframe: list | None = None, at: float = 0.0) -> str:
    width, height = size
    crop = []
    for when, f in track or []:      # where the track wants the whole picture, a crop holds still
        crop.append([when, f if f >= 0 else (crop[-1][1] if crop else focus)])      # (not `at`: that is the shift of the plan below)
    if reframe:       # planned and approved shot by shot: the picture is always filled
        chain = moving(width, height, reframe, at)
    elif fit not in ("crop", "auto"):
        chain = whole(width, height)
    elif fit == "crop" or all(f >= 0 for _, f in track or []):
        chain = "[0:v]" + filled(width, height, focus, crop)
    else:       # automatic: the crop, with the whole picture laid over it for the shots that need it
        ends = [start for start, _ in track[1:]] + [seconds + 1]
        gaps = "+".join(f"between(t,{start:.3f},{end - 0.001:.3f})" for (start, f), end in zip(track, ends) if f < 0)
        chain = (f"[0:v]split[one][two];[one]{filled(width, height, focus, crop)}[cropped];"
                 f"{whole(width, height, '[two]', '2')}[all];[cropped][all]overlay=enable='{gaps}'")
    # tpad holds the frame for a picture, which has only one
    chain += f",setsar=1,fps={FPS},tpad=stop_mode=clone:stop_duration={seconds:.3f},trim=duration={seconds:.3f}"
    if fade:
        chain += f",fade=t=in:d=0.25,fade=t=out:st={max(seconds - 0.25, 0):.3f}:d=0.25"
    return chain + ",format=yuv420p[v]"


def position(focus: float, width: int, track: list | None) -> str:
    if not track:
        return f"(iw-{width})*{focus:.3f}"
    where = f"{track[0][1]:.3f}"
    for at, value in track[1:]:
        where = f"if(gte(t,{at:.3f}),{value:.3f},{where})"
    return f"'(iw-{width})*{where}'"


def render_scene(scene: Scene, dst: Path, fit: str, original_volume: float, size: tuple[int, int] = (W, H)) -> None:
    secs = scene.seconds
    args = ["-ss", f"{scene.start:.3f}", "-t", f"{scene.end - scene.start:.3f}", *media.SAFE, "-i", str(scene.source)]
    graph = [video_filter(fit, scene.focus, secs, scene.transition == "fade", size, scene.track, scene.reframe)]
    mix = []
    args += ["-f", "lavfi", "-t", f"{secs:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    graph.append("[1:a]anull[silence]")
    mix.append("[silence]")
    index = 2
    if scene.has_audio and original_volume > 0:
        graph.append(f"[0:a]aresample=48000,volume={original_volume:.3f}[orig]")
        mix.append("[orig]")
    if scene.sfx:
        args += [*media.SAFE, "-i", str(scene.sfx)]
        graph.append(f"[{index}:a]aresample=48000,volume=0.7[sfx]")
        mix.append("[sfx]")
    graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,aformat=channel_layouts=stereo[a]")
    media.ffmpeg(*args, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-t", f"{secs:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-ar", "48000", "-b:a", "192k", str(dst))


@dataclass
class Line:
    """One narration line, placed on the finished video."""
    audio: Path
    at: float
    words: list


def text_track(scenes: list[Scene], *, lines: list[Line] = (), page: tuple[int, int] = (W, H), band: int = 0,
               total: float, looks: dict | None = None, show_captions: bool = True, caption_words: int = 3,
               intro_text: str = "", outro_text: str = "", credit_text: str = "", hook: str = "",
               headline: dict | None = None, brand=None) -> str:
    """Every word drawn on the video, as one subtitle file. The final render, the dashboard's preview and the
    connector's previews all come through here. `total` is the whole video, end card included."""
    looks, rows = looks or {}, {}

    def styled(kind: str, own: dict | None, standard: str) -> tuple[str, dict]:
        chosen = captions.resolve(kind, looks, page[1], band, own)
        plain = captions.resolve("subtitles" if kind == "subtitles" else "overlay", looks, page[1], band)
        if chosen == plain:
            return standard, chosen
        row = captions.style_row("{}", chosen)
        rows.setdefault(row, f"Own{len(rows) + 1}")
        return rows[row], chosen

    out = []
    t = sum(s.seconds for s in scenes)
    at = 0.0
    for scene in scenes:
        if scene.text:
            start = min(max(scene.text_from, 0.0), scene.seconds)
            end = scene.seconds if scene.text_to is None else min(scene.text_to, scene.seconds)
            if end - start >= 0.01:
                name, _ = styled("overlay", scene.text_style, "Label")
                out.append(captions.event(at + start, at + end, name, captions.clean(scene.text)))
        if show_captions and scene.lines is not None:
            for n, line in enumerate(scene.lines):
                name, chosen = styled("subtitles", line.get("style"), "Caption")
                until = scene.lines[n + 1]["start"] if n + 1 < len(scene.lines) else scene.seconds
                out.append(captions.line_events(line, at, chosen, name, until))
        elif show_captions and scene.words:
            name, chosen = styled("subtitles", None, "Caption")
            out.append(captions.caption_events(scene.words, at, caption_words, chosen, name))
        at += scene.seconds
    for line in lines:
        if show_captions and line.words:
            name, chosen = styled("subtitles", None, "Caption")
            out.append(captions.caption_events(line.words, line.at, caption_words, chosen, name))
    brand_rows = []
    if brand:       # the kit's intro, outro text and call to action, each placed by its own x and y
        brand_rows, brand_events = brand.ass(page, t, total, outro_text)
        out.append(brand_events)
        if brand.intro_drawn():
            intro_text = ""
        if brand.outro_mode() != "inherit":
            outro_text = ""
    if intro_text:
        out.append(captions.event(0, min(2.5, t), "Title", captions.clean(intro_text)))
    if hook:          # the headline: at the top, from the first frame to the last unless the owner timed it
        headline = headline or {}
        start = min(max(headline.get("start") or 0.0, 0.0), total)
        end = total if headline.get("end") is None else min(headline["end"], total)
        if end - start >= 0.01:
            name, _ = styled("headline", headline.get("style"), "Label")
            out.append(captions.event(start, end, name, captions.clean(hook)))
    if outro_text:
        out.append(captions.event(t, total, "Outro", captions.clean(outro_text)))
    if credit_text:
        out.append(captions.event(0, total, "Credit", captions.clean(credit_text)))
    extra = [row.replace("{}", name, 1) for row, name in rows.items()]
    return captions.header(*page, looks=looks, band=band, extra=[*extra, *dict.fromkeys(brand_rows)]) + "".join(out)


def assemble(scenes: list[Scene], work: Path, *, lines: list[Line] = (), fit: str, original_volume: float, music: Path | None = None,
             music_volume: float = 0.18, show_captions: bool = True, caption_words: int = 3, intro_text: str = "",
             outro_text: str = "", credit_text: str = "", size: tuple[int, int] = (W, H), text_size: tuple[int, int] | None = None,
             looks: dict | None = None, hook: str = "", headline: dict | None = None, canvas: tuple[int, int] | None = None, progress=lambda pct, msg: None,
             brand=None, brand_files: dict | None = None) -> tuple[Path, float]:
    parts = []
    for i, scene in enumerate(scenes):
        progress(5 + int(65 * i / len(scenes)), f"Scene {i + 1} of {len(scenes)}")
        dst = work / f"scene{i:02d}.mp4"
        render_scene(scene, dst, scene.fit or fit, 1.0 if scene.sound else original_volume, size)
        parts.append(dst)
    card = brand.end(outro_text) if brand else ({"seconds": OUTRO, "color": "#0D1117"} if outro_text else None)
    if card:
        dst = work / "outro.mp4"
        media.ffmpeg("-f", "lavfi", "-i", f"color=c=0x{card['color'][1:]}:s={size[0]}x{size[1]}:r={FPS}:d={card['seconds']}", "-f", "lavfi", "-i",
                     "anullsrc=r=48000:cl=stereo", "-t", str(card["seconds"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "192k", str(dst))
        parts.append(dst)
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    media.ffmpeg("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4", cwd=work)
    total = media.probe(work / "joined.mp4")["duration"]

    # text is laid out for the full-size picture and scaled with it, so a small preview looks like the final video
    looks = looks or {}
    # `canvas`: a taller black screen with the picture in its middle. Text is then laid out on the whole screen.
    page = text_size or canvas or size
    band = (page[1] - round(size[1] * page[0] / size[0])) // 2 if canvas else 0
    text = text_track(scenes, lines=lines, page=page, band=band, total=total, looks=looks, show_captions=show_captions,
                      caption_words=caption_words, intro_text=intro_text, outro_text=outro_text, credit_text=credit_text,
                      hook=hook, headline=headline, brand=brand)
    text, emoji_on = emoji.layer(text, work)       # libass cannot draw colour emoji: they are laid over the video instead
    (work / "text.ass").write_text(text, encoding="utf-8")

    progress(75, "Mixing audio and burning captions")
    args = ["-i", "joined.mp4"]
    graph, speech = [], "[0:a]"
    for i, line in enumerate(lines, 1):
        args += [*media.SAFE, "-i", str(line.audio)]
        graph.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(line.at * 1000)}:all=1[l{i}]")
    if lines:
        labels = "".join(f"[l{i}]" for i in range(1, len(lines) + 1))
        graph.append(f"[0:a]{labels}amix=inputs={len(lines) + 1}:duration=first:normalize=0[speech]")
        speech = "[speech]"
    if music:
        args += ["-stream_loop", "-1", *media.SAFE, "-i", str(music)]
        graph += [f"{speech}asplit[main][key]", f"[{len(lines) + 1}:a]aresample=48000,volume={music_volume:.3f}[m]",
                  "[m][key]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=400[duck]",
                  "[main][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5,aresample=48000[a]"]
    else:
        graph.append(f"{speech}loudnorm=I=-14:TP=-1.5,aresample=48000[a]")
    audio = ";".join(graph)
    volume = looks.get("volume", 1.0)
    if volume != 1.0:       # after the loudness levelling, which would otherwise undo it
        audio = audio.removesuffix("[a]") + f",volume={volume:.2f},alimiter=limit=0.95[a]"
    if brand:       # the watermark and the end card's logo go on with the emoji, the same way
        emoji_on = [*emoji_on, *brand.overlays(brand_files or {}, work, canvas or size, sum(s.seconds for s in scenes), total, bool(card))]
    pictures, over = emoji.overlay_graph(emoji_on, args.count("-i"), "t", "v")
    media.ffmpeg(*args, *pictures, "-filter_complex", f"[0:v]{f'pad={canvas[0]}:{canvas[1]}:0:{(canvas[1] - size[1]) // 2}:black,' if canvas else ''}ass=text.ass:{captions.ASS}[t];{over};{audio}", "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart", "final.mp4", cwd=work)
    return work / "final.mp4", total


def thumbnail(video: Path, at: float, title: str, work: Path, size: tuple[int, int] = (W, H)) -> Path:
    media.frame(video, at, work / "frame.jpg", size[0])
    text = captions.header(*size) + captions.event(0, 10, "Title", captions.clean(title).upper())
    text, emoji_on = emoji.layer(text, work)
    (work / "thumb.ass").write_text(text, encoding="utf-8")
    pictures, over = emoji.overlay_graph(emoji_on, 1, "t", "v")
    media.ffmpeg("-i", "frame.jpg", *pictures, "-filter_complex", f"[0:v]ass=thumb.ass:{captions.ASS}[t];{over}", "-map", "[v]", "-frames:v", "1",
                 "-q:v", "3", "thumb.jpg", cwd=work)
    return work / "thumb.jpg"
