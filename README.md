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
