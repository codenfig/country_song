"""FIGDEN Motion Studio, Blender 4.3+ Phase 1 add-on."""
bl_info = {
    'name':'FIGDEN Motion Studio',
    'author':'FIGDEN',
    'version':(0,1,0),
    'blender':(4,3,0),
    'location':'3D View > Sidebar > FIGDEN',
    'description':'MPFB-compatible rigging tools and action-library architecture',
    'category':'Animation',
}
import bpy
from bpy.props import PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup
from .rigging import detect_character, find_armature, create_basic_rig, attach_meshes
from .motions import list_actions, assign_action, add_pose_keyframes

class FIGDEN_Settings(PropertyGroup):
    character: PointerProperty(name='Character',type=bpy.types.Object)
    motion: StringProperty(name='Action',default='')
    rig_result: StringProperty(default='No character detected')

class FIGDEN_OT_detect(Operator):
    bl_idname='figden.detect_character'
    bl_label='Detect MPFB Character'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        s=context.scene.figden_settings
        obj,rig=detect_character(context,s.character)
        if not obj:
            self.report({'WARNING'},'Select a character mesh or rig')
            return {'CANCELLED'}
        s.character=rig or obj
        s.rig_result=('Rig: '+rig.name) if rig else ('Mesh: '+obj.name+' (unrigged)')
        self.report({'INFO'},s.rig_result)
        return {'FINISHED'}

class FIGDEN_OT_rig(Operator):
    bl_idname='figden.create_rig'
    bl_label='Create Basic Humanoid Rig'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        s=context.scene.figden_settings
        obj,existing=detect_character(context,s.character)
        if existing:
            s.character=existing
            s.rig_result='Reused rig: '+existing.name
            return {'FINISHED'}
        if not obj or obj.type!='MESH':
            self.report({'ERROR'},'Select unrigged humanoid mesh')
            return {'CANCELLED'}
        try:
            rig=create_basic_rig(context,obj)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        s.character=rig
        s.rig_result='Generated rig; weights NOT assigned'
        return {'FINISHED'}

class FIGDEN_OT_bind(Operator):
    bl_idname='figden.bind_mesh'
    bl_label='Bind with Automatic Weights'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        obj,rig=detect_character(context,context.scene.figden_settings.character)
        if not rig:
            self.report({'ERROR'},'Create or select a rig first')
            return {'CANCELLED'}
        meshes=([obj] if obj and obj.type=='MESH' else
                [x for x in rig.children_recursive if x.type=='MESH'])
        if not meshes:
            self.report({'ERROR'},'No mesh parented to rig; select mesh and rig')
            return {'CANCELLED'}
        try:
            count=attach_meshes(context,rig,meshes)
        except Exception as exc:
            self.report({'ERROR'},'Auto-weights: '+str(exc))
            return {'CANCELLED'}
        self.report({'INFO'},f'Bound {count} mesh(es); inspect weights')
        return {'FINISHED'}

class FIGDEN_OT_pose_mode(Operator):
    bl_idname='figden.pose_mode'
    bl_label='Enter Pose Mode'
    def execute(self,context):
        rig=find_armature(context.scene.figden_settings.character or context.active_object)
        if not rig:
            self.report({'WARNING'},'Select a rig')
            return {'CANCELLED'}
        if context.object and context.object.mode!='OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        rig.select_set(True)
        context.view_layer.objects.active=rig
        bpy.ops.object.mode_set(mode='POSE')
        return {'FINISHED'}

class FIGDEN_OT_key_pose(Operator):
    bl_idname='figden.key_pose'
    bl_label='Key Full Pose'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        rig=find_armature(context.scene.figden_settings.character or context.active_object)
        if not rig:
            self.report({'WARNING'},'Select a rig')
            return {'CANCELLED'}
        count=add_pose_keyframes(rig,context.scene.frame_current)
        self.report({'INFO'},f'Keyed {count} bones')
        return {'FINISHED'}

class FIGDEN_OT_action(Operator):
    bl_idname='figden.apply_action'
    bl_label='Apply Animation Action'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        s=context.scene.figden_settings
        rig=find_armature(s.character or context.active_object)
        if not rig or not assign_action(rig,s.motion):
            self.report({'WARNING'},'Select a rig and a loaded Blender Action')
            return {'CANCELLED'}
        self.report({'INFO'},'Action assigned; bone names must match')
        return {'FINISHED'}

class FIGDEN_OT_refresh(Operator):
    bl_idname='figden.refresh_actions'
    bl_label='Find Available Actions'
    def execute(self,context):
        names=list_actions()
        if names and not context.scene.figden_settings.motion:
            context.scene.figden_settings.motion=names[0]
        self.report({'INFO'},f'{len(names)} Action(s) loaded')
        return {'FINISHED'}

class FIGDEN_PT_main(Panel):
    bl_label='FIGDEN Motion Studio'
    bl_idname='FIGDEN_PT_main'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='FIGDEN'
    def draw(self,context):
        col=self.layout.column(align=True)
        s=context.scene.figden_settings
        col.prop(s,'character')
        col.operator('figden.detect_character',icon='VIEWZOOM')
        col.label(text=s.rig_result[:64])
        col.separator()
        col.label(text='Rigging')
        col.operator('figden.create_rig',icon='ARMATURE_DATA')
        col.operator('figden.bind_mesh',icon='MOD_VERTEX_WEIGHT')
        col.separator()
        col.label(text='Bone controls')
        col.operator('figden.pose_mode',icon='POSE_HLT')
        col.operator('figden.key_pose',icon='KEY_HLT')
        col.separator()
        col.label(text='Animation Actions')
        col.prop_search(s,'motion',bpy.data,'actions',text='Action')
        col.operator('figden.apply_action',icon='ACTION')
        col.operator('figden.refresh_actions',icon='FILE_REFRESH')
        col.label(text=f'{len(bpy.data.actions)} actions loaded')

CLASSES=(FIGDEN_Settings,FIGDEN_OT_detect,FIGDEN_OT_rig,FIGDEN_OT_bind,
         FIGDEN_OT_pose_mode,FIGDEN_OT_key_pose,FIGDEN_OT_action,
         FIGDEN_OT_refresh,FIGDEN_PT_main)

def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.figden_settings=PointerProperty(type=FIGDEN_Settings)

def unregister():
    if hasattr(bpy.types.Scene,'figden_settings'):
        del bpy.types.Scene.figden_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
