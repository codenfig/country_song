"""MPFB-compatible Blender humanoid skeleton utilities."""
import bpy
from mathutils import Vector

def find_armature(obj):
    if obj is None:
        return None
    if obj.type == 'ARMATURE':
        return obj
    if obj.type != 'MESH':
        return None
    return obj.find_armature()

def detect_character(context, selected=None):
    """MPFB-compatible: inspect mesh/armature relationships, not name guesses."""
    obj = selected or context.active_object
    if obj is None:
        return None, None
    if obj.type == 'ARMATURE':
        mesh = next((child for child in obj.children_recursive if child.type == 'MESH'), None)
        return mesh or obj, obj
    if obj.type == 'MESH':
        return obj, find_armature(obj)
    return None, None

def create_basic_rig(context, mesh):
    """Approximate standing Z-up humanoid bone layout. No IK/facial rig."""
    if mesh.type != 'MESH' or not mesh.data.vertices:
        raise ValueError("Select a non-empty mesh")
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    verts = [v.co for v in mesh.data.vertices]
    lo = Vector(tuple(min(v[i] for v in verts) for i in range(3)))
    hi = Vector(tuple(max(v[i] for v in verts) for i in range(3)))
    height, width = hi.z-lo.z, hi.x-lo.x
    if height < 0.01:
        raise ValueError("Expected upright Z-up humanoid mesh")
    cx, cy = (lo.x+hi.x)/2, (lo.y+hi.y)/2
    side, hip = max(width*.12,height*.065), max(width*.12,height*.05)
    bones = [
      ('root',None,(0,0,.03),(0,0,.11)),
      ('pelvis','root',(0,0,.47),(0,0,.54)),
      ('spine','pelvis',(0,0,.54),(0,0,.68)),
      ('chest','spine',(0,0,.68),(0,0,.80)),
      ('neck','chest',(0,0,.80),(0,0,.85)),
      ('head','neck',(0,0,.85),(0,0,.98)),
    ]
    for label, sign in [('L',-1),('R',1)]:
        bones.extend([
          (f'upper_arm.{label}','chest',(sign*.85,0,.78),(sign*1.65,0,.66)),
          (f'forearm.{label}',f'upper_arm.{label}',(sign*1.65,0,.66),(sign*2.35,0,.54)),
          (f'hand.{label}',f'forearm.{label}',(sign*2.35,0,.54),(sign*2.64,0,.50)),
          (f'thigh.{label}','pelvis',(sign*.65,0,.47),(sign*.65,0,.28)),
          (f'shin.{label}',f'thigh.{label}',(sign*.65,0,.28),(sign*.65,0,.075)),
          (f'foot.{label}',f'shin.{label}',(sign*.65,0,.075),(sign*.65,0,-.005)),
        ])
    bpy.ops.object.select_all(action='DESELECT')
    data = bpy.data.armatures.new(mesh.name+'_FIGDEN_Bones')
    rig = bpy.data.objects.new(mesh.name+'_FIGDEN_Rig',data)
    context.collection.objects.link(rig)
    rig.matrix_world = mesh.matrix_world.copy()
    context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    created = {}
    try:
        for name,parent,start,end in bones:
            def point(p):
                x,y,z = p
                factor = side if name.startswith(('upper_arm','forearm','hand')) else hip
                return (cx+x*factor,cy+y*factor,lo.z+height*z)
            b = data.edit_bones.new(name)
            b.head, b.tail = point(start),point(end)
            if parent:
                b.parent = created[parent]
            created[name] = b
        data.edit_bones['root'].use_deform = False
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return rig

def attach_meshes(context, rig, meshes):
    """Run Blender's automatic-weight parenting for meshes lacking this rig."""
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    count = 0
    for mesh in meshes:
        if mesh.type != 'MESH' or mesh.find_armature() is rig:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        mesh.select_set(True)
        rig.select_set(True)
        context.view_layer.objects.active = rig
        bpy.ops.object.parent_set(type='ARMATURE_AUTO',keep_transform=True)
        count += 1
    return count
