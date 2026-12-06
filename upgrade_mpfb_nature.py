"""Apply MPFB human morphology, Sapling vegetation, and a clearer Cycles look."""
import argparse
import importlib
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.kdtree import KDTree

V=Vector


def parse_args():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--review",type=Path,help="Render 48 native frames as a 960x540 shot")
    p.add_argument("--sapling-dir",type=Path,help="Parent of an unpacked add_curve_sapling add-on")
    p.add_argument("--samples",type=int,default=16)
    return p.parse_args(sys.argv[sys.argv.index("--")+1:])


def addons(path):
    mpfb=next((name for name in bpy.context.preferences.addons.keys() if name.rsplit(".",1)[-1]=="mpfb"),None)
    if mpfb is None:
        raise RuntimeError("Enable the MPFB extension in Blender Preferences before running this pass.")
    if path:
        sys.path.insert(0,str(path.resolve()))
        module=importlib.import_module("add_curve_sapling")
        if not hasattr(bpy.types,"CURVE_OT_tree_add"):
            module.register()
    else:
        try:
            bpy.ops.curve.tree_add.get_rna_type()
        except (KeyError,AttributeError):
            for module in addon_utils.modules():
                short=module.__name__.rsplit(".",1)[-1]
                if short in ("add_curve_sapling","sapling_tree_gen"):
                    addon_utils.enable(module.__name__)
                    break
    try:
        bpy.ops.curve.tree_add.get_rna_type()
    except (KeyError,AttributeError) as error:
        raise RuntimeError("Enable Sapling Tree Gen or provide --sapling-dir.") from error
    bpy.context.scene["upgrade_addons"]=f"MPFB ({mpfb}) and Sapling Tree Gen"
    return importlib.import_module(mpfb+".services")


def lerp(a,b,t):
    return a+(b-a)*t


def extent(verts):
    return [(min(v[a] for v in verts),max(v[a] for v in verts)) for a in range(3)]


def fit(extents, target, point):
    return V(lerp(t0,t1,(point[i]-a)/max(.00001,b-a))
             for i,((a,b),(t0,t1)) in enumerate(zip(extents,target)))


def material(name, colors, scale, rough=.66, bump_strength=.25, distance=.035):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*colors[1],1)
    mat.use_nodes=True
    nodes=mat.node_tree.nodes
    links=mat.node_tree.links
    shader=nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=rough
    coord=nodes.new("ShaderNodeTexCoord")
    texture=nodes.new("ShaderNodeTexNoise")
    texture.inputs["Scale"].default_value=scale
    texture.inputs["Detail"].default_value=4.3
    links.new(coord.outputs["Object"],texture.inputs["Vector"])
    ramp=nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position=.19
    ramp.color_ramp.elements[0].color=(*colors[0],1)
    ramp.color_ramp.elements[1].position=.87
    ramp.color_ramp.elements[1].color=(*colors[2],1)
    ramp.color_ramp.elements.new(.54).color=(*colors[1],1)
    links.new(texture.outputs["Fac"],ramp.inputs[0])
    links.new(ramp.outputs[0],shader.inputs["Base Color"])
    bump=nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=bump_strength
    bump.inputs["Distance"].default_value=distance
    links.new(texture.outputs["Fac"],bump.inputs["Height"])
    links.new(bump.outputs[0],shader.inputs["Normal"])
    return mat,shader


def region(source, eval_mesh, test, group="body"):
    gid=source.vertex_groups[group].index
    basis=source.data.shape_keys.key_blocks[0].data
    good={v.index for v in source.data.vertices if any(g.group==gid for g in v.groups) and test(basis[v.index].co)}
    faces=[tuple(poly.vertices) for poly in source.data.polygons if all(i in good for i in poly.vertices)]
    if not faces:
        raise RuntimeError("MPFB anatomy region is empty. Check the installed extension.")
    ids=sorted({i for face in faces for i in face})
    remap={i:j for j,i in enumerate(ids)}
    return ([eval_mesh.vertices[i].co.copy() for i in ids],
            [tuple(remap[i] for i in face) for face in faces])


