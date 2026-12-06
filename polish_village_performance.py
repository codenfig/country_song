"""Polish MPFB performances and render a continuous 24 fps walking shot."""
import argparse
from bisect import bisect_left
import math
from pathlib import Path
import random
import re
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from retarget_walking_fbx import aimed, kneepoint, relative_rotation, walking_surface

V=Vector
START,END=721,5790
VIEWS=(2191,2460)

def curve_map(rig):
    return {(c.data_path,c.array_index):c for c in rig.animation_data.action.fcurves}

def smooth(u):
    u=max(0,min(1,u))
    return u*u*(3-2*u)

def replace(curve,records):
    # Bulk insertion avoids rebuilding large action curves a key at a time.
    existing=[(p.co.x,p.co.y) for p in curve.keyframe_points if not START<=p.co.x<=END]
    combined=sorted(existing+records)
    curve.keyframe_points.clear()
    curve.keyframe_points.add(len(combined))
    curve.keyframe_points.foreach_set("co",[v for pair in combined for v in pair])
    for key in curve.keyframe_points:
        key.interpolation='LINEAR'
    curve.update()

def plant_feet(rig,phase_offset):
    if rig.get("walk_source"):
        return
    curves=curve_map(rig)
    records=[]
    progression=[]
    distance=0
    previous=None
    frames=list(range(START,END+1,2))
    if frames[-1]!=END:
        frames.append(END)
    for f in frames:
        root=V(tuple(curves[("location",i)].evaluate(f) for i in range(3)))
        forward=curves[("rotation_euler",2)].evaluate(f)
        if previous is not None:
            distance+=(root-previous).xy.length
        previous=root.copy()
        progression.append(distance)
        records.append((root,forward))
    stride=.96 if phase_offset==0 else .92

    def at_travel(length):
        i=bisect_left(progression,length)
        if i==0 or i==len(progression):
            root,yaw=records[0 if i==0 else -1]
            diff=length-progression[0 if i==0 else -1]
            forward=V((math.sin(yaw),-math.cos(yaw),0))
            return root+forward*diff,yaw
        a,pa=records[i-1]
        b,pb=records[i]
        weight=(length-progression[i-1])/max(.00001,progression[i]-progression[i-1])
        return a.lerp(b,weight),pa+(pb-pa)*weight

    def anchor(length,side):
        center,yaw=at_travel(length)
        axis=V((math.cos(yaw),math.sin(yaw),0))
        pos=center+axis*side*.123
        pos.z=walking_surface(pos.x,pos.y)+.110
        return pos

    feet=[[],[]]
    duty=.61
    for tr in progression:
        for d,side in enumerate((1,-1)):
            ph=phase_offset+d*.5
            turns=tr/stride+ph
            cycle=math.floor(turns)
            fraction=turns-cycle
            planted_at=(cycle-ph)*stride
            a=anchor(planted_at+stride*duty*.49,side)
            if fraction<=duty:
                feet[d].append((a,True,0.0))
            else:
                b=anchor(planted_at+stride+stride*duty*.49,side)
                u=(fraction-duty)/(1-duty)
                lifted=a.lerp(b,smooth(u))
                lifted.z+=.094*math.sin(math.pi*u)**1.25
                feet[d].append((lifted,False,.21*math.sin(2*math.pi*u)))
    legs=[]
    hip_rest=rig.data.bones["hips"].matrix_local
    for side in ("L","R"):
        legs.append(tuple(rig.data.bones[f"{bone}.{side}"] for bone in ("thigh","shin","foot")))
    height=[]
    for i,(root,yaw) in enumerate(records):
        floor=walking_surface(root.x,root.y)
        rot=Matrix.Rotation(yaw,3,'Z')
        ground=floor-.048+.011*math.cos((progression[i]/stride+phase_offset)*4*math.pi)
        for d,(upper,lower,shoe) in enumerate(legs):
            p,contact,_=feet[d][i]
            if not contact:
                continue
            dx=(p-(root+rot@upper.head_local)).xy.length
            allowed=(upper.length+lower.length)*.992
            vertical=math.sqrt(max(.34,allowed*allowed-dx*dx))
            ground=min(ground,p.z-upper.head_local.z+vertical)
        height.append(max(floor-.132,ground))
    replace(curves[("location",2)],list(zip(frames,height)))
    maxima=[]
    for d,bones in enumerate(legs):
        upper,lower,shoe=bones
        r0,r1,r2=(b.matrix_local for b in bones)
        track=[[[] for i in range(3)] for j in range(3)]
        for i,(root,yaw) in enumerate(records):
            root=root.copy()
            root.z=height[i]
            rot=Matrix.Rotation(yaw,3,'Z')
            p,contact,pitch=feet[d][i]
            target=rot.transposed()@(p-root)
            knee,ankle=kneepoint(upper.head_local,target,upper.length,lower.length,
                                 V((.05 if d==0 else -.05,-1,0)))
            if contact:
                maxima.append((ankle-target).length)
            u=aimed(r0,upper.head_local,knee-upper.head_local)
            l=aimed(r1,knee,ankle-knee)
            foot=aimed(r2,ankle,V((0,-.15,-.04+pitch*.14)))
            values=(relative_rotation(r0,hip_rest,hip_rest,u),
                    relative_rotation(r1,r0,u,l),
                    relative_rotation(r2,r1,l,foot))
            for j,value in enumerate(values):
                for axis in range(3):
                    track[j][axis].append((frames[i],value[axis]))
        for j,bone in enumerate(bones):
            for axis in range(3):
                replace(curves[(f'pose.bones["{bone.name}"].rotation_euler',axis)],track[j][axis])
    rig["rebuild_grounding"]="World-space sole anchors and a lifted swing phase"
    rig["stance_reach_median_m"]=sorted(maxima)[len(maxima)//2]
    print(f"{rig.name}: {len(maxima)} stance poses solved; "
          f"median reach correction {rig['stance_reach_median_m']:.4f} m",flush=True)


def hair_material(name,tone):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    m.diffuse_color=(*tone,1)
    nodes=m.node_tree.nodes
    links=m.node_tree.links
    shader=nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=(*tone,1)
    shader.inputs["Roughness"].default_value=.48
    noise=nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value=155
    bump=nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value=.00042
    bump.inputs["Strength"].default_value=.24
    links.new(noise.outputs["Fac"],bump.inputs["Height"])
    links.new(bump.outputs[0],shader.inputs["Normal"])
    return m


def attach_head(ob,rig):
    head=rig.data.bones["head"]
    ob.parent=rig
    ob.parent_type='BONE'
    ob.parent_bone=head.name
    ob.matrix_parent_inverse=(head.matrix_local@Matrix.Translation((0,head.length,0))).inverted()


def sculpt_bob(scene,rig):
    rng=random.Random(228)
    for ob in rig.children:
        name=re.sub(r"\.\d{3}$","",ob.name)
        if name in ("Bob curl","Side swept fringe","Rounded bob back"):
            ob.hide_render=True
            ob.hide_viewport=True
    near_black=hair_material("Bob • soft dark-brown keratin",(.028,.016,.011))
    mid=hair_material("Bob • warm brown strands",(.056,.031,.018))
    shine=hair_material("Bob • amber strands",(.085,.048,.028))

    def point(angle,u,offset=0):
        # A widened lower bob with irregular tapered ends.
        profile=math.sin((.43+.57*u)*math.pi*.89)
        radius=.079+.030*profile+.005*math.sin(angle*3)*u
        twist=angle+.07*u+.09*math.sin(angle*2)*u*u
        x=(radius+offset)*math.cos(twist)
        y=.031+(radius*1.02+offset)*math.sin(twist)
        drop=.17+.025*max(0,math.sin(angle))+.006*math.cos(angle*11)
        z=1.621-drop*u+.004*math.sin(angle*5)*u
        return V((x,y,z))

    # The forward opening preserves the eyes, cheeks and mouth in front views.
    start,end=-.49,math.pi+.49
    nz,na=13,47
    coords=[point(start+(end-start)*a/(na-1),j/(nz-1)) for j in range(nz) for a in range(na)]
    faces=[(j*na+i,j*na+i+1,(j+1)*na+i+1,(j+1)*na+i)
           for j in range(nz-1) for i in range(na-1)]
    mesh=bpy.data.meshes.new("Shaped bob hair volume")
    mesh.from_pydata(coords,[],faces)
    mesh.update()
    cap=bpy.data.objects.new(mesh.name,mesh)
    scene.collection.objects.link(cap)
    mesh.materials.append(near_black)
    for poly in mesh.polygons:
        poly.use_smooth=True
    attach_head(cap,rig)

    data=bpy.data.curves.new("Bob • fine strands",'CURVE')
    data.dimensions='3D'
    data.resolution_u=5
    data.bevel_resolution=1
    data.bevel_depth=.00065
    for mat in (near_black,mid,shine):
        data.materials.append(mat)
    for i in range(920):
        angle=rng.uniform(start,end)
        top=rng.uniform(0,.12)
        bottom=rng.uniform(.89,1.04)
        offset=rng.uniform(.0006,.0057)
        spline=data.splines.new("BEZIER")
        spline.bezier_points.add(4)
        spline.material_index=(2 if i%31==0 else 1 if i%7==0 else 0)
        for j,pt in enumerate(spline.bezier_points):
            u=top+(bottom-top)*j/4
            pt.co=point(angle+math.sin(i*1.72)*.025*u,u,offset)
            pt.handle_left_type=pt.handle_right_type='AUTO'
            pt.radius=.24 if j==4 else .58 if j==3 else .84
    # A subtle diagonal fringe replaces the thick individual forehead pieces.
    for i in range(210):
        strand=data.splines.new('BEZIER')
        strand.bezier_points.add(3)
        strand.material_index=1 if i%9==0 else 0
        if i<151:
            w=(i%151)/150
            anchors=[(-.065+w*.125,-.026,1.616),(-.056+w*.124,-.061,1.602),
                     (-.088+w*.084,-.087,1.580),(-.109+w*.083,-.079,1.549+.015*w)]
        else:
            w=(i-151)/58
            anchors=[(.036+w*.029,-.023,1.617),(.054+w*.033,-.058,1.597),
                     (.077+w*.025,-.074,1.570),(.09+w*.012,-.061,1.549+.012*w)]
        for j,(pt,p) in enumerate(zip(strand.bezier_points,anchors)):
            pt.co=V(p)+V((0,-rng.uniform(0,.0024),rng.uniform(-.0015,.0015)))
            pt.handle_left_type=pt.handle_right_type='AUTO'
            pt.radius=.21 if j==3 else .84
    strands=bpy.data.objects.new(data.name,data)
    scene.collection.objects.link(strands)
    attach_head(strands,rig)


def walk_shot(scene,singer,visitor):
    cam=bpy.data.objects["Meadow • traveling side view"]
    cam.data.lens=36
    cam.animation_data_clear()
    cam.rotation_mode='QUATERNION'
    start,finish=VIEWS
    keyframes=list(range(start,finish+1,5))
    if keyframes[-1]!=finish:
        keyframes.append(finish)
    for f in keyframes:
        scene.frame_set(f)
        midpoint=(singer.location+visitor.location)*.5
        forward=V((math.sin(singer.rotation_euler.z),-math.cos(singer.rotation_euler.z),0))
        right=V((forward.y,-forward.x,0))
        u=(f-start)/(finish-start)
        cam.location=midpoint+forward*(3.22-1.55*smooth(u))+right*(2.85+.96*smooth(u))+V((0,0,1.48))
        target=midpoint+V((0,0,.95))
        cam.rotation_quaternion=(target-cam.location).to_track_quat('-Z','Y')
        cam.keyframe_insert("location",frame=f)
        cam.keyframe_insert("rotation_quaternion",frame=f)
    for curve in cam.animation_data.action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation='LINEAR'


def capture(scene,folder,samples):
    scene.render.use_persistent_data=True
    scene.render.use_sequencer=False
    scene.render.resolution_x=960
    scene.render.resolution_y=540
    scene.render.resolution_percentage=100
    scene.cycles.samples=samples
    scene.cycles.use_denoising=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.compression=4
    folder.mkdir(parents=True,exist_ok=True)
    for i in range(96):
        dest=folder/f"{i:04}.png"
        if dest.is_file():
            continue
        time=74.5+i/24
        f=1+time*30
        scene.frame_set(int(f),subframe=f-int(f))
        scene.render.filepath=str(dest.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Polished walking shot {i+1}/96",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--output",type=Path)
    p.add_argument("--frames",type=Path)
    p.add_argument("--samples",type=int,default=5)
    p.add_argument("--capture-only",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    if not args.capture_only:
        if not args.output:
            p.error("--output is required when polishing the project")
        singer=bpy.data.objects["Singer"]
        visitor=bpy.data.objects["Visitor • yellow beanie"]
        plant_feet(singer,0)
        plant_feet(visitor,.29)
        sculpt_bob(scene,visitor)
        walk_shot(scene,singer,visitor)
        scene.frame_set(1)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
    if args.frames:
        capture(scene,args.frames,args.samples)


if __name__=="__main__":
    main()
