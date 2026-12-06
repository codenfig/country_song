"""Shorten the solo FBX stride and bake planted feet onto the village grade."""
import argparse
from bisect import bisect_left
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from retarget_walking_fbx import aimed, kneepoint, walking_surface

V=Vector
WALK_WINDOWS=((481,720),(721,5790))
DUTY=.64


def action_curves(obj):
    return {(c.data_path,c.array_index):c for c in obj.animation_data.action.fcurves}


def smooth(u):
    u=min(1,max(0,u))
    return u*u*(3-2*u)


def metric(matrix):
    out=matrix.to_3x3().normalized().to_4x4()
    out.translation=matrix.translation
    return out


def terrain(x,y):
    if -11.3<x<-4.7 and -4.75<y<.25:
        return walking_surface(x,y)+.094*smooth((y+4.75)/.47)
    return walking_surface(x,y)


def replace(curve,data):
    keep=[(k.co.x,k.co.y) for k in curve.keyframe_points
          if not any(start<=k.co.x<=end for start,end in WALK_WINDOWS)]
    ordered=sorted(keep+data)
    curve.keyframe_points.clear()
    curve.keyframe_points.add(len(ordered))
    curve.keyframe_points.foreach_set("co",[v for point in ordered for v in point])
    for key in curve.keyframe_points:
        key.interpolation='LINEAR'
    curve.update()


def transform_path(keyframes,distances,target):
    i=bisect_left(distances,target)
    if i==0 or i==len(distances):
        j=0 if i==0 else -1
        pos,heading=keyframes[j]
        front=V((math.sin(heading),-math.cos(heading),0))
        return pos+front*(target-distances[j]),heading
    a,ha=keyframes[i-1]
    b,hb=keyframes[i]
    t=(target-distances[i-1])/max(.000001,distances[i]-distances[i-1])
    return a.lerp(b,t),ha+(hb-ha)*t


def footprint(path,distance,at,side,sole_height):
    pos,heading=transform_path(path,distance,at)
    lateral=V((math.cos(heading),math.sin(heading),0))
    pos+=lateral*side*.128
    pos.z=terrain(pos.x,pos.y)+sole_height
    return pos,heading


def ankle_target(path,distance,travel,stride,side,sole_height):
    offset=0 if side==1 else .5
    cycle=travel/stride+offset
    turn=math.floor(cycle)
    fraction=cycle-turn
    begin=(turn-offset)*stride
    centered=begin+stride*DUTY*.50
    a,ha=footprint(path,distance,centered,side,sole_height)
    if fraction<=DUTY:
        return a,ha,True,0
    b,hb=footprint(path,distance,centered+stride,side,sole_height)
    t=(fraction-DUTY)/(1-DUTY)
    raised=a.lerp(b,smooth(t))
    raised.z+=.068*math.sin(math.pi*t)**1.35
    return raised,ha+(hb-ha)*smooth(t),False,.19*math.sin(2*math.pi*t)


def basis_quaternion(rest,parent_rest,desired,parent_pose):
    local=parent_rest.inverted()@rest
    return (local.inverted()@parent_pose.inverted()@desired).to_quaternion().normalized()


