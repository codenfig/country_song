# Country Song

An editable Blender scene of an Alpine village square with a church, tiled cottages, market stalls, a tiered fountain, a stone bridge, a river and a windmill. The scene uses procedural materials and original geometry with no external asset downloads.

## Build and open

Use Blender 4.3 or newer with its bundled Cycles renderer. From the repository directory, run:

```sh
blender -b --factory-startup --python-exit-code 1 --python build_village.py -- --output country_song.blend
```

Open the generated Blender file. Press **Spacebar** to play the 48-second aerial tour or scrub the timeline to visit the labeled landmarks. Use Solid or Material Preview for interactive playback. Use Cycles to render the final lighting and materials.

| View | Control |
| --- | --- |
| Aerial tour | Press **Numpad 0** to enter or leave the active camera view. Play the timeline to fly above the bridge, river, market, fountain, church and windmill. |
| Overhead, compass views or reference composition | Select the named camera in the Outliner and use **Ctrl + Numpad 0** to make it active. Select **Aerial tour • animated** to restore the tour. |
| Free inspection | Leave camera view, then drag with the middle mouse button to orbit. Hold **Shift** and drag to pan. Scroll to zoom. |

## Motion and physics

The river combines traveling surface waves, downstream shader motion and drifting foam. The near trees use tapered branching trunks and individual folded leaves that bend in the wind. Fountain droplets follow ballistic trajectories under gravity and recycle at the catch surfaces. The basin shows expanding impact rings. Detached leaves are numerically integrated under gravity and wind drag, then land on the terrain. The windmill rotates and the birds bank and flap along offset flight paths. All movement is driven by the timeline, so it can be scrubbed without an external simulation cache.

To generate a small Cycles still of the reference composition, add `--preview preview.png` to the build command. The saved scene retains its aerial camera as the active camera.

## I See You music video

Build the village first. Then use the song and walking-turn FBX supplied with the project:

```sh
blender -b -t 8 --python-exit-code 1 --python build_music_video.py -- \
  --village country_song.blend --song "/path/to/I See You - aimusic.so.mp3" \
  --walk "/path/to/Walking Left Turn.fbx" --output I-See-You.blend
```

On macOS, replace `blender` with `/Applications/Blender.app/Contents/MacOS/Blender` if needed. Omit `--walk` to use the procedural walk cycle. The song is packed into the generated Blender file. The image reference informed the visitor's model and is unnecessary to build the scene.

Open the file and press **Spacebar** in Camera View. The camera cuts and chapter markers cover all nine story sections. The edit uses approximate musical cues and stylized mouth gestures. Select a character armature in Pose Mode to adjust the performance. The recorded walk supplies the foot trajectories while the scene controls placement, turns and gestures.

Use **Render → Render Animation** for a full soundtrack-backed MP4. Add `--stills <directory>` when building to render selected storyboard shots.

## Full HD delivery export

Use Python 3.11 or newer, Blender, and an FFmpeg build with FFprobe and libx264. For Vevo delivery audio, the script selects AudioToolbox AAC CBR or FDK AAC CBR when available. Other FFmpeg builds fall back to native AAC with a 320 kb/s average target and report the fallback.

Download or build `I-See-You.blend`. The exporter uses its packed soundtrack automatically. Pass `--song` only to supply a different audio file. On a Mac with a supported Metal device, run:

```sh
python3 render_vevo.py \
  --project I-See-You.blend \
  --device METAL --denoise \
  --output I-See-You-VEVO-1080p.mp4
```

Omit `--device METAL` to render on the CPU. Use `--blender /path/to/Blender` if your Blender executable is elsewhere. Omit `--denoise` if the Blender build lacks denoising support.

The export renders the complete 3:27 edit at 1920×1080 and 30 fps. It writes validated PNG frames into a folder beside the MP4, then encodes two-pass H.264 targeting 20 Mb/s, without B-frames, with 44.1 kHz stereo AAC. If interrupted, rerun the same command to resume from the completed frames. Allow ample space for the PNG sequence. Open the completed file with `open -a "QuickTime Player" I-See-You-VEVO-1080p.mp4`.