def skin_on_performance(scene, orig, points, faces, label):
    original_points=[v.co.copy() for v in orig.data.vertices]
    original_keys=orig.data.shape_keys
    target_bounds=extent(original_points)
    limits=extent(points)
    fitted=[fit(limits,target_bounds,v) for v in points]
    tree=KDTree(len(original_points))
    for i,p in enumerate(original_points):
        tree.insert(p,i)
    tree.balance()
    old_color=orig.data.color_attributes.get("Skin tone")
    originals=[(tree.find(p)[1]) for p in fitted]
    new=bpy.data.meshes.new(label)
    new.from_pydata(fitted,[],faces)
    new.update()
    ob=bpy.data.objects.new(orig.name+".MPFB",new)
    scene.collection.objects.link(ob)
    ob.parent=orig.parent
    ob.matrix_parent_inverse=orig.matrix_parent_inverse.copy()
    ob.matrix_basis=orig.matrix_basis.copy()
    for material in orig.data.materials:
        new.materials.append(material)
    if old_color:
        signal=new.color_attributes.new(name="Skin tone",type='FLOAT_COLOR',domain='POINT')
        for i,index in enumerate(originals):
            signal.data[i].color=old_color.data[index].color
    for polygon in new.polygons:
        polygon.use_smooth=True
    group_name=orig.vertex_groups[0].name
    ob.vertex_groups.new(name=group_name).add(list(range(len(fitted))),1.0,'REPLACE')
    subdivision=ob.modifiers.new("Smoothed MPFB surface",'SUBSURF')
    subdivision.levels=1
    subdivision.render_levels=1
    deform=ob.modifiers.new("Original performance rig",'ARMATURE')
    deform.object=orig.parent
    deform.use_deform_preserve_volume=True
    if original_keys:
        basis=original_keys.key_blocks[0]
        ob.shape_key_add(name=basis.name)
        nearby=[tree.find_n(p,3) for p in fitted]
        for old in list(original_keys.key_blocks)[1:]:
            key=ob.shape_key_add(name=old.name)
            for j,(target,matches) in enumerate(zip(key.data,nearby)):
                displacement=V((0,0,0))
                count=0
                for co,index,dist in matches:
                    weight=1/max(.00045,dist)
                    displacement+=(old.data[index].co-basis.data[index].co)*weight
                    count+=weight
                target.co=fitted[j]+displacement/count
        if original_keys.animation_data and original_keys.animation_data.action:
            new.shape_keys.animation_data_create().action=original_keys.animation_data.action.copy()
    before=orig.name
    orig.name=before+" • original disabled"
    orig.hide_viewport=True
    orig.hide_render=True
    ob.name=before
    ob["source"]="Generated by MPFB and fitted to the original performance rig"
    return ob


def people(scene, services):
    human=services.HumanService
    targets=services.TargetService
    cast=(("Singer",False),("Visitor • yellow beanie",True),("Regular A",False),("Regular B",False))
    for index,(name,visitor) in enumerate(cast):
        model=targets.get_default_macro_info_dict()
        model["gender"]=.15 if visitor else .88
        model["age"]=.46 if index<=1 else .54
        model["weight"]=.46+index*.016
        model["muscle"]=.53 if index==0 else .46
        model["race"]={"asian":.76,"caucasian":.19,"african":.05} if visitor else {
            "african":.76-index*.06,"caucasian":.19+index*.04,"asian":.05+index*.02}
        source=human.create_human(mask_helpers=False,feet_on_ground=False,macro_detail_dict=model)
        bpy.context.view_layer.update()
        ev=source.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        orig=bpy.data.objects[name+" | human head"]
        points,faces=region(source,ev,lambda p:p.z>.592 and abs(p.x)<.146)
        skin_on_performance(scene,orig,points,faces,"MPFB head • "+name)
        for suffix,sign in (("L",1),("R",-1)):
            ob=bpy.data.objects.get(name+" | jointed hand "+suffix)
            if not ob:
                continue
            points,faces=region(source,ev,lambda p:sign*p.x>.411 and p.z<.275)
            # Align the MPFB wrist/finger direction with the resting hand vector.
            points=[V((p.y,p.z,-sign*p.x)) for p in points]
            skin_on_performance(scene,ob,points,faces,"MPFB hand • "+name+" "+suffix)
        bpy.data.objects.remove(source,do_unlink=True)
        print(f"{name}: MPFB-generated head and hands fitted.",flush=True)


