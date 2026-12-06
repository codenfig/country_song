"""Create the walking-led edit with fitted clothing and tracking cameras."""
import argparse
import bisect
import math
import re
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

V = Vector
FPS = 30
PI = math.pi
START, FINISH = 24, 193
ROUTE = [
    (24,-9.90,-4.65), (34,-3.65,-6.7), (45,7.4,-8.8),
    (57,7.4,-19.35), (69,15.9,-22.0), (80,23.25,-19.55),
    (90,21.1,-24.4), (100,12.5,-23.8), (106,7.4,-19.4),
    (118,7.4,-8.85), (128,14.25,-4.9), (139,17.1,3.65),
    (149,18.05,7.1), (161,11.6,7.7), (172,1.5,7.0),
    (184,-2.95,2.15), (193,-9.65,-4.65),
]
# Angles use the direction of travel as zero.
SHOTS = [
    (24,"Leaving Peach & Pine","side",-72,4.3,1.7,39),
    (33,"Cobbled lane • front","front",18,3.3,1.55,47),
    (42,"Arrival at the bridge","rear",163,5.3,2.55,34),
    (48,"Stone bridge • downstream side","side",-92,5.2,2.4,37),
    (55,"River crossing • high angle","high",132,7.3,5.7,34),
    (63,"Riverbank trail","front",21,3.75,1.50,43),
    (73,"Meadow • traveling side view","side",88,4.7,1.6,38),
    (82,"Alpine paths • overhead","top",30,2.7,12.0,35),
    (90,"Trees and mountains • rear follow","rear",162,6.2,2.7,31),
    (99,"Walking duet • front close-up","front",-20,3.25,1.57,49),
    (109,"Crossing back • opposite bank","side",92,5.4,2.0,38),
    (121,"Market approach • overhead","top",-30,3.1,10.5,32),
    (130,"Village road • moving portrait","side",68,3.8,2.15,42),
    (140,"Shops • side tracking","side",89,4.55,1.75,40),
    (150,"Cottage lane • rear follow","rear",-159,5.6,2.45,34),
    (160,"Open square • crane view","high",85,5.5,8.4,36),
    (171,"Church road • walking two-shot","front",18,3.8,1.6,43),
    (182,"Back to the café","top",178,1.3,8.8,38),
]
times = [p[0] for p in ROUTE]


def frame(time):
    return round(time*FPS)+1


def ground(x,y):
    river = -15+1.9*math.sin(x*.086)
    if abs(x-7.4)<1.52 and abs(y-river)<4.95:
        return .42+1.13*max(0,1-(abs(y-river)/4.9)**2)
    if -16 < y < 17 and abs(x)<20:
        return .076
    factor=min(1,max(0,max(abs(x)-20,y-17,-y-17)/10))
    terrain=-.08+factor*(.75*math.sin(x*.115)*math.sin(y*.11)+.46*math.cos(y*.14))
    river_dist=abs(y-river)
    if abs(x-7.4)<1.52 and 4.95<=river_dist<5.95:
        terrain=terrain+(.42-terrain)*(5.95-river_dist)
    return terrain+.026


def location(time):
    time=min(FINISH,max(START,time))
    i=max(0,min(len(ROUTE)-2,bisect.bisect_right(times,time)-1))
    a=V(ROUTE[i][1:])
    b=V(ROUTE[i+1][1:])
    span=times[i+1]-times[i]
    u=(time-times[i])/span
    tangent=b-a
    # Keep the center line exact on both bridge crossings.
    if a.x==b.x==7.4:
        return a.lerp(b,u)
    if i>0:
        before=V(ROUTE[i-1][1:])
        m0=(b-before)*.24 if abs(a.x-7.4)>.03 else tangent*.50
    else:
        m0=tangent*.55
    if i+2<len(ROUTE):
        after=V(ROUTE[i+2][1:])
        m1=(after-a)*.24 if abs(b.x-7.4)>.03 else tangent*.50
    else:
        m1=tangent*.55
    point=a*(2*u**3-3*u**2+1)+m0*(u**3-2*u**2+u)+b*(-2*u**3+3*u**2)+m1*(u**3-u**2)
    if time<29:
        departure=max(0,min(1,(time-START)/5))
        point.y-=.93*(1-departure*departure*(3-2*departure))
    return point


def heading(time):
    vector=location(time+.10)-location(time-.10)
    return vector.normalized() if vector.length>.0001 else V((1,0))


def directional_time(marker):
    return (marker.frame-1)/FPS


