# FIGDEN Motion Studio — Phase 1

Installable Blender 4.3+ add-on for MPFB-compatible mesh detection, approximate humanoid skeleton generation, automatic-weight binding, bone pose keyframing and an extensible Blender Action library.

## Installation

1. Download the [FIGDEN add-on folder](https://github.com/codenfig/country_song/tree/main/addons/figden_motion_studio) from the repository.
2. Create a ZIP with the **figden_motion_studio** directory at the ZIP root. It should contain `figden_motion_studio/__init__.py`, `figden_motion_studio/rigging.py` and `figden_motion_studio/motions.py`.
3. In Blender 4.3+, choose **Edit → Preferences → Add-ons → menu → Install from Disk**, select the ZIP and enable **FIGDEN Motion Studio**.
4. In the 3D Viewport, press **N**, then open the **FIGDEN** tab.

For developers, copy the `figden_motion_studio` directory to the Blender version-specific `scripts/addons` folder.

## How to use

1. Generate a humanoid with MPFB and select its body mesh.
2. Click **Detect MPFB Character**. Existing armatures are reused.
3. For an unrigged upright human mesh, click **Create Basic Humanoid Rig**. This does not bind the mesh.
4. For meshes already parented under the rig, click **Bind with Automatic Weights**. Inspect deformations and repair weight painting manually.
5. Click **Enter Pose Mode**, manipulate bones and click **Key Full Pose**.
6. For animation, load compatible Blender Actions into your scene, select one in the add-on, and click **Apply Animation Action**.

## Scope and limitations

- Rig contains **18 basic bones**, not MPFB-native Rigify controls. Finger bones, IK/FK, facial rigging, retargeting and lip-sync are **not implemented**.
- Detection is compatible with MPFB output but does not prove character provenance.
- The action library references actions already available in the Blend file; **no 100+ animations are bundled**.
- Imported actions must use compatible bone names or they will not animate the target. BVH/FBX retargeting is planned for later phases.
- Automatic weights may fail on complex/nonmanifold meshes. Save a backup before testing.
- Python source has been syntax-checked separately; real Blender/MPFB integration has **not** yet been tested.
- No paid APIs or licensed motion assets are included.

## Files

- `addons/figden_motion_studio/__init__.py`: operators, sidebar UI and registration.
- `addons/figden_motion_studio/rigging.py`: mesh detection, armature creation and weight binding.
- `addons/figden_motion_studio/motions.py`: motion taxonomy and Blender Action management.
