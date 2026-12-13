# The Return of Genius — 2027

A new **concept-song production package** for the `country_song` repository. It does not replace the existing **I See You** Blender workflow.

## Concept

An original, fictional cinematic anthem imagines seven historical thinkers — Albert Einstein, Isaac Newton, Thomas Edison, Linus Pauling, Dmitri Mendeleev, Ivan Pavlov, and Aristotle — returning in 2027 to reflect on AI, discovery, and the ethics of innovation. Their lyrics are creative interpretations, **not historical quotations or real voice recordings**.

## Produce the soundtrack

1. Open Suno or Udio in a browser and select a custom-lyrics workflow.
2. Paste `lyrics.md` into the lyrics field and paste the *Style* section from `music_prompt.md` into the style field.
3. Request an original composition with **seven distinct vocal characterizations**, not replicas of actual individuals' voices.
4. Listen for wrong verse-to-voice assignments, pronunciation errors, and overlong endings. Generate or edit separate sections as needed.
5. Export a legitimately licensed WAV or MP3 and save it locally (for example as `The-Return-of-Genius-2027.wav`). The generation service may require an account and may impose licensing restrictions.

**No audio has been generated or committed by this package.** GitHub alone does not synthesize a song. No external music API or API keys are included.

## Music-video route

This repository already has a Blender 4.3+ pipeline (`build_village.py`, `build_music_video.py`, `animate_singing.py`, `render_vevo.py`). However, those scripts implement a specific village setting and narrative with fixed timeline assumptions for *I See You*. Passing a longer new song to the existing scripts is **not sufficient** to make a synchronized seven-character video.

A future dedicated Blender scene should:
- Introduce seven stylized, identifiable characters in historical-to-futuristic settings.
- Set timeline length from actual soundtrack duration (at 30 fps, `frames = ceil(seconds * 30)`).
- Place chapter markers at actual verse boundaries.
- Assign singing animation by verse/character, rather than having all figures sing continuously.
- Render a final 1920×1080, 30 fps video, then mux the exported audio.
- Avoid portraying the singers as authenticated recordings of the historical figures.

## Contents

- `lyrics.md` — structured original lyrics.
- `music_prompt.md` — style prompt, arrangements and production notes.
- `storyboard.md` — scene-by-scene concept for a future Blender music video.

## Status

**Pre-production ready:** lyrics, music-generation prompts, and music-video storyboard. **Not yet produced:** soundtrack audio, Blender scene, or rendered video.