def fabric(name, rgb, scale=155):
    material=bpy.data.materials.new(name)
    material.diffuse_color=(*rgb,1)
    material.use_nodes=True
    nodes=material.node_tree.nodes
    links=material.node_tree.links
    shader=nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=(*rgb,1)
    shader.inputs["Roughness"].default_value=.74
    shader.inputs["Sheen Weight"].default_value=.19
    noise=nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value=scale
    coords=nodes.new("ShaderNodeTexCoord")
    bump=nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=.23
    bump.inputs["Distance"].default_value=.0014
    links.new(coords.outputs["Object"],noise.inputs["Vector"])
    links.new(noise.outputs["Fac"],bump.inputs["Height"])
    links.new(bump.outputs["Normal"],shader.inputs["Normal"])
    return material


def garment(scene, rig, name, stations, material):
    radial=32
    points=[]
    weights=[]
    for center,rx,ry,rotation,bones in stations:
        points.extend(V(center)+rotation@V((rx*math.cos(2*PI*i/radial),ry*math.sin(2*PI*i/radial),0))
                      for i in range(radial))
        weights.extend([bones]*radial)
    layers=len(stations)
    faces=[(j*radial+i,j*radial+(i+1)%radial,(j+1)*radial+(i+1)%radial,(j+1)*radial+i)
           for j in range(layers-1) for i in range(radial)]
    faces.extend((tuple(reversed(range(radial))),tuple(range((layers-1)*radial,layers*radial))))
    data=bpy.data.meshes.new(name)
    data.from_pydata(points,[],faces)
    data.update()
    data.materials.append(material)
    ob=bpy.data.objects.new(name,data)
    scene.collection.objects.link(ob)
    ob.parent=rig
    groups={b:ob.vertex_groups.new(name=b) for b in sorted({b for wd in weights for b in wd})}
    for i,wd in enumerate(weights):
        for b,w in wd.items():
            groups[b].add([i],w,'REPLACE')
    for face in data.polygons:
        face.use_smooth=True
    subsurf=ob.modifiers.new("Tailored contours","SUBSURF")
    subsurf.levels=1
    subsurf.render_levels=1
    modifier=ob.modifiers.new("Weighted sleeve and leg joints","ARMATURE")
    modifier.object=rig
    modifier.use_deform_preserve_volume=True
    return ob


def tailored_costume(scene,rig,is_visitor):
    shirt=fabric(rig.name+" • woven cotton",(.80,.43,.038) if is_visitor else (.078,.18,.185))
    trouser=fabric(rig.name+" • woven trousers",(.42,.365,.257) if is_visitor else (.042,.069,.098))
    skin_mat=bpy.data.materials.get(rig.name+" neck tone")
    idrot=V((0,0,1)).to_track_quat('Z','Y').to_matrix()
    for obj in rig.children:
        name=re.sub(r"\.\d{3}$","",obj.name)
        if name in ("upper","fore","thigh","shin","Bare knee","Shorts or trousers waist","Café apron","Apron neck strap") or name.endswith(" shirt"):
            obj.hide_render=True
            obj.hide_viewport=True
    torso=[(.76,.148,.087),(.80,.184,.106),(.88,.183,.106),(.98,.172,.102), (1.07,.184,.104),
           (1.18,.210,.110),(1.25,.199,.094),(1.278,.157,.085),(1.302,.090,.062),(1.317,.066,.054)]
    garment(scene,rig,"Fitted cotton shirt",[((0,0,z),x,y,idrot,{"chest":1}) for z,x,y in torso],shirt)
    collar=fabric(rig.name+" • collar piping",(.51,.25,.022) if is_visitor else (.042,.095,.097))
    garment(scene,rig,"Neckline binding",[((0,0,z),x,y,idrot,{"chest":1}) for z,x,y in
            ((1.295,.085,.065),(1.303,.079,.061),(1.313,.068,.055),(1.315,.064,.052))],collar)
    garment(scene,rig,"Waist and seat",[((0,.005,z),x,y,idrot,{"hips":1}) for z,x,y in
            ((.724,.138,.087),(.775,.181,.105),(.835,.181,.107),(.876,.155,.087))],trouser)
    for side in ("L","R"):
        upper,fore,hand=(rig.data.bones[f"{part}.{side}"] for part in ("upper","fore","hand"))
        thigh,shin,foot=(rig.data.bones[f"{part}.{side}"] for part in ("thigh","shin","foot"))
        stations=[]
        ab=(fore.head_local-upper.head_local).to_track_quat('Z','Y').to_matrix()
        fore_dx=(hand.head_local-fore.head_local).to_track_quat('Z','Y').to_matrix()
        for t,r1,r2 in ((-.22,.050,.048),(-.04,.065,.061),(.20,.067,.057),(.46,.061,.052),(.64,.053,.046),(.72,.051,.043)):
            anchor=upper.head_local.lerp(fore.head_local,t)
            anchor.x*=.88+.12*max(0,t)/.73
            wg=min(1,max(0,(t+.21)/.47))
            weights={upper.name:wg,"chest":1-wg}
            stations.append((anchor,r1,r2,ab,weights))
        garment(scene,rig,"Tailored short sleeve",stations,shirt)
        stations=[]
        for t,r1,r2 in ((.64,.050,.042),(.82,.048,.040),(1,.046,.041)):
            weights={upper.name:1} if t<.8 else {upper.name:.58,fore.name:.42}
            stations.append((upper.head_local.lerp(fore.head_local,t),r1,r2,ab,weights))
        for t,r1,r2 in ((.19,.050,.043),(.44,.046,.039),(.74,.036,.030),(.99,.027,.023)):
            stations.append((fore.head_local.lerp(hand.head_local,t),r1,r2,fore_dx,{fore.name:1}))
        garment(scene,rig,"Continuous anatomical forearm",stations,skin_mat)
        stations=[]
        a=(shin.head_local-thigh.head_local).to_track_quat('Z','Y').to_matrix()
        b=(foot.head_local-shin.head_local).to_track_quat('Z','Y').to_matrix()
        for t,r1,r2 in ((-.11,.102,.090),(.09,.098,.087),(.34,.087,.072),(.62,.072,.065),
                         (.85,.065,.056),(1,.064,.052)):
            weight=0 if t<.8 else .20 if t<1 else .5
            wd={thigh.name:1-weight,shin.name:weight} if weight else {thigh.name:1}
            stations.append((thigh.head_local.lerp(shin.head_local,t),r1,r2,a,wd))
        for t,r1,r2 in ((.16,.063,.055),(.37,.064,.052),(.6,.052,.044),(.85,.041,.034),(.98,.038,.031)):
            stations.append((shin.head_local.lerp(foot.head_local,t),r1,r2,b,{shin.name:1}))
        garment(scene,rig,"Continuous tapered trouser leg",stations,trouser)


