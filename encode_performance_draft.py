"""Assemble low-resolution Blender draft frames with the entire soundtrack."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--frames", required=True, type=Path)
parser.add_argument("--song", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
parser.add_argument("--prefiltered", action="store_true", help="Skip the spatial median on already denoised frames")
args = parser.parse_args()

fps = 30
rendered = {
    int(path.stem): path.resolve()
    for path in args.frames.glob("*.png")
    if re.fullmatch(r"\d{6}", path.stem)
}
expected = {
    int(line)
    for line in (args.frames/"timing.txt").read_text().splitlines()
}
if missing := sorted(expected-rendered.keys()):
    parser.error(f"{len(missing)} draft frames are missing, starting at {missing[0]}")
duration = float(subprocess.check_output(
    ["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",args.song],text=True
).strip())

def quote_ffconcat(path):
    return "'"+str(path).replace("'","'\\''")+"'"

with tempfile.TemporaryDirectory() as temp:
    concat = Path(temp)/"frames.ffconcat"
    frames = sorted(rendered)
    with concat.open("w") as f:
        f.write("ffconcat version 1.0\n")
        for i, frame in enumerate(frames):
            start=(frame-1)/fps
            end=(frames[i+1]-1)/fps if i+1<len(frames) else duration
            if end>start:
                f.write(f"file {quote_ffconcat(rendered[frame])}\noption framerate 30\nduration {end-start:.9f}\n")
        f.write(f"file {quote_ffconcat(rendered[frames[-1]])}\noption framerate 30\n")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([
        "ffmpeg","-hide_banner","-loglevel","error","-nostdin","-f","concat","-safe","0","-i",concat,
        "-i",args.song,"-map","0:v:0","-map","1:a:0","-t",f"{duration:.8f}",
        "-vf","fps=12" if args.prefiltered else "median=radius=2:percentile=.5,fps=12,hqdn3d=3:2:2:1","-c:v","libx264","-preset","fast","-crf","20",
        "-pix_fmt","yuv420p","-movflags","+faststart","-c:a","aac","-b:a","256k",args.output,
    ],check=True)
