"""Retarget the supplied Mixamo turn to the walking edit and lock foot contacts."""
import argparse
import math
from pathlib import Path
import statistics
import sys

import bpy
from mathutils import Matrix, Vector

V = Vector
FPS = 30
WALK_START = 721
WALK_END = 5790


def curves(action):
    return {(c.data_path,c.array_index):c for c in action.fcurves}


def extract_clip(scene, path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path.resolve()))
    imported = set(bpy.data.objects)-before
    rig = next(obj for obj in imported if obj.type=='ARMATURE')
    source = rig.animation_data.action
    first,last = [round(x) for x in source.frame_range]
    if last-first < 20:
        raise ValueError("Expected a full walking cycle in the FBX")
    pelvis, positions, ankles = [], [], []
    bones = {b.name.rsplit(":",1)[-1]:b for b in rig.pose.bones}
    for f in range(first,last+1):
        scene.frame_set(f)
        def head(name):
            return rig.matrix_world@bones[name].head
        hip=head("Hips")
        lateral=head("LeftArm")-head("RightArm")
        lateral.z=0
        lateral.normalize()
        front=V((lateral.y,-lateral.x,0))
        row=[]
        heels=[]
        symbols=[]
        for side in ("Left","Right"):
            ankle=head(side+"Foot")
            toe=head(side+"ToeBase")
            heels.append(ankle)
            relative=ankle-hip
            row.append(V((relative.dot(lateral),-relative.dot(front),ankle.z)))
            symbols.append((toe.z-ankle.z)/max(.09,(toe-ankle).length))
        pelvis.append(hip)
        ankles.append(heels)
        positions.append((row,symbols))
    contact=[]
    for i,heels in enumerate(ankles):
        flags=[]
        for d,p in enumerate(heels):
            prev=ankles[max(0,i-1)][d]
            after=ankles[min(len(ankles)-1,i+1)][d]
            travel=(after-prev).xy.length
            low=min(a[d].z for a in ankles)
            flags.append(travel<.10 and p.z<low+.045)
        contact.append(flags)
    source.name="FBX source • Walking Left Turn (1)"
    source.use_fake_user=True
    for obj in imported:
        bpy.data.objects.remove(obj,do_unlink=True)
    print("FBX ankle positions and stance intervals extracted.",flush=True)
    return {
        "samples":positions,
        "contact":contact,
        "stride":(pelvis[-1]-pelvis[0]).xy.length,
        "heights":[min(a[d].z for a in ankles) for d in (0,1)],
        "offsets":[statistics.mean(p[0][d].x for p in positions) for d in (0,1)],
    }


def interpolate_clip(clip,cycle,d):
    phase=cycle%1
    sample=phase*(len(clip["samples"])-1)
    i=min(len(clip["samples"])-2,int(sample))
    blend=sample-i
    a,sa=clip["samples"][i]
    b,sb=clip["samples"][i+1]
    p=a[d].lerp(b[d],blend)
    pitch=sa[d]+(sb[d]-sa[d])*blend
    # Match the source cycle endpoints without flattening the planted portion.
    if phase>.89:
        factor=(phase-.89)/.11
        p=p.lerp(clip["samples"][0][0][d],factor*factor*(3-2*factor))
    return p,pitch,clip["contact"][round(sample)][d]


