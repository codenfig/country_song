"""Denoise Blender preview PNGs with Intel Open Image Denoise."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

def denoise(source, target, executable, threads):
    image=np.asarray(Image.open(source).convert("RGB"), dtype=np.float32)/255
    height,width=image.shape[:2]
    with tempfile.TemporaryDirectory() as temp:
        noise=Path(temp)/"noisy.pfm"
        clean=Path(temp)/"denoised.pfm"
        with noise.open("wb") as file:
            file.write(f"PF\n{width} {height}\n-1.0\n".encode())
            file.write(image[::-1].astype("<f4").tobytes())
        subprocess.run([executable,"--device","cpu","--threads",str(threads),"--ldr",noise,
                        "--srgb","--quality","high","--output",clean,"--verbose","0"],
                       check=True,stdout=subprocess.DEVNULL)
        with clean.open("rb") as file:
            if file.readline().strip()!=b"PF":
                raise RuntimeError("Unexpected Open Image Denoise output")
            w,h=map(int,file.readline().split())
            scale=float(file.readline())
            encoded=np.fromfile(file,dtype="<f4" if scale<0 else ">f4").reshape(h,w,3)
        pixels=np.uint8(np.clip(encoded[::-1],0,1)*255+.5)
        Image.fromarray(pixels,"RGB").save(target)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--oidn",type=Path,required=True)
    p.add_argument("--jobs",type=int,default=2)
    p.add_argument("--threads",type=int,default=2)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    frames=sorted(args.input.glob("*.png"))
    if not frames:
        p.error("No PNG frames to denoise.")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(lambda source:denoise(source,args.output/source.name,args.oidn.resolve(),args.threads),
                      frames))

if __name__=="__main__":
    main()
