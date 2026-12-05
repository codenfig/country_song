"""Replace the café cast's cartoon anatomy with rigged MakeHuman anatomy."""
import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

V = Vector
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--project", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
parser.add_argument("--anatomy", type=Path, default=Path(__file__).with_name("human_anatomy.json"))
parser.add_argument("--preview", type=Path)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
anatomy = json.loads(args.anatomy.read_text())
bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
scene = bpy.context.scene
scene.frame_set(1)


def material(name, color, roughness, skin=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    if skin:
        bsdf.inputs["Subsurface Weight"].default_value = .085
        bsdf.inputs["Subsurface Scale"].default_value = .018
        base = nodes.new("ShaderNodeVertexColor")
        base.layer_name = "Skin tone"
        links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
        pores = nodes.new("ShaderNodeTexNoise")
        pores.inputs["Scale"].default_value = 680
        pores.inputs["Detail"].default_value = 2.2
        coord = nodes.new("ShaderNodeTexCoord")
        links.new(coord.outputs["Object"], pores.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .12
        bump.inputs["Distance"].default_value = .00032
        links.new(pores.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return mat


skin = material("Human skin • subsurface and pores", (.46,.22,.13), .49, True)
sclera = material("Natural warm sclera", (.77,.70,.64), .26)
iris = material("Hazel iris", (.103,.049,.021), .28)
iris_rim = material("Iris rim", (.031,.018,.011), .32)
pupil = material("Dark pupil", (.008,.005,.004), .22)
hair = material("Fine dark hair", (.028,.017,.012), .43)
hair_glints = material("Warm hair highlights", (.043,.026,.018), .39)
nail = material("Natural fingernail", (.48,.27,.22), .39)


def skinned(obj, rig, bone):
    obj.parent = rig
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    mod = obj.modifiers.new("Original performance armature", 'ARMATURE')
    mod.object = rig


def bone_curve(name, strands, rig, mat, thickness):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = thickness
    cu.bevel_resolution = 1
    for points in strands:
        spline = cu.splines.new('BEZIER')
        spline.bezier_points.add(len(points) - 1)
        for i, (point, co) in enumerate(zip(spline.bezier_points, points)):
            point.co = co
            point.handle_left_type = point.handle_right_type = 'AUTO'
            point.radius = .2 if i == len(points) - 1 else 1
    obj = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(obj)
    cu.materials.append(mat)
    bone = rig.data.bones["head"]
    obj.parent = rig
    obj.parent_type = 'BONE'
    obj.parent_bone = 'head'
    obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
    return obj


def mesh(name, raw, faces, transform, rig, bone, mat, tone=None, subdivide=1, mirrored=False):
    indices = sorted({i for face in faces for i in face})
    remap = {i: j for j, i in enumerate(indices)}
    verts = [transform(raw[i]) for i in indices]
    polys = [tuple(remap[i] for i in (reversed(face) if mirrored else face)) for face in faces]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], polys)
    data.update()
    data.materials.append(mat)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    for poly in data.polygons:
        poly.use_smooth = True
    if tone:
        colors = data.color_attributes.new(name="Skin tone", type='FLOAT_COLOR', domain='POINT')
        for i, index in enumerate(indices):
            colors.data[i].color = (*tone(raw[index]), 1)
    if subdivide:
        sub = obj.modifiers.new("Smooth anatomical topology", 'SUBSURF')
        sub.levels = subdivide
        sub.render_levels = subdivide
    skinned(obj, rig, bone)
    return obj, indices


def sphere(name, xyz, size, mat, rig):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=xyz)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    skinned(obj, rig, "head")
    return obj


def oval(x, y, center_x, center_y, dx, dy):
    return math.exp(-((x-center_x)/dx)**2-((y-center_y)/dy)**2)


def adjust_hair(obj, fit):
    if obj.type == 'CURVE':
        for spline in obj.data.splines:
            for point in spline.bezier_points:
                point.co = fit(point.co)
        obj.data.bevel_depth *= .55
    else:
        obj.data.transform(Matrix.Translation((0,0,fit((0,0,0)).z)) @
                           Matrix.Diagonal((.55,.73,.54,1)))