def lock_steps(rows):
    locked=[row[0].copy() for row in rows]
    stance=[False]*len(rows)
    i=0
    while i<len(rows):
        if not rows[i][1]:
            i+=1
            continue
        j=i+1
        while j<len(rows) and rows[j][1]:
            j+=1
        if j-i>=3:
            anchor=rows[(i+j-1)//2][0]
            for k in range(i,j):
                locked[k]=anchor.copy()
                stance[k]=True
            for k in range(1,5):
                weight=(5-k)/5
                for index in (i-k,j-1+k):
                    if 0<=index<len(rows) and not rows[index][1]:
                        locked[index]=locked[index].lerp(anchor,weight*weight*.78)
        i=j
    return locked,stance


def kneepoint(hip,target,upper,lower,guide):
    delta=target-hip
    norm=delta.normalized()
    distance=max(.025,min(upper+lower-.001,delta.length))
    along=(distance**2+upper**2-lower**2)/(2*distance)
    outward=guide-norm*guide.dot(norm)
    outward.normalize()
    height=math.sqrt(max(0,upper**2-along**2))
    return hip+norm*along+outward*height,hip+norm*distance


def aimed(rest,origin,direction):
    rest_y=rest.to_3x3()@V((0,1,0))
    rot=rest_y.rotation_difference(direction.normalized()).to_matrix()@rest.to_3x3()
    mat=rot.to_4x4()
    mat.translation=origin
    return mat


def relative_rotation(rest, parent_rest, parent_pose, desired):
    return ((parent_rest.inverted()@rest).inverted()@parent_pose.inverted()@desired).to_euler()


def replace_curve_region(curve, records):
    for key in list(curve.keyframe_points)[::-1]:
        if WALK_START<=key.co.x<=WALK_END:
            curve.keyframe_points.remove(key,fast=True)
    for f,v in records:
        key=curve.keyframe_points.insert(f,v,options={'FAST'})
        key.interpolation='LINEAR'
    curve.update()


def walking_surface(x,y):
    river=-15+1.9*math.sin(x*.086)
    if abs(x-7.4)<1.52 and abs(y-river)<4.95:
        return .42+1.13*max(0,1-(abs(y-river)/4.9)**2)
    if -16<y<17 and abs(x)<20:
        return .076
    edge=min(1,max(0,max(abs(x)-20,y-17,-y-17)/10))
    terrain=-.08+edge*(.75*math.sin(x*.115)*math.sin(y*.11)+.46*math.cos(y*.14))
    gap=abs(y-river)
    if abs(x-7.4)<1.52 and 4.95<=gap<5.95:
        terrain+=(.42-terrain)*(5.95-gap)
    return terrain+.026


def animate(rig, clip, offset):
    data=curves(rig.animation_data.action)
    first,last=WALK_START,WALK_END
    runs=[]
    footsteps=[[],[]]
    traveled=0
    previous=None
    stride=max(.85,min(1.32,clip["stride"]*.71))
    for f in range(first,last+1):
        root=V(tuple(data[("location",axis)].evaluate(f) for axis in range(3)))
        yaw=data[("rotation_euler",2)].evaluate(f)
        rot=Matrix.Rotation(yaw,3,'Z')
        if previous is not None:
            traveled+=(root-previous).xy.length
        previous=root
        phase=traveled/stride+offset
        floor=walking_surface(root.x,root.y)
        root.z=floor-.043+.010*math.sin(phase*4*math.pi)
        runs.append((root,rot,phase))
        for d,side in enumerate((1,-1)):
            p,pitch,stance=interpolate_clip(clip,phase,d)
            ankle=V((side*.132+(p.x-clip["offsets"][d])*.55,max(-.34,min(.34,p.y*.61)),0))
            world=root+rot@ankle
            world.z=walking_surface(world.x,world.y)+.111+max(0,p.z-clip["heights"][d])*.60
            footsteps[d].append((world,stance,pitch))
    references=[lock_steps(rows) for rows in footsteps]
    # Lower the pelvis only as far as needed to stay within reach of planted
    # feet, while keeping the footprint fixed on the path or bridge.
    for i,(root,rot,phase) in enumerate(runs):
        floor=walking_surface(root.x,root.y)
        for d,side in enumerate(("L","R")):
            anchors,contacts=references[d]
            if not contacts[i]:
                continue
            hip=rig.data.bones["thigh."+side]
            shin=rig.data.bones["shin."+side]
            delta=anchors[i]-(root+rot@hip.head_local)
            maximum=(hip.length+shin.length)*.989
            reach=math.sqrt(max(.30,maximum**2-delta.xy.length**2))
            root.z=max(floor-.113,min(root.z,anchors[i].z-hip.head_local.z+reach))
    replace_curve_region(data[("location",2)],[(i+first,row[0].z) for i,row in enumerate(runs)])
    for d,side in enumerate(("L","R")):
        bones=[rig.data.bones[f"{part}.{side}"] for part in ("thigh","shin","foot")]
        upper,lower,shoe=bones
        # Invert the full pose chain rather than adding rotations to the robot walk.
        hip=upper.head_local
        hip_rest=rig.data.bones["hips"].matrix_local
        rest0,rest1,rest2=(b.matrix_local for b in bones)
        points=references[d][0]
        contacts=references[d][1]
        result=[[[] for _ in range(3)] for _ in range(3)]
        for i,(world_root,rot,phase) in enumerate(runs):
            foot=rot.transposed()@(points[i]-world_root)
            bend=V((.06 if side=="L" else -.06,-1,0))
            knee,foot=kneepoint(hip,foot,upper.length,lower.length,bend)
            upper_pose=aimed(rest0,hip,knee-hip)
            lower_pose=aimed(rest1,knee,foot-knee)
            pitch=footsteps[d][i][2]
            direction=V((0,-.15,-.04 if contacts[i] else -.04+max(-.045,min(.045,pitch*.072+.018))))
            shoe_pose=aimed(rest2,foot,direction)
            angles=(relative_rotation(rest0,hip_rest,hip_rest,upper_pose),
                    relative_rotation(rest1,rest0,upper_pose,lower_pose),
                    relative_rotation(rest2,rest1,lower_pose,shoe_pose))
            for j,angle in enumerate(angles):
                for axis,val in enumerate(angle):
                    result[j][axis].append((i+first,val))
        for j,bone in enumerate(bones):
            for axis in range(3):
                replace_curve_region(data[(f'pose.bones["{bone.name}"].rotation_euler',axis)], result[j][axis])
        planted=sum(contacts)
        if planted<len(contacts)*.15:
            raise RuntimeError(f"Too few stable foot contacts for {rig.name}, {side}")
        print(f"{rig.name} {side}: {planted} planted-foot frames.",flush=True)
    rig["walk_source"]="Walking Left Turn (1).fbx • source ankle tracking and planted-foot IK"


def improve_meadow_camera(scene):
    camera=bpy.data.objects["Meadow • traveling side view"]
    camera.data.lens=34
    camera.animation_data_clear()
    rig=bpy.data.objects["Singer"]
    visitor=bpy.data.objects["Visitor • yellow beanie"]
    a,b=73*30+1,82*30
    for f in sorted(set(range(a,b+1,4))|{b}):
        scene.frame_set(f)
        middle=(rig.location+visitor.location)*.5
        yaw=rig.rotation_euler.z
        direction=V((math.sin(yaw),-math.cos(yaw),0))
        right=V((direction.y,-direction.x,0))
        point=middle+right*3.32+direction*2.05+V((0,0,1.39))
        target=middle+V((0,0,.89))
        camera.location=point
        camera.rotation_quaternion=(target-point).to_track_quat('-Z','Y')
        camera.keyframe_insert("location",frame=f)
        camera.keyframe_insert("rotation_quaternion",frame=f)
    for curve in camera.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation='LINEAR'


def preview(scene, folder):
    folder.mkdir(parents=True,exist_ok=True)
    scene.render.use_persistent_data=True
    scene.render.use_sequencer=False
    scene.render.resolution_x=720
    scene.render.resolution_y=406
    scene.render.resolution_percentage=100
    scene.cycles.samples=7
    scene.cycles.use_denoising=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.compression=5
    # Render all 30 native frames each second so the footfall is visible.
    for i in range(66):
        target=folder/f"{i:04}.png"
        if target.exists():
            continue
        scene.frame_set(74*30+i+1)
        scene.render.filepath=str(target.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Walking review frame {i+1}/66",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--fbx",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--preview-frames",type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    before_timing=(scene.render.fps,scene.render.fps_base,scene.frame_start,scene.frame_end)
    clip=extract_clip(scene,args.fbx)
    scene.render.fps,scene.render.fps_base,scene.frame_start,scene.frame_end=before_timing
    for name,phase in (("Singer",0),("Visitor • yellow beanie",.31)):
        animate(bpy.data.objects[name],clip,phase)
    improve_meadow_camera(scene)
    scene.frame_set(1)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
    if args.preview_frames:
        preview(scene,args.preview_frames)


if __name__=="__main__":
    main()
