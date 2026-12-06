"""Replace the cast with the supplied textured FBX actor for the full song."""
import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from retarget_walking_fbx import walking_surface
from ground_solo_walk import polish

V=Vector
FPS=30
WALK_START,WALK_STOP=721,5790


def fcurve_map(obj):
    return {(c.data_path,c.array_index):c for c in obj.animation_data.action.fcurves}


def capture_cast():
    singer=bpy.data.objects["Singer"]
    curves=fcurve_map(singer)
    route=[(
        V(curves[("location",i)].evaluate(f) for i in range(3)),
        curves[("rotation_euler",2)].evaluate(f)
    ) for f in range(1,6218)]
    head=bpy.data.objects.get("Singer | human head")
    key_data=head.data.shape_keys if head else None
    voice=[0.0]*6218
    if key_data and key_data.animation_data:
        curve=next((c for c in key_data.animation_data.action.fcurves if 'Jaw and lower lip' in c.data_path),None)
        if curve:
            voice=[curve.evaluate(f) for f in range(6218)]
    return route,voice


def import_fbx(scene,path):
    before=set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path.resolve()))
    imported=set(bpy.data.objects)-before
    actor=next(o for o in imported if o.type=='ARMATURE')
    meshes=[o for o in imported if o.type=='MESH' and any(m.type=='ARMATURE' and m.object==actor for m in o.modifiers)]
    if not meshes:
        raise RuntimeError("The FBX must contain a skinned actor mesh.")
    clip=actor.animation_data.action
    clip.name="Original FBX • Walking Left Turn"
    clip.use_fake_user=True
    source_frame=[round(v) for v in clip.frame_range]
    transform=actor.matrix_world.copy()
    inverse=transform.inverted()
    hips=next(b for b in actor.pose.bones if b.name.rsplit(":",1)[-1]=="Hips")
    bones={b.name.rsplit(":",1)[-1]:b for b in actor.pose.bones}
    recorded=[]
    all_hips=[]
    rest_hips=transform @ hips.bone.head_local
    for f in range(source_frame[0],source_frame[1]+1):
        scene.frame_set(f)
        left=transform @ bones["LeftArm"].head
        right=transform @ bones["RightArm"].head
        side=left-right
        yaw=math.atan2(side.y,side.x)
        hip_world=transform @ hips.matrix
        original_head=hip_world.translation.copy()
        all_hips.append(original_head)
        unturn=Matrix.Rotation(-yaw,4,'Z')
        target=unturn @ hip_world
        target.translation=V((rest_hips.x,rest_hips.y,original_head.z))
        h_basis=hips.bone.matrix_local.inverted()@inverse@target
        orientations={}
        for pb in actor.pose.bones:
            orientations[pb.name]=pb.matrix_basis.to_quaternion()
        orientations[hips.name]=h_basis.to_quaternion()
        recorded.append((h_basis.translation.copy(),orientations))
    distance=(all_hips[-1]-all_hips[0]).xy.length
    actor.animation_data_clear()
    actor.name="Solo performer • Walking Left Turn FBX"
    actor["source"]="Walking Left Turn(2).fbx"
    actor["source_clip_frames"]=len(recorded)
    return actor,meshes,recorded,max(.8,distance),transform


def remove_cast():
    roots=[bpy.data.objects.get(n) for n in ("Singer","Visitor • yellow beanie","Regular A","Regular B")]
    doomed=set()
    def visit(o):
        if o is None:
            return
        doomed.add(o)
        for child in o.children:
            visit(child)
    for old in roots:
        visit(old)
    # Former two-person prop choreography is gone in the solo edit.
    for n in ("Rolling peach","Folded peach sack","Regular's sliding mug","Returning empty peach basket"):
        visit(bpy.data.objects.get(n))
    # This removes only the named project cast and their dependent pieces.
    for o in sorted(doomed,key=lambda o:len(o.children),reverse=False):
        bpy.data.objects.remove(o,do_unlink=True)


def quat_blend(q1,q2,u):
    return q1.slerp(q2,max(0,min(1,u)))


def smooth(u):
    u=min(1,max(0,u))
    return u*u*(3-2*u)


def shot_position(f,route):
    t=(f-1)/FPS
    if WALK_START<=f<=WALK_STOP:
        original,yaw=route[f-1]
        x,y=original.x,original.y
        return V((x,y,walking_surface(x,y)+.012)),yaw,True
    if t<8:
        return V((-9.50,-.45,.176)),.09,False
    if t<16:
        return V((-9.79,-1.17,.173)),math.radians(20),False
    if t<24:
        u=smooth((t-16)/8)
        return V((-9.65,-3.74,.172)).lerp(V((-10.10,-6.05,.084)),u),-.23,True
    if t<199.0:
        return V((-6.63,-2.04,.175)),math.radians(-5),False
    return V((-6.50,-2.48,.174)),math.radians(18),False


def torso_pose(bones,frame):
    time=(frame-1)/FPS
    body={}
    for part in ("Spine1","Spine2","Neck","Head"):
        amount=.036 if part=="Head" else .014
        body[bones[part].name]=Quaternion(V((1,0,0)),amount*math.sin(time*2.4))
    return body


