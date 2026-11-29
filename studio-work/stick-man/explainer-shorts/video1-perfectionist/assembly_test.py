"""Assembly test with PLACEHOLDER clips only (no paid calls): 5 + 5 numbered SILENT 480x480 test clips, and a 40 s
test tone as the background music (to check it is trimmed to the video length and fades out over the last second).
Run where ffmpeg exists (the studio worker):
    python assembly_test.py /tmp/v1asm
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble as A  # noqa: E402


def placeholder(path: Path, text: str, color: str, seconds: float = 6.0):
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=480x480:r=24:d={seconds}",
                    "-vf", f"drawtext=fontfile={A.FONT}:text='{text}':x=(w-text_w)/2:y=(h-text_h)/2:fontsize=40:"
                           f"fontcolor=white:borderw=3",
                    "-an", "-pix_fmt", "yuv420p", str(path)], check=True, capture_output=True)


def main(work: Path):
    work.mkdir(parents=True, exist_ok=True)
    top = [work / f"top{i}.mp4" for i in range(1, 6)]
    bot = [work / f"bot{i}.mp4" for i in range(1, 6)]
    for i, (t, b) in enumerate(zip(top, bot), 1):
        placeholder(t, f"TOP clip {i}", "0x7a5c3c")
        placeholder(b, f"BOTTOM clip {i}", "0x3c5c7a")
    music = work / "test-tone.wav"            # longer than the video on purpose: it must be trimmed to 32 s
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=40", "-af", "volume=0.3",
                    str(music)], check=True, capture_output=True)
    res = A.assemble(top, bot, work / "assembly-test.mp4", panel_seconds=30.0, music=music)
    print("built", res["out"], res["seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/v1asm"))