def clear_interval(action, a, b):
    for curve in action.fcurves:
        for key in reversed(list(curve.keyframe_points)):
            if a<=key.co.x<=b:
                curve.keyframe_points.remove(key, fast=True)
        curve.update()


def walking_performance(rig, visitor):
    action=rig.animation_data.action
    mapping={(c.data_path,c.array_index):c for c in action.fcurves}
    pose_paths=[p for p in mapping if p[0].endswith(".rotation_euler")]
    a, b=frame(START),frame(FINISH)-1
    # Sample the FBX-derived walk already baked onto the character before editing it.
    gait_frames=37
    sample_start=frame(67.30 if visitor else 67.08)
    template={path:[mapping[path].evaluate(sample_start+i) for i in range(gait_frames+1)]
              for path in pose_paths}
    # Preserve the table performance by moving its original tail to the new end.
    tail_source=frame(173)
    tail_out=frame(FINISH)
    tail_span=scene.frame_end-tail_out
    tail_old_span=scene.frame_end-tail_source
    tail=[(f,{path:c.evaluate(tail_source+(f-tail_out)/tail_span*tail_old_span)
              for path,c in mapping.items()})
          for f in range(tail_out,scene.frame_end+1,5)]
    clear_interval(action,a,scene.frame_end)
    bias=.55 if visitor else -.32
    unwrapped=None
    distance=0
    previous=None
    for f in sorted(set(range(a,b+1,4))|{b}):
        t=(f-1)/FPS
        xy=location(t)
        d=heading(t)
        side=V((-d.y,d.x))
        xy=xy+side*bias+d*(.31 if visitor else -.18)
        if previous is not None:
            distance+=(xy-previous).length
        previous=xy
        stride=(distance/(1.13 if visitor else 1.26)+(.18 if visitor else 0))%1
        sample=stride*gait_frames
        i=min(gait_frames-1,int(sample))
        blend=sample-i
        end_smooth=min(1,stride*10,(1-stride)*10)
        elevation=ground(xy.x,xy.y)+.018+.022*math.sin(stride*4*PI)
        yaw=math.atan2(d.x,-d.y)
        if unwrapped is not None:
            yaw=unwrapped+math.atan2(math.sin(yaw-unwrapped), math.cos(yaw-unwrapped))
        unwrapped=yaw
        position=(xy.x,xy.y,elevation)
        rotation=(0,0,yaw)
        for axis in range(3):
            mapping[("location",axis)].keyframe_points.insert(f,position[axis],options={'FAST'})
        mapping[("rotation_euler",2)].keyframe_points.insert(f,rotation[2],options={'FAST'})
        for path in pose_paths:
            vals=template[path]
            value=vals[i]*(1-blend)+vals[i+1]*blend
            if stride>.9:
                value=value*end_smooth+vals[0]*(1-end_smooth)
            if 'head' in path[0]:
                if path[1]==0:
                    value=.07*math.sin(t*4.2)+.042*math.sin(t*8.0)
                if path[1]==2:
                    value=(.23 if visitor else -.18)*max(0,math.sin(t*.53))+.055*math.sin(t*2)
            # Gesture with the free hand while singing. Keep the opposite arm on the gait.
            if not visitor and ('fore.R' in path[0] or 'upper.R' in path[0]):
                beat=max(0,math.sin(t*1.77)-.24)**1.25
                if path[1]==0:
                    value+=beat*(.47 if "fore" in path[0] else .15)
                elif path[1]==2 and "upper" in path[0]:
                    value-=.19*beat
            mapping[path].keyframe_points.insert(f,value,options={'FAST'})
    for f,values in tail:
        for path,v in values.items():
            mapping[path].keyframe_points.insert(f,v,options={'FAST'})
    for curve in action.fcurves:
        for key in curve.keyframe_points:
            if key.co.x>=a:
                key.interpolation='LINEAR'
        curve.update()