def refine(rig, visitor, kind, number):
    source = anatomy["positions"][kind]
    landmarks = anatomy["landmarks"][kind]
    face_ids = {i for face in anatomy["faces"]["face"] for i in face}
    lowest = min(source[i][1] for i in face_ids)
    highest = max(source[i][1] for i in face_ids)
    z_scale = (.276 if visitor else .296) / (highest - lowest)
    face_width = (.112 if visitor else .119) * (1 + .035 * number)
    depth_scale = .104 if visitor else .106
    base_z = 1.325
    mouth_y = landmarks["joint-mouth"][1]
    eye_x, eye_y, _ = landmarks["helper-l-eye"]
    palette = ((.59,.286,.169) if visitor else
               ((.345,.154,.086),(.44,.221,.138),(.254,.114,.067))[number])

    def to_head(point):
        x,y,z = point
        return V((x*face_width,.023-z*depth_scale,base_z+(y-lowest)*z_scale))

    def shade(point):
        x,y,z = point
        front = max(0,min(1,(z-.66)*1.8))
        cheeks = oval(abs(x), y, eye_x+.14, eye_y-.28, .27,.31)*front
        lip_mask = oval(x,y,0,mouth_y,.26,.103)*max(0,min(1,(z-1.26)*4.8))
        orbit = oval(abs(x),y,eye_x,eye_y,.18,.12)*front
        return tuple(max(.005,c*(1-orbit*.16)*(1-lip_mask*.19)+
                         cheeks*delta+lip_mask*ld)
                     for c,delta,ld in zip(palette,(.038,-.014,-.011),(.017,-.025,-.020)))

    former_mouth = None
    for obj in list(rig.children):
        key = re.sub(r"\.\d{3}$", "", obj.name)
        original_face = (
            key in {"Neck","Ear","Eye socket","Eye white","Iris","Pupil","Eye catchlight","Eyebrow",
                    "Cheek","Nose","Smile corners","Animated mouth","Hand","Thumb"}
            or key.endswith("sculpted face")
            or (not visitor and key in {"Curly hair base","Sculpted curls"})
        )
        if original_face:
            if key == "Animated mouth":
                former_mouth = obj
            obj.hide_render = True
            obj.hide_viewport = True
        if visitor and key in {"Yellow beanie","Folded yellow cuff","Knit rib","Bob curl","Side swept fringe"}:
            adjust_hair(obj, lambda co: V((co[0]*.55,co[1]*.73,1.356+(co[2]-1.39)*.54)))
        if visitor and key == "Rounded bob back":
            obj.location = (0,.051,1.495)
            obj.scale = (.115,.071,.111)

    neck_mat = material(f"{rig.name} neck tone", palette, .52)
    neck_shader = neck_mat.node_tree.nodes.get("Principled BSDF")
    neck_shader.inputs["Subsurface Weight"].default_value = .06
    neck_shader.inputs["Subsurface Scale"].default_value = .016
    sphere("Anatomical neck transition",(0,.019,1.314),(.049,.049,.071),neck_mat,rig)
    head, indices = mesh(f"{rig.name} | human head", source, anatomy["faces"]["face"],
                         to_head, rig, "head", skin, shade)
    head.shape_key_add(name="Neutral")
    speech = head.shape_key_add(name="Jaw and lower lip")
    smile = head.shape_key_add(name="Soft smile")
    for n,index in enumerate(indices):
        x,y,z = source[index]
        front = max(0,min(1,(z-.89)*2))
        below = max(0,1-abs((y-mouth_y)+.105)/.26) if y < mouth_y+.025 else 0
        speech.data[n].co.z -= .012*front*below*math.exp(-(x/.43)**4)
        corner = oval(abs(x),y,.24,mouth_y,.125,.135)*front
        smile.data[n].co.z += .007*corner
        smile.data[n].co.y -= .002*corner
    if former_mouth and former_mouth.animation_data:
        act = former_mouth.animation_data.action
        track = next((f for f in act.fcurves if f.data_path == "scale" and f.array_index == 2), None)
        if track:
            for key in track.keyframe_points:
                value = max(0,min(1,(key.co.y-.010)/.020))
                speech.value = value
                speech.keyframe_insert("value", frame=key.co.x)
                smile.value = .15+.50*value
                smile.keyframe_insert("value", frame=key.co.x)

    face_cloud = [to_head(source[i]) for i in face_ids]
    rng = random.Random(rig.name)
    for side in (-1,1):
        center = to_head(landmarks["helper-r-eye" if side<0 else "helper-l-eye"])
        center.y -= .003
        radius = .0143
        sphere("Human eyeball",center,(radius,radius,radius),sclera,rig)
        iris_center = center + V((0,-radius+.0010,0))
        sphere("Corneal iris edge",iris_center,(.0064,.00135,.0064),iris_rim,rig)
        sphere("Iris color",iris_center+V((0,-.00065,0)),(.0057,.00110,.0057),iris,rig)
        sphere("Pupil and clear coat",iris_center+V((0,-.00145,0)),(.0027,.00085,.0027),pupil,rig)
        brow = []
        for j in range(31):
            phase = j/30
            x = center.x+side*(-.016+.044*phase)
            z = center.z+.022+.0065*math.sin(math.pi*phase)+rng.uniform(-.0007,.0007)
            nearest = sorted(face_cloud,key=lambda p:(p.x-x)**2+(p.z-z)**2)[:10]
            y = min(p.y for p in nearest)-.0012
            brow.append([(x,y,z),(x+side*.0013,y-.0005,z+.0024),
                         (x+side*.003,y,z+.0035*(1-.7*phase))])
        bone_curve("Individual eyebrow hairs",brow,rig,hair,.00048)

    if not visitor:
        scalp = []
        for face in anatomy["faces"]["face"]:
            pts = [to_head(source[i]) for i in face]
            if all(p.z>1.555+max(0,-p.y)*.47 for p in pts):
                scalp.append(face)
        def hair_fit(p):
            co = to_head(p)
            co.x *= 1.075
            co.y *= 1.10
            co.z += .014
            return co
        if scalp:
            mesh("Close-cropped scalp",source,scalp,hair_fit,rig,"head",hair,None)
            strands = []
            for i in {i for f in scalp for i in f}:
                if rng.random()<.49:
                    continue
                x,y,z=hair_fit(source[i])
                strands.append([(x,y,z),(x+.0018,y+.0018,z+.0048),(x+.003,y+.004,z+.0022)])
            bone_curve("Short curls",strands,rig,hair_glints,.00065)

    wrist = V(landmarks["joint-l-hand"])
    finger_base = V(landmarks["joint-l-hand-3"])
    original_axis = (finger_base-wrist).normalized()
    for suffix,sign in (("L",1),("R",-1)):
        bone = rig.data.bones["hand."+suffix]
        destination = bone.head_local
        axis = (bone.tail_local-destination).normalized()
        convert = Matrix.Diagonal((sign,-1,1))
        rotate = (convert@V((original_axis.x,original_axis.z,original_axis.y))).rotation_difference(axis)
        def to_hand(p):
            px,py,pz = V(p)-wrist
            return destination+rotate@(convert@V((px,pz,py)))*.084
        mesh(f"{rig.name} | jointed hand {suffix}",source,anatomy["faces"]["hand"],
             to_hand,rig,"hand."+suffix,skin,lambda p:palette,mirrored=sign<0)
    rig["anatomy"] = "MakeHuman CC0 head and hand surfaces, original performance armature"


for name, visitor, kind, number in (
    ("Singer",False,"Singer",0), ("Visitor • yellow beanie",True,"Visitor",0),
    ("Regular A",False,"Singer",1), ("Regular B",False,"Singer",2),
):
    refine(bpy.data.objects[name],visitor,kind,number)

scene.frame_set(1)
args.output.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
if args.preview:
    args.preview.mkdir(parents=True,exist_ok=True)
    scene.render.use_sequencer=False
    scene.render.resolution_percentage=40
    scene.render.image_settings.file_format="PNG"
    scene.cycles.samples=22
    scene.cycles.use_denoising=False
    for name,frame in (("visitor",238),("singer",625),("window",1720),("walking",2060)):
        scene.frame_set(frame)
        scene.render.filepath=str(args.preview.resolve()/f"{name}.png")
        bpy.ops.render.render(write_still=True)
