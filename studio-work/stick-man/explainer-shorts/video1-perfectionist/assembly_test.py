"""Assembly test with PLACEHOLDER clips only (no paid calls): makes 5 + 5 numbered 480x480 test clips with ffmpeg,
a silent placeholder voice track, and runs assemble(). Run where ffmpeg exists (the studio worker):
    python assembly_test.py /tmp/v1asm
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble as A  # noqa: E402

LINES = [  # (start, end, text): placeholder timing until the real voiceover exists
    (0.0, 5.6, "Two builders. Same pile of blocks. Same wall to build. Different habits."),
    (6.0, 11.6, "This one wants every block perfect, so he measures it. Then measures it again."),
    (12.0, 17.6, "This one just lays a block down. Then another. Then another, every single day."),
    (18.0, 23.6, "Sure, one of his blocks goes in crooked. He shrugs and keeps on building."),
    (24.0, 29.6, "By the end, perfect is still stuck on block one. Consistent has a whole wall."),
    (30.0, 32.0, "Consistency beats perfection. Just start."),
]


def placeholder(path: Path, text: str, color: str, seconds: float = 6.0):
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=480x480:r=24:d={seconds}",
                    "-vf", f"drawtext=fontfile={A.FONT}:text='{text}':x=(w-text_w)/2:y=(h-text_h)/2:fontsize=40:"
                           f"fontcolor=white:borderw=3,drawtext=fontfile={A.FONT}:text='%{{pts\\:hms}}':x=20:y=20:"
                           f"fontsize=24:fontcolor=white",
                    "-pix_fmt", "yuv420p", str(path)], check=True, capture_output=True)


def main(work: Path):
    work.mkdir(parents=True, exist_ok=True)
    top = [work / f"top{i}.mp4" for i in range(1, 6)]
    bot = [work / f"bot{i}.mp4" for i in range(1, 6)]
    for i, (t, b) in enumerate(zip(top, bot), 1):
        placeholder(t, f"TOP clip {i}", "0x7a5c3c")
        placeholder(b, f"BOTTOM clip {i}", "0x3c5c7a")
    voice = work / "voice-placeholder.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=32", "-af", "volume=0.05",
                    str(voice)], check=True, capture_output=True)
    res = A.assemble(top, bot, work / "assembly-test.mp4", panel_seconds=30.0, voice=voice,
                     words=A.words_from_lines(LINES), workdir=work)
    print("built", res["out"], res["seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/v1asm"))