def tree_group(scene):
    group=bpy.data.collections.new("Sapling trees • alpine nature")
    scene.collection.children.link(group)
    return group


def place_trees(scene):
    bark,bs=material("Sapling | weathered larch bark",((.055,.027,.017),(.14,.075,.042),(.27,.16,.094)),8.7)
    leaves,leaf=material("Sapling | translucent leaf canopy",((.023,.074,.012),(.10,.24,.036),(.24,.39,.082)),4.3,.56,.07,.004)
    nodes=leaves.node_tree.nodes
    links=leaves.node_tree.links
    result=nodes.get("Material Output")
    trans=nodes.new("ShaderNodeBsdfTranslucent")
    trans.inputs["Color"].default_value=(.15,.29,.045,1)
    mix=nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value=.19
    links.new(leaf.outputs[0],mix.inputs[1])
    links.new(trans.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],result.inputs["Surface"])
    group=tree_group(scene)
    sites=[(-21,2,6.4),(1.8,-19.2,5.1),(10.0,-22.6,5.5),(16.4,-25.7,7.0),
           (21.8,-27.9,6.0),(26.6,-23.1,5.7),(28.5,-17.8,6.0),(23.1,-14.1,5.2),
           (25.8,-5.5,6.2),(24.5,4.0,5.6),(23.1,9.5,6.6),(1.2,22.5,6.2),
           (15.4,-15.8,5.0),(21.1,-15.6,4.6),(17.8,-17.5,5.2),(26.1,-14.7,5.4)]
    old_cursor=scene.cursor.location.copy()
    modifier_texture=bpy.data.textures.new("Sapling breeze turbulence",type='CLOUDS')
    modifier_texture.noise_scale=1.55
    modifier_texture.noise_depth=1
    for i,(x,y,h) in enumerate(sites):
        before=set(bpy.data.objects)
        scene.cursor.location=(0,0,0)
        bpy.ops.curve.tree_add(do_update=True,showLeaves=True,bevel=True,levels=3,
            scale=h,scaleV=0,seed=317+i*83,branches=(0,31,20,8),leaves=42,
            leafScale=.106,leafScaleX=.68,baseSize=.26,
            curveRes=(8,5,3,1),curveV=(10,32,41,0))
        grown=set(bpy.data.objects)-before
        trunk=next(o for o in grown if o.type=='CURVE')
        trunk.name=f"Sapling | tapered branches {i+1:02}"
        scene.cursor.location=old_cursor
        trunk.location=(x,y,-.135)
        trunk.rotation_euler.z=i*2.39996
        trunk.data.materials.append(bark)
        for ob in grown:
            group.objects.link(ob)
            for old in list(ob.users_collection):
                if old!=group:
                    old.objects.unlink(ob)
            if ob.type=='MESH':
                ob.name=f"Sapling | individual leaves {i+1:02}"
                ob.data.materials.append(leaves)
                wind=ob.modifiers.new("Leaf flutter",'DISPLACE')
                wind.texture=modifier_texture
                wind.direction='X'
                wind.texture_coords='GLOBAL'
                wind.strength=.014
                wind.driver_add("strength").driver.expression=f"0.018+0.017*sin(frame/15+{i*.83})"
    scene.cursor.location=old_cursor




