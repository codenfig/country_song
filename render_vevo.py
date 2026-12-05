"""Render the complete Blender edit and encode a 1080p Vevo delivery MP4."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

WIDTH, HEIGHT, FPS = 1920, 1080, 30
BITRATE = "20M"


def run(command, **kwargs):
    return subprocess.run([str(part) for part in command], check=True, **kwargs)


def complete_png(path):
    if not path.is_file() or path.stat().st_size < 64:
        return False
    with path.open("rb") as stream:
        header = stream.read(24)
        stream.seek(-12, 2)
        ending = stream.read()
    return (
        header.startswith(b"\x89PNG\r\n\x1a\n")
        and int.from_bytes(header[16:20], "big") == WIDTH
        and int.from_bytes(header[20:24], "big") == HEIGHT
        and ending == b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
    )


def blender_worker(config_path):
    import bpy

    config = json.loads(Path(config_path).read_text())
    directory = Path(config["directory"])
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = config["samples"]
    scene.cycles.use_denoising = config["denoise"]
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.use_sequencer = False
    scene.render.use_file_extension = True
    rate = scene.render.fps / scene.render.fps_base
    if rate != FPS:
        raise ValueError(f"Expected the project's native 30 fps, found {rate:g}")
    if config["device"] != "CPU":
        cycles = bpy.context.preferences.addons["cycles"].preferences
        cycles.compute_device_type = config["device"]
        cycles.refresh_devices()
        devices = [device for device in cycles.devices if device.type == config["device"]]
        if not devices:
            raise RuntimeError(f"No {config['device']} device is available")
        for device in cycles.devices:
            device.use = device in devices
        scene.cycles.device = "GPU"
    first = config["first"] or scene.frame_start
    last = min(first + config["count"] - 1, scene.frame_end) if config["count"] else scene.frame_end
    if first < scene.frame_start or first > last:
        raise ValueError("Requested frames are outside the project")
    if last == scene.frame_end and first == scene.frame_start and not config["count"]:
        # At 30 fps the 207.24-second source rounds up to 6218 frames.
        # The existing outro is already black by the final frame.
        last = max(last, config["sound_frames"])
    start_time = time.monotonic()
    rendered = 0
    pending = directory / "pending.png"
    for frame in range(first, last + 1):
        destination = directory / f"{frame:06}.png"
        if complete_png(destination):
            continue
        scene.frame_set(frame)
        scene.render.filepath = str(pending)
        bpy.ops.render.render(write_still=True)
        if not complete_png(pending):
            raise RuntimeError(f"Blender did not finish frame {frame}")
        pending.replace(destination)
        rendered += 1
        elapsed = time.monotonic() - start_time
        print(f"Completed frame {frame}/{last} ({elapsed / rendered:.1f} s per new frame)", flush=True)
    (directory / "range.json").write_text(json.dumps([first, last, scene.frame_start]))


def audio_seconds(source):
    result = run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", source],
        capture_output=True,
        text=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def encode(directory, first, count, audio_offset, song, output):
    video = [
        "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-bf", "0", "-b:v", BITRATE,
        "-minrate", BITRATE, "-maxrate", BITRATE, "-bufsize", "40M",
        "-x264-params", "filler=1",
    ]
    image_input = ["-framerate", str(FPS), "-start_number", str(first), "-i", directory / "%06d.png"]
    log = directory / "x264"
    common = ["ffmpeg", "-hide_banner", "-nostdin", "-y", *image_input]
    run([*common, "-map", "0:v:0", "-frames:v", count, *video, "-pass", 1, "-passlogfile", log,
         "-an", "-f", "null", os.devnull])
    encoders = run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    encoder_names = {line.split()[1] for line in encoders.splitlines() if len(line.split()) >= 2}
    if "aac_at" in encoder_names:
        audio_encoder = ["-c:a", "aac_at", "-aac_at_mode", "cbr"]
    elif "libfdk_aac" in encoder_names:
        audio_encoder = ["-c:a", "libfdk_aac", "-vbr", "0"]
    else:
        audio_encoder = ["-c:a", "aac"]
        print("FFmpeg has no AAC CBR encoder. Audio will target 320 kb/s in average-bitrate mode.", flush=True)
    temp = output.with_suffix(".encoding.mp4")
    run([*common, "-ss", f"{audio_offset:.9f}", "-i", song, "-map", "0:v:0", "-map", "1:a:0",
         "-frames:v", count, "-t", f"{count / FPS:.9f}", *video, "-pass", 2, "-passlogfile", log,
         *audio_encoder, "-b:a", "320k", "-ar", "44100", "-ac", "2",
         "-movflags", "+faststart", temp])
    result = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", temp],
                 capture_output=True, text=True)
    info = json.loads(result.stdout)
    v = next(stream for stream in info["streams"] if stream["codec_type"] == "video")
    a = next(stream for stream in info["streams"] if stream["codec_type"] == "audio")
    if not (
        v["codec_name"] == "h264" and (v["width"], v["height"]) == (WIDTH, HEIGHT)
        and v["avg_frame_rate"] == "30/1" and int(v["nb_frames"]) == count
        and v["field_order"] == "progressive" and v["has_b_frames"] == 0
        and int(v["bit_rate"]) >= 7_500_000
        and a["codec_name"] == "aac" and a["sample_rate"] == "44100" and a["channels"] == 2
        and abs(float(info["format"]["duration"]) - count / FPS) <= .05
    ):
        raise RuntimeError(f"The export failed the delivery checks. Probe output:\n{result.stdout}")
    temp.replace(output)
    print(f"Verified {output} | {count} frames | {count / FPS:.2f} seconds | 1080p30")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--song", type=Path, help="Override the soundtrack packed in the Blender project")
    parser.add_argument("--output", default="I-See-You-VEVO-1080p.mp4", type=Path)
    parser.add_argument("--frames-dir", type=Path)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--device", choices=["CPU", "METAL", "CUDA", "OPTIX", "HIP", "ONEAPI"], default="CPU")
    parser.add_argument("--blender")
    parser.add_argument("--denoise", action="store_true")
    parser.add_argument("--first", type=int, help="First frame of a test export")
    parser.add_argument("--count", type=int, help="Number of frames in a test export")
    args = parser.parse_args()
    blender = args.blender or shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    if not (Path(blender).is_file() or shutil.which(blender)):
        parser.error("Blender was not found. Set --blender to its executable path.")
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        parser.error("FFmpeg and FFprobe are required.")
    args.project = args.project.expanduser().resolve()
    if not args.project.is_file():
        parser.error(f"Blender project not found: {args.project}")
    if args.project.suffix.lower() != ".blend":
        parser.error(f"Selected {args.project.name}. Choose the source project I-See-You.blend.")
    if args.song is not None:
        args.song = args.song.expanduser().resolve()
        if not args.song.is_file():
            parser.error(f"Soundtrack not found: {args.song}")
    if args.samples < 1 or (args.count is not None and args.count < 1):
        parser.error("Sample and frame counts must be positive.")
    if args.first is not None and args.count is None:
        parser.error("--first requires --count so a partial export is explicit.")
    args.output = args.output.resolve()
    if args.output.suffix.lower() != ".mp4":
        parser.error("--output must end in .mp4.")
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    directory = (args.frames_dir or args.output.with_suffix(".frames")).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temporary:
        song = args.song or Path(temporary) / "packed-soundtrack"
        if args.song is None:
            run([blender, "-b", args.project, "--python-exit-code", 1,
                 "--python", Path(__file__).resolve(), "--", "--extract-soundtrack", song])
        render_and_encode(args, blender, directory, song)


def render_and_encode(args, blender, directory, song):
    with args.project.open("rb") as project:
        checksum = hashlib.file_digest(project, "sha256").hexdigest()
    config = {
        "project_sha256": checksum, "samples": args.samples, "device": args.device,
        "denoise": args.denoise, "directory": str(directory), "first": args.first,
        "count": args.count, "sound_frames": math.ceil(audio_seconds(song) * FPS),
    }
    manifest = directory / "render.json"
    if manifest.exists() and json.loads(manifest.read_text()) != config:
        parser.error("Render settings changed. Choose a new --frames-dir to keep the existing frames.")
    manifest.write_text(json.dumps(config, indent=2))
    run([blender, "-b", args.project.resolve(), "--python-exit-code", 1,
         "--python", Path(__file__).resolve(), "--", "--blender-worker", manifest])
    first, last, scene_start = json.loads((directory / "range.json").read_text())
    count = last - first + 1
    encode(directory, first, count, (first - scene_start) / FPS, song, args.output)


def extract_soundtrack(path):
    import bpy

    editor = bpy.context.scene.sequence_editor
    strips = (editor.strips if hasattr(editor, "strips") else editor.sequences) if editor else ()
    tracks = [strip for strip in strips if strip.type == "SOUND" and not strip.mute]
    if len(tracks) != 1 or not tracks[0].sound.packed_file:
        raise RuntimeError("Expected one packed soundtrack. Supply a local audio file with --song.")
    Path(path).write_bytes(tracks[0].sound.packed_file.data)
    print("Using the song packed in the Blender project.", flush=True)


if __name__ == "__main__":
    if "--blender-worker" in sys.argv:
        blender_worker(sys.argv[sys.argv.index("--blender-worker") + 1])
    elif "--extract-soundtrack" in sys.argv:
        extract_soundtrack(sys.argv[sys.argv.index("--extract-soundtrack") + 1])
    else:
        main()