[Vevo music video delivery specs](https://support.vevo.com/hc/en-us/articles/360033310854-Music-Video-Specs)

## More realistic café cast

Apply this pass to the generated music-video project:

```sh
blender -b -t 8 --python-exit-code 1 --python refine_humans.py -- \
  --project I-See-You.blend --output I-See-You-Realistic.blend
```

The script fits adult head and hand meshes to the four existing performance armatures and transfers the facial gestures to jaw and smile shape keys. The included anatomy data was cropped and adapted from the [MakeHuman Community base mesh and macro targets](https://github.com/makehumancommunity/makehuman/blob/master/LICENSE.md), released under CC0 1.0. Use the resulting project with `render_vevo.py` to export the updated cast.

## Singing performance

Use the realistic cast project as input. The packed song drives mouth opening and vowel rounding while the rig keeps its existing walk and adds upper-body gestures in selected café and street shots. The mouth animation follows the song's dynamics, with approximate articulation.

```sh
blender -b -t 8 --python-exit-code 1 --python animate_singing.py -- \
  --project I-See-You-Realistic.blend --output I-See-You-Performance.blend
```

Use the resulting Blender file with `render_vevo.py` for HD. To render a low-resolution watch-through in the same build, add `--draft-frames performance_frames`, then run:

```sh
python3 encode_performance_draft.py --frames performance_frames \
  --song "I See You - aimusic.so.mp3" --output I-See-You-Full-Draft.mp4
```

To resume the draft frames from the saved performance file, run `animate_singing.py` with `--draft-only`, the existing performance file as `--project`, and the same `--draft-frames` directory.

## Village walk edit

Re-cut the performance project to spend most of the song outdoors with the two leads. The song and the singer's mouth animation carry into the new edit. The route follows the cobblestones, crosses the bridge twice, takes a meadow trail, and returns through the village. The cameras cover moving portraits, side tracks, rear follows, crane views, and overhead shots.

```sh
blender -b -t 8 --python-exit-code 1 --python recut_village_walk.py -- \
  --project I-See-You-Performance.blend --output I-See-You-Village-Walk.blend
```

Add `--stills walk_checks` for angle checks or `--watch-frames walk_full_frames` to render a low-resolution watch-through. You can resume the latter from the new project by passing it as `--project` with `--watch-only --watch-frames walk_full_frames`. Assemble the draft with `encode_performance_draft.py`. Use `render_vevo.py` with the new project for the native 1080p render.

To watch the committed full-length village-walk draft after pulling on a Mac, run `sh open_village_walk.sh`. The script assembles and verifies the MP4 from the Git parts, then opens it in QuickTime Player. The resulting file is the original 480×270 watch-through export.

### Retarget the supplied walking FBX

Use either copy of the supplied Walking Left Turn FBX. Their contents match. This pass tracks the joints from the source clip, detects planted periods, and solves the leg chains against the village route at every native project frame.

```sh
blender -b -t 8 --python-exit-code 1 --python retarget_walking_fbx.py -- \
  --project I-See-You-Village-Walk.blend \
  --fbx "Walking Left Turn(1).fbx" \
  --output I-See-You-Walk-Retargeted.blend
```

Add `--preview-frames clear_walk_frames` to render the close 30 fps meadow shot. The output project retains the other cameras and the packed soundtrack for `render_vevo.py`.

### MPFB characters and Sapling trees

Enable the [MakeHuman MPFB extension](https://extensions.blender.org/add-ons/mpfb/) and [Sapling Tree Gen](https://extensions.blender.org/add-ons/sapling-tree-gen/) in Blender. Use extension versions compatible with your Blender version. Then run:

```sh
blender -b -t 8 --python-exit-code 1 --python upgrade_mpfb_nature.py -- \
  --project I-See-You-Walk-Retargeted.blend --output I-See-You-MPFB-Nature.blend
```

The pass generates four sets of MPFB head and hand meshes and transfers their animation to the original performance armatures. It adds 16 Sapling trees, leaf translucency and wind, and updates the meadow camera and natural light. It works on the rebuilt walk edit too. For an unmanaged Sapling installation, pass the directory containing `add_curve_sapling` to `--sapling-dir`.

Add `--review review_frames` to render 48 native 960×540 frames. `denoise_review.py` can process those PNGs with the Intel Open Image Denoise CLI and requires Pillow and NumPy. Open the updated scene in Blender or use `render_vevo.py --denoise` with a Blender build that supports Cycles denoising to render the full HD cut.

### Polish the MPFB walk

The finishing pass replaces the visitor's bulky reference hair with a strand-based bob, improves the front three-quarter tracking shot, and grounds procedural footsteps along the route. An existing FBX-retargeted gait is preserved.

```sh
blender -b -t 8 --python-exit-code 1 --python polish_village_performance.py -- \
  --project I-See-You-MPFB-Nature.blend --output I-See-You-Polished-Walk.blend
```

Add `--frames polish_frames` for a four-second, 24 fps review, or use `--capture-only` with the saved polished project to resume the review frames. To denoise, run `denoise_review.py` with the Open Image Denoise CLI. The saved project retains the full soundtrack and 1080p render settings.

### Solo FBX version

Replace the previous cast with the supplied FBX mesh, textures, rig, and native animation. The solo version keeps the packed song and village route, and reframes the café scenes for a single performer.

```sh
blender -b -t 8 --python-exit-code 1 --python solo_fbx_cut.py -- \
  --project I-See-You-Polished-Walk.blend --fbx "Walking Left Turn(2).fbx" \
  --output I-See-You-Solo-FBX.blend
```

Add `--watch-frames solo_frames` to render a 512×288 watch-through. Assemble the frames with `encode_performance_draft.py`, passing `--prefiltered` if the frames were already denoised. The saved solo project uses the full 30 fps timeline and can be rendered at native 1080p using `render_vevo.py`.

### Shorter, grounded steps for the solo FBX actor

New solo cuts run the foot-contact pass automatically. To apply it to a saved solo project without the original FBX, run:

```sh
blender -b --python-exit-code 1 --python ground_solo_walk.py -- \
  --project I-See-You-Solo-FBX.blend --output I-See-You-Solo-Grounded.blend
```

The pass uses a nominal 0.45 m step, holds the planted foot in a world-space footprint, and clears the swinging foot above the path. It adjusts pelvis height to keep planted ankles reachable and follows the bridge grade and café floor. Use `--step 0.38` for a shorter stride. The upper-body pose rotations, camera edit, and packed soundtrack remain in the saved project.

### Add Summer Humans from the local ZIP

On macOS, keep `SummerPack_PROCEDURAL_CROWDS_PRO_VERSION.zip` in Downloads. Run `sh add_summer_crowd_mac.sh`. It looks for the solo `.blend` project in the checkout, Downloads, and Documents. An explicit project path can be passed as the first argument. The script reads the selected category and three animation files directly from the ZIP, matches pose-bone tracks to the imported rigs, and saves a separate `I-See-You-Summer-Crowd.blend` next to your source project. It uses the supplied walk, idle, and cheering animations. It does not require a separate crowd add-on or upload any pack files.

The crowd assets come from your licensed local archive and are not stored in Git.