def polish(actor,step=.45):
    if not actor.parent or not actor.animation_data or not actor.parent.animation_data:
        raise ValueError("Expected a rig and animated world path from the solo cut.")
    rig=action_curves(actor)
    root=action_curves(actor.parent)
    home=actor.matrix_basis.copy()
    names={b.name.rsplit(":",1)[-1]:b for b in actor.data.bones}
    short=names["Hips"]
    rest={n:metric(home@b.matrix_local) for n,b in names.items()}
    hips_raw=home@short.matrix_local
    hips_position=[rig[(f'pose.bones["{short.name}"].location',i)] for i in range(3)]
    hips_rotation=[rig[(f'pose.bones["{short.name}"].rotation_quaternion',i)] for i in range(4)]
    soles={}
    for side in ("Left","Right"):
        foot=rest[side+"Foot"].translation
        toe=rest[side+"ToeBase"].translation
        # Toe bone centers are above the visible outsole.
        soles[side]=max(.06,min(.127,foot.z-toe.z+.012))
    channels={}
    root_heights=[]
    pelvis_heights=[]
    contact_errors=[]
    max_stride=step*2
    for first,last in WALK_WINDOWS:
        path=[]
        distances=[]
        for f in range(first,last+1):
            pos=V(root[("location",i)].evaluate(f) for i in range(3))
            yaw=root[("rotation_euler",2)].evaluate(f)
            if path:
                distances.append(distances[-1]+(pos-path[-1][0]).xy.length)
            else:
                distances.append(0.)
            path.append((pos,yaw))
        states=[]
        previous_quats={}
        for j,f in enumerate(range(first,last+1)):
            pos,yaw=path[j]
            yaw_rot=Matrix.Rotation(yaw,3,'Z')
            coords=V(channel.evaluate(f) for channel in hips_position)
            rot=Quaternion(tuple(channel.evaluate(f) for channel in hips_rotation)).normalized()
            normalized_pos=coords.copy()
            # All channels are in the source FBX's local units. Reduce the
            # large in-place pelvis excursions without changing arm gestures.
            normalized_pos*=.42
            pose_metric=metric(hips_raw@Matrix.Translation(normalized_pos)@rot.to_matrix().to_4x4())
            targets=[]
            for n,sign in (("Left",1),("Right",-1)):
                upper,lower,foot,toe=(rest[n+x] for x in ("UpLeg","Leg","Foot","ToeBase"))
                hip=(pose_metric@rest["Hips"].inverted()@upper).translation
                a=(lower.translation-upper.translation).length
                b=(foot.translation-lower.translation).length
                target,heading,stance,pitch=ankle_target(path,distances,distances[j],max_stride,sign,soles[n])
                targets.append((n,sign,hip,a,b,target,heading,stance,pitch))
            floor=terrain(pos.x,pos.y)
            elevation=floor-.023+.008*math.sin(distances[j]/max_stride*math.tau*2)
            for n,sign,hip,a,b,target,heading,stance,pitch in targets:
                if stance:
                    flat=(target-(pos+yaw_rot@hip)).xy.length
                    reach=a+b-.006
                    allowable=math.sqrt(max(.30,reach**2-flat**2))
                    elevation=min(elevation,target.z-hip.z+allowable)
            states.append((f,yaw_rot,pose_metric,targets,max(floor-.13,elevation),normalized_pos))
        # Damp one-frame height changes without moving the world-space footprints.
        for j,(f,spin,pelvis,targets,z,hip_location) in enumerate(states):
            subset=states[max(0,j-2):j+3]
            elevation=min(z,.55*z+.45*sum(item[4] for item in subset)/len(subset))
            root_heights.append((f,elevation))
            for axis in range(3):
                pelvis_heights.append((axis,f,hip_location[axis]))
            root_point=V((path[j][0].x,path[j][0].y,elevation))
            for n,sign,hip,a,b,target,heading,stance,pitch in targets:
                keypoints=[rest[n+x] for x in ("UpLeg","Leg","Foot","ToeBase")]
                upper,lower,foot,toe=keypoints
                goal=spin.transposed()@(target-root_point)
                knee,ankle=kneepoint(hip,goal,a,b,V((sign*.065,-1,0)))
                if stance:
                    contact_errors.append((ankle-goal).length)
                u=aimed(upper,hip,knee-hip)
                l=aimed(lower,knee,ankle-knee)
                natural=toe.translation-foot.translation
                adjusted=Matrix.Rotation(heading-path[j][1],3,'Z')@natural
                adjusted.z+=pitch*.13
                shoe=aimed(foot,ankle,adjusted)
                local=(
                    basis_quaternion(upper,rest["Hips"],u,pelvis),
                    basis_quaternion(lower,upper,l,u),
                    basis_quaternion(foot,lower,shoe,l),
                )
                for tail,q in zip(("UpLeg","Leg","Foot"),local):
                    name=names[n+tail].name
                    if name in previous_quats and q.dot(previous_quats[name])<0:
                        q=-q
                    previous_quats[name]=q.copy()
                    for axis,value in enumerate(q):
                        channels.setdefault((f'pose.bones["{name}"].rotation_quaternion',axis),[]).append((f,value))
    replace(root[("location",2)],root_heights)
    for axis in range(3):
        replace(hips_position[axis],[(f,z) for i,f,z in pelvis_heights if i==axis])
    for key,data in channels.items():
        replace(rig[key],data)
    errors=sorted(contact_errors)
    actor["grounded_step_m"]=step
    actor["stance_median_error_m"]=errors[len(errors)//2]
    actor["stance_95th_percentile_error_m"]=errors[round((len(errors)-1)*.95)]
    print(f"{step:.2f} m steps; {len(errors)} planted samples; "
          f"95th-percentile reach error {actor['stance_95th_percentile_error_m']:.4f} m.",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--step",type=float,default=.45,help="Nominal step length in meters")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not .30<=args.step<=.60:
        p.error("--step must be between .30 and .60 meters")
    if args.project.resolve()==args.output.resolve():
        p.error("Use a new output filename for the grounded project")
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    scene.frame_set(1)
    performer=bpy.data.objects.get("Solo performer • Walking Left Turn FBX")
    if performer is None:
        p.error("Select I-See-You-Solo-FBX.blend or a solo edit built by solo_fbx_cut.py")
    polish(performer,args.step)
    scene.frame_set(1)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)


if __name__=="__main__":
    main()
