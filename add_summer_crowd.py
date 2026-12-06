"""Add local Summer Humans assets as background characters in the village edit."""
import argparse
import ast
import math
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile
import zipfile

import bpy
from mathutils import Matrix, Vector

ROWS = (
    ("Market pedestrian", (8.0,-2.6), (13.5,-2.6), "Walk"),
    ("Produce shopper", (14.0,-1.85), None, "Idle"),
    ("Market spectator", (6.1,-.6), None, "Cheering"),
)


def args_from_blender():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--category",default="High Poly Asian")
    return p.parse_args(sys.argv[sys.argv.index("--")+1:])


def extract_assets(pack, target, category):
    prefix=PurePosixPath("Summer Humans","SubCategories",category)
    clips={PurePosixPath("Summer Humans","Animations",name+".blend") for name in ("Idle","Walk","Cheering")}
    with zipfile.ZipFile(pack) as archive:
        wanted=[]
        for info in archive.infolist():
            path=PurePosixPath(info.filename)
            if not (path in clips or path.is_relative_to(prefix)) or info.is_dir():
                continue
            if path.is_absolute() or ".." in path.parts or "Thumbnails" in path.parts:
                continue
            if (info.external_attr>>16)&0o170000==0o120000:
                continue
            wanted.append((info,path))
        for info,path in wanted:
            dest=target.joinpath(*path.parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(info) as source,dest.open("wb") as output:
                shutil.copyfileobj(source,output)
    base=target/"Summer Humans"
    models=base/"SubCategories"/category/"models.blend"
    if not models.is_file():
        raise FileNotFoundError(f"Category {category!r} has no models.blend in the supplied ZIP")
    return models,base/"Animations"


def linked_objects(source,staging):
    with bpy.data.libraries.load(str(source),link=False) as (available,selected):
        selected.objects=available.objects
    for ob in selected.objects:
        if ob is not None and ob.name not in staging.objects:
            staging.objects.link(ob)
    return [ob for ob in selected.objects if ob is not None]


def action_options(path):
    if not path.is_file():
        return []
    with bpy.data.libraries.load(str(path),link=False) as (available,selected):
        selected.actions=available.actions
    return [a for a in selected.actions if a is not None]


def tracks(action):
    if getattr(action,"is_action_layered",False):
        for slot in action.slots:
            curves=[]
            for layer in action.layers:
                for strip in layer.strips:
                    bag=strip.channelbag(slot) if hasattr(strip,"channelbag") else None
                    if bag:
                        curves.extend(bag.fcurves)
            if curves:
                yield slot,curves
    else:
        curves=list(getattr(action,"fcurves",()))
        if curves:
            yield None,curves


def animated_bones(curves):
    names=set()
    for curve in curves:
        path=curve.data_path
        if not path.startswith('pose.bones['):
            continue
        key=path[len('pose.bones['):].rsplit('].',1)[0]
        try:
            names.add(ast.literal_eval(key))
        except (ValueError,SyntaxError):
            continue
    return names


def choose_action(rig,actions,seed,motion):
    rig_bones=set(rig.data.bones.keys())
    matching=[]
    for action in actions:
        for slot,curves in tracks(action):
            names=animated_bones(curves)
            if len(names)>=2 and names<=rig_bones:
                matching.append((action,slot))
    named=[item for item in matching if motion.casefold() in item[0].name.casefold()]
    matching=named or matching
    matching.sort(key=lambda item:(item[0].name,item[1].identifier if item[1] else ""))
    return matching[seed%len(matching)] if matching else None


def loop_action(rig,choice,scene,offset):
    action,slot=choice
    rig.animation_data_clear()
    animation=rig.animation_data_create()
    begin,end=action.frame_range
    length=end-begin
    if length<2:
        raise ValueError(f"Action {action.name} is too short for a crowd loop.")
    track=animation.nla_tracks.new()
    track.name="Summer Humans • background cycle"
    first=scene.frame_start-int(length*offset)
    strip=track.strips.new(action.name,first,action)
    if slot is not None:
        strip.action_slot=slot
    strip.repeat=max(1,(scene.frame_end-first+1)/length)
    strip.blend_type='REPLACE'
    strip.extrapolation='NOTHING'


def attach_actor(rig,objects,collection,mount):
    descendants=set(rig.children_recursive)
    members=[obj for obj in objects if obj==rig or obj in descendants or (
        obj.type=='MESH' and any(m.type=='ARMATURE' and m.object==rig for m in obj.modifiers))]
    if not any(obj.type=='MESH' for obj in members):
        return []
    for obj in members:
        if obj.name not in collection.objects:
            collection.objects.link(obj)
    member_set=set(members)
    origin=rig.matrix_world.translation.copy()
    feet=min((obj.matrix_world@Vector(point)).z for obj in members if obj.type=='MESH' for point in obj.bound_box)
    origin.z=feet
    adjustment=Matrix.Translation(-origin)
    matrices={obj:adjustment@obj.matrix_world for obj in members if obj.parent not in member_set}
    for obj,matrix in matrices.items():
        obj.parent=mount
        obj.matrix_parent_inverse=Matrix.Identity(4)
        obj.matrix_basis=matrix
    return members


def put_on_path(mount,start,end,scene):
    a=Vector((*start,.085))
    if end is None:
        mount.location=a
        mount.rotation_euler.z=math.pi
        return
    b=Vector((*end,.085))
    direction=b-a
    angle=math.atan2(direction.x,-direction.y)
    fps=scene.render.fps/scene.render.fps_base
    leg=max(1,round(direction.length/.68*fps))
    first=scene.frame_start
    position=a
    for i in range(math.ceil((scene.frame_end-first)/(leg+9))+2):
        next_point=b if i%2==0 else a
        next_angle=angle+i*math.pi
        for f,p in ((first,position),(first+leg,next_point)):
            mount.location=p
            mount.rotation_euler.z=next_angle
            mount.keyframe_insert("location",frame=f)
            mount.keyframe_insert("rotation_euler",frame=f)
        first+=leg+9
        position=next_point
    for curve in mount.animation_data.action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation='LINEAR'


def main():
    args=args_from_blender()
    project,pack,output=(p.expanduser().resolve() for p in (args.project,args.pack,args.output))
    if not project.is_file() or not pack.is_file():
        raise FileNotFoundError(f"Expected a Blender project at {project} and a Summer Pack ZIP at {pack}")
    if output==project or output.exists():
        raise FileExistsError(f"Choose a new output path: {output}")
    bpy.ops.wm.open_mainfile(filepath=str(project))
    scene=bpy.context.scene
    if bpy.data.objects.get("Solo performer • Walking Left Turn FBX") is None:
        raise ValueError(f"{project.name} does not contain the solo FBX performer. Use I-See-You-Solo-FBX.blend or I-See-You-Solo-Grounded.blend.")
    scene.frame_set(scene.frame_start)
    with tempfile.TemporaryDirectory(prefix="summer-humans-") as scratch:
        models,animations=extract_assets(pack,Path(scratch),args.category)
        staging=bpy.data.collections.new("Temporary crowd import")
        scene.collection.children.link(staging)
        objs=linked_objects(models,staging)
        rigs=sorted((o for o in objs if o.type=='ARMATURE'),key=lambda r:r.name)
        if not rigs:
            raise RuntimeError("No armatures were found in the selected category.")
        bpy.context.view_layer.update()
        actions={name:action_options(animations/(name+".blend"))
                 for name in ("Idle","Walk","Cheering")}
        cast=bpy.data.collections.new("Summer Humans • market background")
        scene.collection.children.link(cast)
        keep=set()
        used=set()
        for index,(name,start,end,motion) in enumerate(ROWS):
            for rig in rigs:
                if rig in used:
                    continue
                choice=choose_action(rig,actions[motion],index,motion)
                if choice is None:
                    continue
                mount=bpy.data.objects.new(name,None)
                cast.objects.link(mount)
                members=attach_actor(rig,objs,cast,mount)
                if not members:
                    bpy.data.objects.remove(mount,do_unlink=True)
                    continue
                loop_action(rig,choice,scene,(index*.29)%1)
                put_on_path(mount,start,end,scene)
                keep.update(members)
                used.add(rig)
                print(f"{name}: {rig.name} / {choice[0].name}",flush=True)
                break
            else:
                print(f"Skipped {name}: no unused rig with a compatible {motion} Action.",flush=True)
        if not keep:
            raise RuntimeError("No matching pose-bone animation was found. The project was not saved.")
        for ob in objs:
            if ob not in keep:
                bpy.data.objects.remove(ob,do_unlink=True)
        bpy.data.collections.remove(staging)
        # The project should open without relying on the temporary extraction folder.
        bpy.ops.file.pack_all()
        for ob in keep:
            if ob.type!="MESH":
                continue
            for mat in ob.data.materials:
                if not mat or not mat.use_nodes:
                    continue
                for node in mat.node_tree.nodes:
                    if node.type=="TEX_IMAGE" and node.image and node.image.source=='FILE' and not node.image.packed_file:
                        raise RuntimeError(f"Texture could not be packed: {node.image.name}; project was not saved.")
        scene.frame_set(scene.frame_start)
        output.parent.mkdir(parents=True,exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(output),compress=True)
        print(f"Saved {len(used)} Summer Humans in {output}",flush=True)


if __name__=="__main__":
    main()