def neutral_pose(bones,transform,base,frame):
    neutral=torso_pose(bones,frame)
    t=(frame-1)/FPS
    # Compose arms-down world aims from the actual FBX bind pose.
    arm_world=transform.to_3x3().normalized()
    for side,d in (("Left",1),("Right",-1)):
        upper=bones[side+"Arm"]
        fore=bones[side+"ForeArm"]
        desired=V((d*.11,-.12,-1))
        main=arm_world@upper.bone.matrix_local.to_3x3().normalized()
        axis=(main@V((0,1,0))).normalized()
        twist=axis.rotation_difference(desired.normalized())
        q=(main.inverted()@twist.to_matrix()@main).to_quaternion()
        neutral[upper.name]=q
        energy=smooth((math.sin(t*2.21+d*.7)+.68)*.60)
        literal=Quaternion(V((0,0,d)),d*(.18+.56*energy))
        swing=quat_blend(base[fore.name],literal,.45)
        neutral[fore.name]=swing
        neutral[bones[side+"Hand"].name]=quat_blend(base[bones[side+"Hand"].name],Quaternion(),.2)
    return neutral


def record_key(curve, pairs):
    curve.keyframe_points.add(len(pairs))
    curve.keyframe_points.foreach_set("co",[value for p in pairs for value in p])
    for k in curve.keyframe_points:
        k.interpolation='LINEAR'
    curve.update()


def bake(scene,actor,transform,clip,stride,route):
    root=bpy.data.objects.new("Solo world path",None)
    scene.collection.objects.link(root)
    root.empty_display_size=.36
    actor.parent=root
    actor.matrix_parent_inverse=Matrix.Identity(4)
    actor.matrix_basis=transform
    root.rotation_mode='XYZ'
    bones={pb.name.rsplit(":",1)[-1]:pb for pb in actor.pose.bones}
    hips=bones["Hips"]
    for pb in actor.pose.bones:
        pb.rotation_mode='QUATERNION'
        pb.location=(0,0,0)
        pb.scale=(1,1,1)
    root_channels=[[] for _ in range(4)]
    motion_quaternions={bone.name:[[] for i in range(4)] for bone in actor.pose.bones}
    root_bone_position=[[] for _ in range(3)]
    last_quat={}
    traveled=0
    former=None
    former_yaw=None
    marks={1,241,481,WALK_START,WALK_STOP,5791,5971,scene.frame_end}
    frames=sorted(set(range(1,scene.frame_end+1,3))|marks)
    still_base=clip[min(4,len(clip)-1)][1]
    for f in frames:
        place,yaw,walking=shot_position(f,route)
        if former is not None and (place-former).xy.length<.45 and walking:
            traveled+=(place-former).xy.length
        former=place
        if former_yaw is not None:
            yaw=former_yaw+math.atan2(math.sin(yaw-former_yaw),math.cos(yaw-former_yaw))
        former_yaw=yaw
        phase=(traveled/(stride*.86))%1
        at=phase*(len(clip)-1)
        i=min(len(clip)-2,int(at))
        ratio=at-i
        left,left_pose=clip[i]
        right,right_pose=clip[i+1]
        if walking:
            h=left.lerp(right,ratio)
            blend={name:quat_blend(left_pose[name],right_pose[name],ratio) for name in left_pose}
            if phase>.91:
                repeat=smooth((phase-.91)/.09)
                h=h.lerp(clip[0][0],repeat)
                blend={name:quat_blend(q,clip[0][1][name],repeat) for name,q in blend.items()}
            # Preserve the native hip swing and fingers. A little upper-body
            # phrasing follows the music's performance rather than the camera.
            t=(f-1)/FPS
            beat=max(0,math.sin(t*1.91)-.44)*.33
            accent=bones["RightForeArm"].name
            blend[accent]=blend[accent]@Quaternion(V((0,0,1)),beat)
            head=bones["Head"].name
            blend[head]=blend[head]@Quaternion(V((0,1,0)),.10*math.sin(t*.76))
        else:
            h=V((0,0,0))
            blend={pb.name:Quaternion() for pb in actor.pose.bones}
            blend.update({name:q for name,q in still_base.items() if "Hand" in name and "Arm" not in name})
            blend.update(neutral_pose(bones,transform,still_base,f))
        for axis in range(3):
            root_channels[axis].append((f,place[axis]))
            root_bone_position[axis].append((f,h[axis]))
        root_channels[3].append((f,yaw))
        for name,q in blend.items():
            if name in last_quat and q.dot(last_quat[name])<0:
                q=-q
            last_quat[name]=q
            for axis in range(4):
                motion_quaternions[name][axis].append((f,q[axis]))
    root_act=bpy.data.actions.new("Solo • village route and café positions")
    root.animation_data_create().action=root_act
    for axis in range(3):
        record_key(root_act.fcurves.new("location",index=axis),root_channels[axis])
    record_key(root_act.fcurves.new("rotation_euler",index=2),root_channels[3])
    pose_action=bpy.data.actions.new("Solo • native FBX walk and gestures")
    actor.animation_data_create().action=pose_action
    for name,components in motion_quaternions.items():
        for i,pairs in enumerate(components):
            path=f'pose.bones["{name}"].rotation_quaternion'
            record_key(pose_action.fcurves.new(path,index=i,action_group=name),pairs)
    for axis in range(3):
        channel=pose_action.fcurves.new(f'pose.bones["{hips.name}"].location',index=axis,action_group=hips.name)
        record_key(channel,root_bone_position[axis])
    return root