def path_height(x,y):
    river=-15+1.9*math.sin(x*.086)
    gap=abs(y-river)
    if abs(x-7.4)<1.52 and gap<4.95:
        return .42+1.13*max(0,1-(gap/4.9)**2)
    if -16<y<17 and abs(x)<20:
        return .076
    edge=min(1,max(0,max(abs(x)-20,y-17,-y-17)/10))
    terrain=-.08+edge*(.75*math.sin(x*.115)*math.sin(y*.11)+.46*math.cos(y*.14))
    if abs(x-7.4)<1.52 and 4.95<=gap<5.95:
        terrain+=(.42-terrain)*(5.95-gap)
    return terrain+.026


def ground_rebuilt_walk(rig):
    # The FBX-driven project already has a dedicated foot-contact solve.
    if rig.get("walk_source"):
        return
    action=rig.animation_data.action
    channels={(c.data_path,c.array_index):c for c in action.fcurves}
    root=channels[("location",2)]
    if not any(720<=k.co.x<=5790 for k in root.keyframe_points):
        return
    rest={b.name:b.matrix_local.copy() for b in rig.data.bones}
    legs=[]
    for side in ("L","R"):
        limbs=[f"{part}.{side}" for part in ("thigh","shin","foot")]
        parents=["hips",*limbs[:-1]]
        data=[]
        for bone,parent in zip(limbs,parents):
            relative=rest[parent].inverted()@rest[bone]
            euler=[channels[(f'pose.bones["{bone}"].rotation_euler',axis)] for axis in range(3)]
            data.append((relative,euler))
        legs.append(data)

    samples=[]
    for frame in range(721,5791,3):
        position=V(channels[("location",axis)].evaluate(frame) for axis in range(3))
        rotation=Matrix.Rotation(channels[("rotation_euler",2)].evaluate(frame),3,'Z')
        gaps=[]
        for chain in legs:
            matrix=rest["hips"]
            for relative,euler in chain:
                angles=Euler(tuple(c.evaluate(frame) for c in euler))
                matrix=matrix@relative@angles.to_matrix().to_4x4()
            ankle=position+rotation@matrix.translation
            gaps.append(ankle.z-.104-path_height(ankle.x,ankle.y))
        samples.append((frame,position.z,max(-.085,min(.125,min(gaps)))))
    for key in list(root.keyframe_points)[::-1]:
        if 721<=key.co.x<=5790:
            root.keyframe_points.remove(key,fast=True)
    for i,(frame,z,gap) in enumerate(samples):
        neighbors=[row[-1] for row in samples[max(0,i-1):i+2]]
        correction=(sum(neighbors)+gap)/(len(neighbors)+1)
        key=root.keyframe_points.insert(frame,z-correction,options={'FAST'})
        key.interpolation='LINEAR'
    root.update()
    rig["rebuild_grounding"]="Procedural walk with sole-height correction"

