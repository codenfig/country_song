"""Extensible motion taxonomy and existing Blender Action helpers."""
import bpy

# Categories are placeholders, NOT 100+ bundled animation clips.
MOTION_CATEGORIES = {
    'hiphop': ('Rap Performance','Head Nod','Stage Walk','Freestyle Gesture'),
    'locomotion': ('Walk','Run','Turn','Idle'),
    'dance': ('Two-Step','Groove','Shuffle'),
    'gestures': ('Wave','Point','Handshake'),
    'emotion': ('Celebrate','Think','Sad'),
    'performance': ('Singing','Applause','Microphone Hold'),
}

def motion_presets():
    return MOTION_CATEGORIES.copy()

def list_actions():
    return sorted(a.name for a in bpy.data.actions)

def assign_action(rig, name):
    action = bpy.data.actions.get(name)
    if not action or rig.type != 'ARMATURE':
        return False
    rig.animation_data_create()
    rig.animation_data.action = action
    slots = getattr(action,'slots',None)
    if slots:
        slot = next((s for s in slots if getattr(s,'target_id_type',None)=='OBJECT'),None)
        if slot:
            rig.animation_data.action_slot = slot
    return True

def add_pose_keyframes(rig,frame):
    if rig is None or rig.type != 'ARMATURE':
        return 0
    for bone in rig.pose.bones:
        bone.keyframe_insert('location',frame=frame,group=bone.name)
        path = ('rotation_quaternion' if bone.rotation_mode == 'QUATERNION'
                else 'rotation_axis_angle' if bone.rotation_mode == 'AXIS_ANGLE'
                else 'rotation_euler')
        bone.keyframe_insert(path,frame=frame,group=bone.name)
        bone.keyframe_insert('scale',frame=frame,group=bone.name)
    return len(rig.pose.bones)