def road(scene):
    gravel=fabric("Warm gravel along the meadow trail",(.29,.207,.119),17)
    # Only the southern meadow receives a new path. Existing cobbles and the
    # original bridge deck are used for the village route.
    vertices=[]
    for i in range(185):
        t=58+i*(47/184)
        p=location(t)
        d=heading(t)
        across=V((-d.y,d.x))
        for side in (-1,1):
            xy=p+across*side*(.96+.07*math.sin(i*.71))
            vertices.append((xy.x,xy.y,ground(*xy)-.008))
    faces=[(i*2,i*2+1,i*2+3,i*2+2) for i in range(184)]
    data=bpy.data.meshes.new("Meadow footpath")
    data.from_pydata(vertices,[],faces)
    data.materials.append(gravel)
    obj=bpy.data.objects.new("Meadow footpath",data)
    scene.collection.objects.link(obj)


def southern_grove(scene):
    """Give the south-facing trail shots a layered woodland horizon."""
    rng=random.Random(108)
    leafy=fabric("Mountain spruce • green needles",(.066,.151,.043),24)
    shaded=fabric("Mountain spruce • shaded needles",(.032,.092,.036),24)
    bark=fabric("Spruce bark",(.14,.078,.035),12)
    group={leafy:([],[]),shaded:([],[]),bark:([],[])}
    def cone(p,r,size,tip,mat):
        verts,faces=group[mat]
        base=len(verts)
        count=11
        for z,rad in ((0,r),(size,tip)):
            verts.extend((p.x+rad*math.cos(j*2*PI/count),p.y+rad*math.sin(j*2*PI/count),p.z+z) for j in range(count))
        faces.extend((base+j,base+(j+1)%count,base+count+(j+1)%count,base+count+j) for j in range(count))
        faces.append(tuple(base+count+j for j in range(count)))
    for i in range(130):
        if i<90:
            x,y=rng.uniform(-34,49),rng.uniform(-51,-29)
        else:
            x,y=rng.uniform(31,53),rng.uniform(-27,14)
        z=ground(x,y)-.08
        p=V((x,y,z))
        h=rng.uniform(2.0,7.0)
        cone(p,h*.031,h*.76,h*.012,bark)
        for level in range(6):
            cone(p+V((0,0,h*(.18+level*.114))),h*(.23-.028*level),h*.29,h*.006,
                 leafy if level%3==1 else shaded)
    for mat,(vertices,faces) in group.items():
        data=bpy.data.meshes.new(mat.name)
        data.from_pydata(vertices,[],faces)
        data.materials.append(mat)
        scene.collection.objects.link(bpy.data.objects.new(mat.name,data))


def camera_pose(time,shot):
    start,name,mode,azimuth,distance,height,lens=shot
    p=location(time)
    d=heading(time)
    side=V((-d.y,d.x))
    angle=math.radians(azimuth)+(.08*math.sin((time-start)*.40) if mode!='front' else .025*math.sin(time))
    offset=d*math.cos(angle)+side*math.sin(angle)
    g=ground(*p)
    camera=V((p.x+offset.x*distance,p.y+offset.y*distance,g+height))
    target=V((p.x+d.x*.38,p.y+d.y*.38,g+(1.17 if mode in ('side','front','rear') else .65)))
    if mode == "front":
        target.z=g+1.31
    return camera,target