def clear_walk_camera(scene):
    camera=bpy.data.objects.get("Meadow • traveling side view")
    rig=bpy.data.objects.get("Singer")
    partner=bpy.data.objects.get("Visitor • yellow beanie")
    if not all((camera,rig,partner)):
        return
    camera.data.lens=36
    camera.rotation_mode='QUATERNION'
    camera.animation_data_clear()
    light_data=bpy.data.lights.new("Soft bounce on the meadow walk",'AREA')
    light_data.shape='DISK'
    light_data.size=4.8
    fill=bpy.data.objects.new(light_data.name,light_data)
    scene.collection.objects.link(fill)
    for f,brightness in ((1,0),(2189,0),(2191,195),(2459,195),(2461,0)):
        light_data.energy=brightness
        light_data.keyframe_insert("energy",frame=f)
    for frame in range(2191,2462,5):
        scene.frame_set(frame)
        middle=(rig.location+partner.location)*.5
        yaw=rig.rotation_euler.z
        forward=V((math.sin(yaw),-math.cos(yaw),0))
        side=V((forward.y,-forward.x,0))
        camera.location=middle+side*3.73+forward*1.95+V((0,0,1.53))
        target=middle+V((0,0,.96))
        camera.rotation_quaternion=(target-camera.location).to_track_quat('-Z','Y')
        camera.keyframe_insert("location",frame=frame)
        camera.keyframe_insert("rotation_quaternion",frame=frame)
        fill.location=middle+side*2.2+forward*2.6+V((0,0,3.7))
        fill.rotation_euler=(target-fill.location).to_track_quat('-Z','Y').to_euler()
        fill.keyframe_insert("location",frame=frame)
        fill.keyframe_insert("rotation_euler",frame=frame)
    camera.data.dof.use_dof=False

def light_and_frame(scene):
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=.13
    for name in ("Alpine meadow","Warm gravel along the meadow trail"):
        mat=bpy.data.materials.get(name)
        if mat and mat.use_nodes:
            shader=mat.node_tree.nodes.get("Principled BSDF")
            shader.inputs["Roughness"].default_value=.83
    # Clear, low-intensity blue for camera rays while Nishita remains the actual lighting.
    nodes=scene.world.node_tree.nodes
    links=scene.world.node_tree.links
    output=nodes.get("World Output")
    original=next(node for node in nodes if node.type=="BACKGROUND")
    camera_sky=nodes.new("ShaderNodeBackground")
    geom=nodes.new("ShaderNodeTexCoord")
    separate=nodes.new("ShaderNodeSeparateXYZ")
    links.new(geom.outputs["Normal"],separate.inputs[0])
    flip=nodes.new("ShaderNodeMath")
    flip.operation='ABSOLUTE'
    links.new(separate.outputs["Z"],flip.inputs[0])
    ramp=nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position=0
    ramp.color_ramp.elements[0].color=(.68,.78,.85,1)
    ramp.color_ramp.elements[1].position=.6
    ramp.color_ramp.elements[1].color=(.16,.39,.72,1)
    links.new(flip.outputs[0],ramp.inputs[0])
    links.new(ramp.outputs[0],camera_sky.inputs["Color"])
    rays=nodes.new("ShaderNodeLightPath")
    mix=nodes.new("ShaderNodeMixShader")
    links.new(rays.outputs["Is Camera Ray"],mix.inputs[0])
    links.new(original.outputs[0],mix.inputs[1])
    links.new(camera_sky.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],output.inputs[0])
    scene.render.engine='CYCLES'
    scene.cycles.samples=56
    scene.cycles.use_denoising=False
    scene.render.resolution_x=1920
    scene.render.resolution_y=1080
    scene.render.resolution_percentage=100


def review(scene,folder,samples):
    folder.mkdir(parents=True,exist_ok=True)
    scene.render.resolution_x=960
    scene.render.resolution_y=540
    scene.render.use_sequencer=False
    scene.render.use_persistent_data=True
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.cycles.samples=samples
    for i in range(48):
        path=folder.resolve()/f"{i:04}.png"
        if path.is_file():
            continue
        # Native frame cadence for a continuous 1.6-second close walk.
        scene.frame_set(74*30+1+i)
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        print(f"Review: {i+1}/48",flush=True)


def main():
    args=parse_args()
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    scene.frame_set(1)
    services=addons(args.sapling_dir)
    people(scene,services)
    place_trees(scene)
    for name in ("Singer","Visitor • yellow beanie"):
        rig=bpy.data.objects.get(name)
        if rig:
            ground_rebuilt_walk(rig)
    clear_walk_camera(scene)
    light_and_frame(scene)
    scene.frame_set(1)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
    if args.review:
        review(scene,args.review,args.samples)


if __name__=="__main__":
    main()
