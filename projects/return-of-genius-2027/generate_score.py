"""Generate an instrumental demo using MusicGen; no sung lyrics."""
import argparse
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("genius-score.wav"))
    p.add_argument("--seconds", type=int, default=20, choices=range(1,31), metavar="1-30")
    p.add_argument("--seed", type=int, default=2027)
    p.add_argument("--device", choices=["auto","cpu","cuda"], default="auto")
    args = p.parse_args()
    import torch
    from transformers import AutoProcessor, MusicgenForConditionalGeneration
    from scipy.io.wavfile import write
    import numpy as np
    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    if device == "cuda" and not torch.cuda.is_available():
        p.error("CUDA is not available")
    torch.manual_seed(args.seed)
    model_id = "facebook/musicgen-small"
    processor = AutoProcessor.from_pretrained(model_id)
    model = MusicgenForConditionalGeneration.from_pretrained(model_id).to(device).eval()
    prompt = ("Instrumental cinematic orchestral anthem, futuristic symphonic rock, "
              "90 BPM, grand piano, strings, brass, cosmic synthesizers, "
              "dramatic percussion, hopeful crescendo, no singing, no speech")
    inputs = processor(text=[prompt], padding=True, return_tensors="pt").to(device)
    with torch.inference_mode():
        audio = model.generate(**inputs, do_sample=True, guidance_scale=3,
                               max_new_tokens=args.seconds * 50)
    samples = audio[0].detach().cpu().float().numpy().T
    samples = np.clip(samples, -1, 1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write(str(args.output), model.config.audio_encoder.sampling_rate,
          (samples * 32767).astype(np.int16))
    print(f"Saved instrumental demo: {args.output}")

if __name__ == "__main__":
    main()