def make_cameras(scene):
    return_camera=bpy.data.objects.get("The last peach")
    finish_camera=bpy.data.objects.get("One more tongue twister")
    for marker in list(scene.timeline_markers):
        if directional_time(marker)>=START:
            scene.timeline_markers.remove(marker)
    for i,shot in enumerate(SHOTS):
        t,name,mode,azimuth,d,ht,lens=shot
        last=frame(SHOTS[i+1][0])-1 if i+1<len(SHOTS) else frame(FINISH)-1
        camera=bpy.data.objects.new(name,bpy.data.cameras.new(name))
        scene.collection.objects.link(camera)
        camera.data.lens=lens
        camera.data.clip_end=380
        camera.rotation_mode='QUATERNION'
        for f in sorted(set(range(frame(t),last+1,5))|{last}):
            position,target=camera_pose((f-1)/FPS,shot)
            camera.location=position
            camera.rotation_quaternion=(target-position).to_track_quat('-Z','Y')
            camera.keyframe_insert('location',frame=f)
            camera.keyframe_insert('rotation_quaternion',frame=f)
        for curve in camera.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation='LINEAR'
        scene.timeline_markers.new(f"Walk | {name}",frame=frame(t)).camera=camera
    if return_camera:
        scene.timeline_markers.new("Café | The last peach",frame=frame(FINISH)).camera=return_camera
    if finish_camera:
        scene.timeline_markers.new("Café | Outro",frame=frame(201)).camera=finish_camera


def retime_props():
    for name in ("Rolling peach","Folded peach sack","Returning empty peach basket","Singer chair"):
        obj=bpy.data.objects.get(name)
        if not obj or not obj.animation_data or not obj.animation_data.action:
            continue
        action=obj.animation_data.action
        a=frame(FINISH)
        b=scene.frame_end
        tail=[(f,[curve.evaluate(frame(173)+(f-a)/(b-a)*(b-frame(173))) for curve in action.fcurves])
              for f in range(a,b+1,5)]
        clear_interval(action,a,b)
        for f,values in tail:
            for curve,value in zip(action.fcurves,values):
                curve.keyframe_points.insert(f,value,options={'FAST'})
        for curve in action.fcurves:
            curve.update()


def render_watch_through(scene, folder):
    folder=folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    scene.render.use_persistent_data=True
    scene.render.use_sequencer=False
    scene.render.resolution_x=480
    scene.render.resolution_y=270
    scene.render.resolution_percentage=100
    scene.cycles.samples=4
    scene.cycles.use_denoising=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.compression=5
    frames=sorted(set(range(1,scene.frame_end+1,15)) |
                  {m.frame for m in scene.timeline_markers if m.camera})
    (folder/"timing.txt").write_text("".join(f"{f}\n" for f in frames))
    for i,f in enumerate(frames):
        target=folder/f"{f:06}.png"
        if target.is_file():
            continue
        scene.frame_set(f)
        scene.render.filepath=str(target)
        bpy.ops.render.render(write_still=True)
        print(f"Walk frame {i+1}/{len(frames)}",flush=True)


parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--project",type=Path,required=True)
parser.add_argument("--output",type=Path)
parser.add_argument("--watch-frames",type=Path)
parser.add_argument("--watch-only",action="store_true")
parser.add_argument("--stills",type=Path)
args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
scene=bpy.context.scene
if args.watch_only:
    if args.watch_frames is None:
        parser.error("--watch-only requires --watch-frames")
    render_watch_through(scene,args.watch_frames)
    sys.exit()
if args.output is None:
    parser.error("--output is required when creating the project")
for name,visitor in (("Singer",False),("Visitor • yellow beanie",True)):
    rig=bpy.data.objects[name]
    walking_performance(rig,visitor)
    tailored_costume(scene,rig,visitor)
road(scene)
southern_grove(scene)
make_cameras(scene)
retime_props()
scene.frame_set(1)
args.output.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
if args.stills:
    args.stills.mkdir(parents=True,exist_ok=True)
    scene.render.use_sequencer=False
    scene.render.use_persistent_data=True
    scene.render.resolution_percentage=45
    scene.render.image_settings.file_format='PNG'
    scene.cycles.samples=18
    scene.cycles.use_denoising=False
    for label,t in (("front",37),("bridge",50),("meadow",71),("overhead",85),("rear",156)):
        scene.frame_set(frame(t))
        scene.render.filepath=str((args.stills/f"{label}.png").resolve())
        bpy.ops.render.render(write_still=True)

if args.watch_frames:
    render_watch_through(scene,args.watch_frames)
