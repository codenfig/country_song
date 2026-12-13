# Local audio prototype

This optional Python pipeline generates a short instrumental concept score for The Return of Genius — 2027. It does not synthesize the seven sung verses. MusicGen is an open-weight model with noncommercial weight licensing; consult its [model card](https://huggingface.co/facebook/musicgen-small) before using outputs or weights in a release.

## Run locally

Use Python 3.11, a virtual environment, and sufficient disk space and RAM. A CUDA GPU is recommended; CPU inference can be slow. The first run downloads model weights from Hugging Face. No paid API key is required.

```sh
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-audio.txt
python generate_score.py --seconds 20 --output genius-score.wav
```

Use --device cpu to force CPU. The requested length is approximate and capped at 30 seconds for this prototype. The WAV is a concept demo, not a complete vocal soundtrack. To produce the full song, use the supplied lyrics and music prompt with a lyrics-capable generator or record original vocals and arrange them over a suitable backing track. Do not present the voices as historical recordings.

No model weights or generated media are committed. Runtime inference has not been tested in this environment.