def mouth_performance(mesh,voice):
    if mesh.data.users>1:
        mesh.data=mesh.data.copy()
    matrix=mesh.matrix_world.copy()
    inverse=matrix.to_3x3().inverted()
    neutral=mesh.shape_key_add(name="Rest")
    jaw=mesh.shape_key_add(name="Sung syllable opening")
    affected=0
    for i,vertex in enumerate(neutral.data):
        x,y,z=matrix@vertex.co
        if not (-.210<y<-.078 and abs(x)<.082 and 1.416<z<1.555):
            continue
        weight=math.exp(-(x/.047)**4-((z-1.49)/.056)**2)
        weight*=smooth((-y-.075)/.059)
        jaw.data[i].co+=inverse@V((0,-.0018*weight,-.012*weight))
        affected+=1
    if affected<20:
        raise RuntimeError("No matching mouth region was found on the supplied FBX.")
    for f in range(1,len(voice),3):
        jaw.value=max(0,min(.90,voice[f]))
        jaw.keyframe_insert("value",frame=f)
    mesh["singing"]="Approximate motion transferred from the soundtrack envelope"


def make_cameras(scene,route):
    for marker in list(scene.timeline_markers):
        second=(marker.frame-1)/FPS
        if second<24 or second>=193:
            scene.timeline_markers.remove(marker)
    setups=[
        (0,"Solo • café opening",(-10.74,-2.33,1.77),(-9.50,-.45,1.49),45),
        (8,"Solo • café portrait",(-8.62,-2.44,1.67),(-9.79,-1.17,1.54),53),
        (16,"Solo • down the café steps",(-7.97,-7.32,1.56),(-9.82,-5.03,1.0),41),
        (193,"Solo • café reprise",(-5.15,-3.46,1.63),(-6.63,-2.04,1.61),38),
        (199,"Solo • final lines",(-7.70,-3.30,1.65),(-6.50,-2.48,1.67),43),
    ]
    for seconds,name,location,target,lens in setups:
        cam=bpy.data.objects.new(name,bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
        cam.location=location
        cam.rotation_euler=(V(target)-V(location)).to_track_quat('-Z','Y').to_euler()
        cam.data.lens=lens
        scene.timeline_markers.new(name,frame=seconds*FPS+1).camera=cam
    scene.frame_set(1)


def render_watch(scene,folder):
    folder=folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    scene.render.use_persistent_data=True
    scene.render.use_sequencer=False
    scene.render.resolution_x=512
    scene.render.resolution_y=288
    scene.render.resolution_percentage=100
    scene.cycles.samples=2
    scene.cycles.max_bounces=5
    scene.cycles.diffuse_bounces=2
    scene.cycles.glossy_bounces=2
    scene.cycles.use_denoising=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.compression=4
    frames=sorted(set(range(1,scene.frame_end+1,15))|{m.frame for m in scene.timeline_markers if m.camera})
    (folder/"timing.txt").write_text("".join(f"{f}\n" for f in frames))
    for i,f in enumerate(frames):
        name=folder/f"{f:06}.png"
        if name.is_file():
            continue
        pending=folder/f"{f:06}.partial.png"
        scene.frame_set(f)
        scene.render.filepath=str(pending)
        bpy.ops.render.render(write_still=True)
        pending.replace(name)
        print(f"Solo watch-through {i+1}/{len(frames)} at frame {f}",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--fbx",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--watch-frames",type=Path)
    p.add_argument("--watch-only",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    if args.watch_only:
        if not args.watch_frames:
            p.error("--watch-only needs --watch-frames")
        render_watch(scene,args.watch_frames)
        return
    if not args.fbx or not args.output:
        p.error("--fbx and --output are required")
    timing=(scene.frame_start,scene.frame_end,scene.render.fps,scene.render.fps_base)
    route,voice=capture_cast()
    actor,meshes,clip,stride,transform=import_fbx(scene,args.fbx)
    scene.frame_start,scene.frame_end,scene.render.fps,scene.render.fps_base=timing
    scene.frame_set(1)
    for mesh in meshes:
        mouth_performance(mesh,voice)
    remove_cast()
    root=bake(scene,actor,transform,clip,stride,route)
    print(f"Baked {len(clip)} native FBX poses across the full song.",flush=True)
    polish(actor)
    make_cameras(scene,route)
    # The imported mesh is the only visible person, with its original textures.
    scene.render.resolution_x=1920
    scene.render.resolution_y=1080
    scene.render.resolution_percentage=100
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
    if args.watch_frames:
        render_watch(scene,args.watch_frames)


if __name__=="__main__":
    main()
