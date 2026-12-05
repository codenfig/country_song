"""Stage I See You in the generated Alpine village (Blender 4.3+)."""
import argparse
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

parser=argparse.ArgumentParser()
parser.add_argument("--village",type=Path,required=True)
parser.add_argument("--song",type=Path,required=True)
parser.add_argument("--walk",type=Path)
parser.add_argument("--output",type=Path,required=True)
parser.add_argument("--stills",type=Path)
args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
bpy.ops.wm.open_mainfile(filepath=str(args.village.resolve()))
s=bpy.context.scene
s.timeline_markers.clear()
FPS=30
END=6217
s.render.fps=FPS
s.frame_end=END
s.render.resolution_x=1920
s.render.resolution_y=1080
s.render.resolution_percentage=100
rng=random.Random(21)
pi=math.pi
sin,cos=math.sin,math.cos
V=Vector

def mat(name,rgb,rough=.56,metal=0):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*rgb,1)
    p.inputs["Roughness"].default_value=rough
    p.inputs["Metallic"].default_value=metal
    return m

skin=mat("Peach warm skin",(.78,.38,.21))
skin2=mat("Singer warm brown skin",(.43,.20,.11))
blush=mat("Warm cheek",(.72,.23,.17))
hair=mat("Bob • espresso",(.043,.025,.018),.35)
hair_light=mat("Bob • warm strand",(.079,.044,.03),.42)
hair2=mat("Singer dark curls",(.056,.033,.026))
yellow=mat("Golden knit and jersey",(.97,.57,.028))
hat_band=mat("Honey knit cuff",(.80,.42,.024))
khaki=mat("Sand canvas",(.55,.47,.33))
ivory=mat("Ivory",(.87,.81,.67))
teal=mat("Singer moss teal",(.042,.25,.25))
navy=mat("Denim",(.052,.085,.13))
apron=mat("Ochre café apron",(.47,.23,.092))
eye_white=mat("Eye whites",(.96,.91,.79),.34)
iris=mat("Deep chestnut irises",(.12,.052,.026),.32)
pupil=mat("Glossy pupil",(.008,.005,.004),.17)
ink=mat("Deep brown lash and brow",(.046,.019,.012))
lip=mat("Soft coral lip",(.45,.116,.065))
mouth=mat("Mouth interior",(.13,.028,.025))
oak=mat("Café honey oak",(.38,.174,.072))
dark_oak=mat("Café walnut",(.18,.067,.028))
cream=mat("Café cream plaster",(.79,.67,.47))
floor=mat("Café terracotta",(.40,.21,.13))
copper=mat("Bell brass",(.62,.32,.085),.28,.65)
linen=mat("Blue striped linen",(.21,.46,.52))
ceramic=mat("Porcelain",(.94,.85,.65))
coffee=mat("Coffee",(.08,.027,.009),.30)
paper=mat("Kraft paper",(.56,.32,.135))
peach_mat=mat("Peach skin",(.98,.30,.085),.64)
leaf_mat=mat("Peach leaf",(.13,.28,.033))
window_glass=mat("Window glass",(.82,.91,.89),.045)
pane_nodes=window_glass.node_tree.nodes
pane_nodes.clear()
pane_output=pane_nodes.new("ShaderNodeOutputMaterial")
pane_shader=pane_nodes.new("ShaderNodeBsdfTransparent")
pane_shader.inputs["Color"].default_value=(.94,.97,.965,1)
window_glass.node_tree.links.new(pane_shader.outputs[0],pane_output.inputs["Surface"])

def attach(obj,bone,rig):
    if rig is None:
        return
    if obj.type == "MESH":
        obj.parent=rig
        group=obj.vertex_groups.new(name=bone)
        group.add(list(range(len(obj.data.vertices))),1.0,'REPLACE')
        mod=obj.modifiers.new("Character deformation",'ARMATURE')
        mod.object=rig
    else:
        rest=rig.data.bones[bone]
        obj.parent=rig
        obj.parent_type='BONE'
        obj.parent_bone=bone
        obj.matrix_parent_inverse=(rest.matrix_local@Matrix.Translation((0,rest.length,0))).inverted()

def finish(obj,name,m,bone=None,rig=None):
    obj.name=name
    obj.data.materials.append(m)
    if obj.type=="MESH":
        for p in obj.data.polygons:
            p.use_smooth=True
    attach(obj,bone,rig)
    return obj

def template(operator,**settings):
    operator(**settings)
    obj=bpy.context.object
    mesh=obj.data.copy()
    bpy.data.objects.remove(obj,do_unlink=True)
    return mesh

unit_sphere=template(bpy.ops.mesh.primitive_uv_sphere_add,segments=20,ring_count=12)
unit_cube=template(bpy.ops.mesh.primitive_cube_add,size=1)
unit_cylinder=template(bpy.ops.mesh.primitive_cylinder_add,vertices=28,radius=1,depth=1)

def mesh_instance(name,mesh,location):
    obj=bpy.data.objects.new(name,mesh.copy())
    s.collection.objects.link(obj)
    obj.location=location
    return obj

def sphere(name,xyz,scale,m,bone=None,rig=None):
    obj=mesh_instance(name,unit_sphere,xyz)
    obj.scale=scale
    return finish(obj,name,m,bone,rig)

def box(name,xyz,dimensions,m,radius=.024):
    obj=mesh_instance(name,unit_cube,xyz)
    obj.data.transform(Matrix.Diagonal((*dimensions,1)))
    obj.data.materials.append(m)
    if radius:
        bevel=obj.modifiers.new("Soft edges",'BEVEL')
        bevel.width=radius
        bevel.segments=2
    return obj

def cylinder(name,xyz,radius,depth,m):
    obj=mesh_instance(name,unit_cylinder,xyz)
    obj.scale=(radius,radius,depth)
    return finish(obj,name,m)

def curve(name,points,radii,thickness,m,bone=None,rig=None):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'
    data.bevel_depth=thickness
    data.bevel_resolution=3
    spline=data.splines.new('BEZIER')
    spline.bezier_points.add(len(points)-1)
    for p,c,r in zip(spline.bezier_points,points,radii):
        p.co=c
        p.radius=r
        p.handle_left_type=p.handle_right_type='AUTO'
    obj=bpy.data.objects.new(name,data)
    s.collection.objects.link(obj)
    return finish(obj,name,m,bone,rig)

def loft(name,rings,m,bone,rig):
    count=24
    vertices=[(x+rx*cos(j*2*pi/count),y+ry*sin(j*2*pi/count),z) for z,x,y,rx,ry in rings for j in range(count)]
    faces=[(i*count+j,i*count+(j+1)%count,(i+1)*count+(j+1)%count,(i+1)*count+j)
           for i in range(len(rings)-1) for j in range(count)]
    faces.extend((tuple(reversed(range(count))),tuple(range(len(vertices)-count,len(vertices)))))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    obj=bpy.data.objects.new(name,mesh)
    s.collection.objects.link(obj)
    finish(obj,name,m,bone,rig)
    sub=obj.modifiers.new("Soft sculpted form",'SUBSURF')
    sub.levels=1
    sub.render_levels=1
    return obj

bones={
 "hips":((0,0,.81),(0,0,1.02),None),
 "chest":((0,0,1.02),(0,0,1.34),"hips"),
 "head":((0,0,1.34),(0,0,1.78),"chest"),
}
for side,d in (("L",1),("R",-1)):
    bones.update({
        "upper."+side:((d*.213,0,1.25),(d*.26,0,1.015),"chest"),
        "fore."+side:((d*.26,0,1.015),(d*.288,-.019,.795),"upper."+side),
        "hand."+side:((d*.288,-.019,.795),(d*.29,-.04,.70),"fore."+side),
        "thigh."+side:((d*.118,0,.85),(d*.13,0,.485),"hips"),
        "shin."+side:((d*.13,0,.485),(d*.132,.005,.113),"thigh."+side),
        "foot."+side:((d*.132,.005,.113),(d*.132,-.15,.07),"shin."+side),
    })

def limb(name,a,b,r1,r2,m,bone,rig):
    a,b=V(a),V(b)
    obj=sphere(name,(a+b)/2,(r1,r2,(b-a).length*.61),m,bone,rig)
    obj.rotation_euler=(b-a).to_track_quat('Z','Y').to_euler()
    return obj

def character(name,visitor,extra=False):
    arm=bpy.data.armatures.new(name+" skeleton")
    rig=bpy.data.objects.new(name,arm)
    s.collection.objects.link(rig)
    rig.show_in_front=True
    rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='EDIT')
    for n,(head,tail,parent) in bones.items():
        b=arm.edit_bones.new(n)
        b.head,b.tail=head,tail
        if parent:
            b.parent=arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    rig["role"]=name
    for p in rig.pose.bones:
        p.rotation_mode='XYZ'
    warm=skin if visitor else skin2
    top=yellow if visitor else (navy if extra else teal)
    pants=khaki if visitor else navy
    hair_m=hair if visitor else hair2
    loft(name+" shirt",[(.78,0,0,.14,.088),(.83,0,0,.214,.122),(1.0,0,0,.182,.116),
        (1.17,0,0,.215,.111),(1.285,0,0,.224,.096),(1.32,0,0,.12,.075)],top,"chest",rig)
    sphere("Shorts or trousers waist",(0,0,.79),(.205,.117,.136),pants,"hips",rig)
    sphere("Neck",(0,0,1.34),(.077,.075,.106),warm,"head",rig)
    loft(name+" sculpted face",[(1.383,0,-.032,.059,.060),(1.414,0,-.043,.128,.106),
        (1.49,0,-.016,.202,.151),(1.608,0,.005,.242,.181),(1.735,0,.018,.234,.170),
        (1.83,0,.025,.181,.141),(1.875,0,.027,.063,.064)],warm,"head",rig)
    for d in (-1,1):
        sphere("Ear",(d*.224,-.006,1.56),(.038,.048,.066),warm,"head",rig)
        sphere("Eye socket",(d*.096,-.147,1.61),(.067,.033,.051),ink,"head",rig)
        sphere("Eye white",(d*.096,-.161,1.607),(.059,.025,.044),eye_white,"head",rig)
        sphere("Iris",(d*.095,-.184,1.605),(.034,.014,.039),iris,"head",rig)
        sphere("Pupil",(d*.096,-.196,1.606),(.020,.007,.025),pupil,"head",rig)
        sphere("Eye catchlight",(d*.095-.008,-.202,1.620),(.008,.004,.009),eye_white,"head",rig)
        curve("Eyebrow",[(d*.046,-.174,1.675),(d*.093,-.182,1.692),(d*.149,-.151,1.681)],[.72,1,.55],.010,ink,"head",rig)
        sphere("Cheek",(d*.130,-.160,1.545),(.047,.012,.019),blush if visitor else warm,"head",rig)
    sphere("Nose",(0,-.184,1.557),(.038,.041,.031),warm,"head",rig)
    smile=curve("Smile corners",[(-.053,-.174,1.498),(0,-.195,1.484),(.053,-.174,1.498)],[.42,1,.42],.007,lip,"head",rig)
    open_mouth=sphere("Animated mouth",(0,-.184,1.494),(.045,.015,.012),mouth,"head",rig)
    if visitor:
        sphere("Rounded bob back",(0,.088,1.642),(.257,.165,.234),hair,"head",rig)
        for d in (-1,1):
            for j in range(5):
                curve("Bob curl",[(d*(.156+j*.008),.018,1.776),(d*(.230+j*.008),-.035,1.61),
                     (d*(.226+j*.004),-.112,1.482+j*.008),(d*(.153+j*.006),-.138,1.485+j*.010)],
                     [1,.99,.91,.20],.037,hair if j%3 else hair_light,"head",rig)
            for j in range(7):
                curve("Side swept fringe",[(d*(.028+j*.012),-.089,1.840),
                     (d*(.052+j*.016),-.158,1.774),(d*(.082+j*.018),-.174+j*.003,1.707-j*.003)],
                     [.55,1,.35],.023,hair if j%3 else hair_light,"head",rig)
        loft("Yellow beanie",[(1.739,0,.018,.229,.174),(1.773,0,.031,.251,.190),
             (1.845,-.018,.039,.252,.196),(1.925,-.033,.065,.197,.159),
             (1.989,-.057,.089,.126,.105),(2.048,-.093,.108,.055,.051),
             (2.057,-.100,.111,.009,.010)],yellow,"head",rig)
        loft("Folded yellow cuff",[(1.743,0,.018,.230,.179),(1.755,0,.019,.254,.198),
             (1.799,0,.027,.260,.202),(1.832,-.005,.040,.252,.193)],hat_band,"head",rig)
        for j in range(44):
            a=j*2*pi/44
            curve("Knit rib",[(.251*cos(a),.019+.196*sin(a),1.760),(.260*cos(a),.024+.200*sin(a),1.791),
                  (.254*cos(a),.040+.191*sin(a),1.821)],[.45,1,.4],.0027,yellow,"head",rig)
    else:
        sphere("Curly hair base",(0,.046,1.769),(.235,.169,.143),hair_m,"head",rig)
        for j in range(29):
            a=j*2.39996
            r=math.sqrt(j/29)
            sphere("Sculpted curls",(.208*r*cos(a),.044+.144*r*sin(a),1.77+.109*math.sqrt(1-r*r)),
                   (.052,.044,.053),hair_m,"head",rig)
        if not extra:
            loft("Café apron",[(.75,0,-.028,.161,.105),(.82,0,-.040,.185,.110),
                 (1.03,0,-.050,.165,.092),(1.18,0,-.063,.113,.057)],apron,"chest",rig)
            curve("Apron neck strap",[(-.105,-.135,1.139),(-.082,-.103,1.285),(0,-.082,1.31),
                  (.083,-.103,1.285),(.105,-.135,1.139)],[1]*5,.009,apron,"chest",rig)
    for side,d in (("L",1),("R",-1)):
        def shape(label,a,b,r1,r2,m,part):
            return limb(label,a,b,r1,r2,m,part+"."+side,rig)
        for part,m,r in (("upper",top,.073),("fore",warm,.051),("thigh",pants,.092),("shin",ivory if visitor else pants,.064)):
            a,b,_=bones[part+"."+side]
            if part=="shin" and visitor:
                sphere("Bare knee",(d*.13,0,.474),(.070,.067,.105),warm,"shin."+side,rig)
                a=(d*.13,.003,.40)
            shape(part,a,b,r,r*.88,m,part)
        sphere("Hand",(d*.288,-.032,.759),(.052,.040,.067),warm,"hand."+side,rig)
        sphere("Thumb",(d*.255,-.057,.771),(.021,.019,.047),warm,"hand."+side,rig)
        sphere("Sneaker",(d*.132,-.069,.072),(.079,.133,.063),ivory,"foot."+side,rig)
        sphere("Sneaker sole",(d*.132,-.075,.030),(.081,.137,.025),khaki,"foot."+side,rig)
        for j in range(3):
            curve("Sneaker lace",[(d*.132-.032,-.11+j*.025,.116),(d*.132,-.115+j*.025,.128),
                (d*.132+.032,-.11+j*.025,.116)],[.6,1,.6],.004,ink,"foot."+side,rig)
    return rig,open_mouth

C=V((-8,-1.0,0))
def w(p):
    return V(p)+C

def block(name,p,dim,m,r=.025):
    return box(name,w(p),dim,m,r)

def round_at(name,p,r,h,m):
    return cylinder(name,w(p),r,h,m)

def label(name,body,p,size,m,rot=(pi/2,0,0)):
    font=bpy.data.curves.new(name,'FONT')
    font.body=body
    font.align_x='CENTER'
    font.align_y='CENTER'
    font.size=size
    font.extrude=.002
    ob=bpy.data.objects.new(name,font)
    s.collection.objects.link(ob)
    ob.location=w(p)
    ob.rotation_euler=rot
    ob.data.materials.append(m)
    return ob

def area(name,p,target,power,color,size):
    d=bpy.data.lights.new(name,'AREA')
    d.energy=power
    d.color=color
    d.shape='DISK'
    d.size=size
    ob=bpy.data.objects.new(name,d)
    s.collection.objects.link(ob)
    ob.location=w(p)
    ob.rotation_euler=(w(target)-ob.location).to_track_quat('-Z','Y').to_euler()
    return d

block("Café floor",(0,-.94,.075),(6.54,4.95,.16),floor)
for j in range(11):
    for i in range(14):
        block("Terracotta floor tile",(-3.03+i*.467,-3.18+j*.45,.155),(.452,.435,.028),floor,.009)
for p,dim in [((0,1.53,1.52),(6.6,.16,3.05)),((-3.28,-.94,1.52),(.17,5.0,3.04)),
              ((3.28,-.94,1.52),(.17,5.0,3.04)),((0,-3.40,2.78),(6.64,.18,.64)),
              ((-2.88,-3.40,1.34),(.76,.18,2.67)),((-1.15,-3.4,1.32),(.64,.18,2.64)),
              ((1.50,-3.40,.36),(3.72,.18,.72))]:
    block("Café plaster walls",p,dim,cream)
block("Dark wood ceiling",(0,-.94,3.17),(6.7,5.12,.15),dark_oak)
for i in range(17):
    ob=block("Burgundy roof tile strip",(-3.31+i*.414,-1.0,3.32),(.415,5.21,.21),lip,.06)
for z in (.73,2.47):
    block("Window oak frame",(1.43,-3.41,z),(3.75,.17,.11),oak)
for x in (-.42,.53,1.47,2.40,3.28):
    block("Window mullion",(x,-3.41,1.60),(.063,.15,1.80),oak)
glass=block("Window glazing",(1.43,-3.46,1.59),(3.68,.016,1.67),window_glass,0)
block("Storefront sign",(1.08,-3.55,2.805),(3.74,.10,.40),dark_oak)
label("Café sign","PEACH & PINE CAFÉ",(1.08,-3.606,2.80),.225,ivory)
block("Menu board",(-1.5,1.42,2.14),(1.95,.11,1.02),dark_oak)
label("Menu top","PEACH & PINE",(-1.50,1.353,2.40),.18,ivory)
label("Menu bottom","COFFEE   /   PIE",(-1.50,1.353,2.04),.15,ivory)
for z in (1.04,1.48,1.91):
    block("Cup shelf",(1.43,1.37,z),(2.93,.34,.073),oak)
    for j in range(8):
        round_at("Cup on shelf",(.15+j*.35,1.24,z+.085),.062,.101,ivory if j%3 else linen)
block("Counter cabinet",(-1.48,.13,.605),(3.30,.76,.91),oak)
block("Counter top",(-1.48,.13,1.099),(3.44,.94,.11),dark_oak)
for i in range(14):
    block("Counter timber fluting",(-3.03+i*.237,-.273,.60),(.042,.05,.82),dark_oak,.012)
block("Service rug",(-1.73,-2.57,.182),(1.31,.67,.02),linen,.008)
for x in (-.23,-.84):
    round_at("Counter stool seat",(x,-.76,.651),.237,.069,oak)
    for a in (0,2.094,4.189):
        round_at("Counter stool leg",(x+.13*cos(a),-.76+.13*sin(a),.407),.026,.44,dark_oak)

def pivot(name,p):
    obj=bpy.data.objects.new(name,None)
    s.collection.objects.link(obj)
    obj.location=w(p)
    return obj

def parent_preserve(obj,parent):
    obj.parent=parent
    obj.matrix_parent_inverse=parent.matrix_basis.inverted()

door=pivot("Café door hinge",(-2.50,-3.405,.16))
for p,dim,m in [((-1.99,-3.405,.51),(1.01,.13,.68),oak),((-2.47,-3.405,1.28),(.095,.13,2.23),oak),
                ((-1.51,-3.405,1.28),(.095,.13,2.23),oak),((-1.99,-3.405,2.37),(1.06,.13,.10),oak)]:
    parent_preserve(block("Glazed café door",p,dim,m),door)
parent_preserve(sphere("Door handle",w((-1.65,-3.50,1.21)),(.046,.036,.046),copper),door)
bell=pivot("Door bell swing",(-1.98,-3.28,2.60))
parent_preserve(sphere("Brass bell",w((-1.98,-3.28,2.49)),(.092,.091,.103),copper),bell)
parent_preserve(round_at("Bell rim",(-1.98,-3.28,2.446),.106,.036,copper),bell)
parent_preserve(sphere("Bell clapper",w((-1.98,-3.28,2.411)),(.026,.026,.041),copper),bell)
round_at("Window table",(1.51,-1.94,.91),.68,.092,oak)
round_at("Window table base",(1.51,-1.94,.53),.075,.72,dark_oak)
round_at("Window table pedestal",(1.51,-1.94,.23),.30,.083,dark_oak)

def chair(name,p,angle):
    x,y,z=p
    root=pivot(name,p)
    for q,dim in [((x,y,z+.52),(.41,.43,.08)),((x,y+.205,z+.79),(.42,.072,.43))]:
        parent_preserve(block(name,q,dim,oak),root)
    for dx in (-.16,.16):
        for dy in (-.16,.16):
            parent_preserve(round_at("Chair leg",(x+dx,y+dy,z+.265),.027,.49,dark_oak),root)
    root.rotation_euler.z=angle
    return root

singer_chair=chair("Singer chair",(.70,-1.94,.16),-pi/2)
chair("Visitor chair",(2.27,-1.94,.16),pi/2)
area("Café window bounce",(1,-2.6,2.7),(0,-.5,1),340,(1,.87,.67),3.1)
area("Café soft overhead",(-1.4,.4,2.93),(-1.2,-1.0,1.1),325,(1,.82,.61),3)
evening=area("Storefront light",(1,-3.69,2.47),(1,-4.8,.84),0,(1,.65,.26),2.1)

def mug(name,p):
    root=pivot(name,p)
    x,y,z=p
    for ob in (
        round_at(name,p,.082,.141,ceramic),
        round_at("Coffee surface",(x,y,z+.072),.067,.004,coffee),
        curve("Mug handle",[w((x+.060,y,z+.046)),w((x+.132,y,z+.031)),
            w((x+.139,y,z-.030)),w((x+.061,y,z-.046))],[1]*4,.015,ceramic),
    ):
        parent_preserve(ob,root)
    return root

sliding_mug=mug("Regular's sliding mug",(-.45,-.19,1.23))
mug("Singer's coffee",(1.20,-1.94,1.035))
mug("Visitor's coffee",(1.82,-1.68,1.035))
napkin=block("Folded napkin",(1.19,-2.16,.967),(.22,.17,.020),linen)

def peach(name,p):
    root=pivot(name,p)
    x,y,z=p
    for d in (-1,1):
        parent_preserve(sphere(name,w((x+d*.018,y,z)),(.063,.068,.067),peach_mat),root)
    parent_preserve(sphere("Peach leaf",w((x+.025,y,z+.065)),(.044,.019,.009),leaf_mat),root)
    return root

fruit=peach("Rolling peach",(-1.7,-.09,1.225))
for j in range(4):
    peach("Peach on window table",(1.51+(j%2)*.14,-1.77+(j//2)*.15,1.035))
bag=pivot("Folded peach sack",(-1.92,-2.80,1.13))
bag_ob=block("Kraft fruit sack",(-1.92,-2.80,1.13),(.30,.22,.40),paper,.055)
parent_preserve(bag_ob,bag)
for dx,dy,dz in ((-.087,.031,.18),(.055,.015,.19),(.005,-.041,.219)):
    p=peach("Peach in paper sack",(-1.92+dx,-2.80+dy,1.13+dz))
    parent_preserve(p,bag)
basket=pivot("Returning empty peach basket",(1.82,-3.9,1.03))
for ob in (round_at("Basket",(1.82,-3.9,1.03),.16,.19,paper),
           curve("Basket handle",[w((1.66,-3.9,1.10)),w((1.82,-3.9,1.29)),w((1.98,-3.9,1.10))],[1,1,1],.015,oak)):
    parent_preserve(ob,basket)

print("Café and props built",flush=True)
singer=character("Singer",False)
visitor=character("Visitor • yellow beanie",True)
regular_a=character("Regular A",False,True)
regular_b=character("Regular B",False,True)
regular_a[0].scale=(.87,.87,.87)
regular_b[0].scale=(.92,.92,.92)

def extract_walk(path):
    if path is None:
        return None
    previous=set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path.resolve()))
    imported=set(bpy.data.objects)-previous
    rig=next(o for o in imported if o.type=='ARMATURE')
    source_action=rig.animation_data.action
    start,end=(round(v) for v in source_action.frame_range)
    samples=[]
    for f in range(start,end+1):
        s.frame_set(f)
        hips=rig.matrix_world@next(b for b in rig.pose.bones if b.name.endswith(":Hips")).head
        row=[]
        for side in ("Left","Right"):
            foot=rig.matrix_world@next(b for b in rig.pose.bones if b.name.endswith(":"+side+"Foot")).head
            row.append((foot.y-hips.y,max(0,foot.z-.091)))
        samples.append(row)
    source_action.use_fake_user=True
    source_action.name="Source motion • Walking Left Turn (Mixamo)"
    for o in imported:
        bpy.data.objects.remove(o,do_unlink=True)
    return samples

walk_samples=extract_walk(args.walk)
print("Characters rigged and walk sampled",flush=True)

def gait(t,side):
    u=t%1
    d=0 if side=="L" else 1
    if walk_samples:
        last=len(walk_samples)-1
        j=min(last-1,int(u*last))
        blend=u*last-j
        a,b=walk_samples[j][d],walk_samples[j+1][d]
        blend_edges=min(1,u*12,(1-u)*12)
        return ((a[0]+(b[0]-a[0])*blend)*.64*blend_edges,
                (a[1]+(b[1]-a[1])*blend)*.63*blend_edges)
    angle=2*pi*u+d*pi
    return (.23*sin(angle),.10*max(0,cos(angle)))

# Positions use the café as origin. Facing values are degrees clockwise from
# the front of the café, with both leads facing into the scene at the window.
def actor(x,y,yaw,mode="idle",end=None,z=.17):
    return ((x,y,z),end or (x,y,z),math.radians(yaw),mode)

def shot(time,chapter,title,camera,target,lens,lead,guest,camera_end=None,target_end=None):
    return dict(time=time,chapter=chapter,title=title,camera=camera,target=target,lens=lens,
                lead=lead,guest=guest,camera_end=camera_end,target_end=target_end)

S=actor
counter=S(-1.46,.70,4)
at_counter=S(-1.72,-.65,182)
seated_s=S(.70,-1.94,90,"sit")
seated_v=S(2.25,-1.94,-90,"sit")
story=[
    shot(0,"Opening","Door bell",(-2.89,-2.19,2.28),(-1.98,-3.29,2.47),58,counter,S(-2.08,-4.9,180,"bag",(-2.03,-3.2,.17))),
    shot(5,"Verse 1","Peaches through the door",(-2.79,1.04,1.68),(-2.05,-3.19,1.39),33,counter,S(-2.05,-3.19,180,"bag",(-1.80,-.59,.17)),(-2.64,1.09,1.67),(-1.80,-.59,1.39)),
    shot(12,"Verse 1","Runaway peach",(-2.95,-.69,1.40),(-1.96,-.17,1.22),55,S(-1.46,.70,4,"catch"),S(-1.78,-.62,180,"bag"),(-2.38,-.71,1.42),(-1.53,-.05,1.27)),
    shot(17,"Verse 1","The joke and the stumble",(-2.59,-1.15,1.72),(-1.44,.43,1.57),54,S(-1.46,.66,-6,"stumble"),S(-1.95,-.65,168,"wait")),
    shot(24,"Verse 1","The peach goes back",(-3.04,-1.47,1.62),(-1.62,-.02,1.42),37,S(-1.46,.67,-6,"offer"),S(-1.75,-.66,182,"reach")),
    shot(30,"Pre-Chorus 1","Raised finger",(-.41,-.58,1.57),(-1.46,.50,1.66),55,S(-1.46,.67,-8,"point"),at_counter),
    shot(36,"Pre-Chorus 1","A mug and two innocent regulars",(-2.84,-1.82,1.59),(-.92,-.53,1.22),33,S(-1.46,.67,-8,"stumble"),S(-1.66,-.72,173,"sit")),
    shot(44,"Chorus 1","The visitor at the window",(.25,-1.03,1.43),(2.22,-1.90,1.41),61,S(.70,-1.94,90,"napkin"),S(2.25,-1.94,-90,"roll")),
    shot(49,"Chorus 1","The singer looks up",(2.85,-1.11,1.48),(.73,-1.94,1.40),58,S(.70,-1.94,90,"napkin"),seated_v),
    shot(54,"Chorus 1","The shared laugh",(1.45,.09,1.57),(1.49,-1.94,1.28),36,S(.70,-1.94,78,"sitlaugh"),S(2.25,-1.94,-78,"sitlaugh")),
    shot(64,"Verse 2","Seven silly sailors",(-.8,-7.52,1.63),(-.95,-5.47,1.20),33,
         S(-1.61,-4.90,75,"walktalk",(3.7,-4.93,.17)),S(-.90,-5.66,82,"walktalk",(4.50,-5.69,.17)),
         (4.47,-7.66,1.63),(4.46,-5.40,1.26)),
    shot(73,"Verse 2","The second try",(4.07,-7.26,1.65),(4.57,-5.12,1.51),42,
         S(3.7,-4.93,63,"walktalk",(7.90,-4.46,.17)),S(4.50,-5.69,64,"walktalk",(8.65,-5.22,.17)),
         (8.40,-6.93,1.67),(8.39,-4.80,1.51)),
    shot(81,"Verse 2","The fork",(6.15,-10.64,3.65),(8.87,-4.54,1.07),33,
         S(7.90,-4.46,24,"point",(8.91,-4.20,.17)),S(8.65,-5.22,90,"backwalk",(11.43,-4.22,.17))),
    shot(90,"Verse 2","Choosing the longer street",(8.67,-9.3,2.0),(11.49,-3.15,1.1),37,
         S(8.91,-4.20,118,"walk",(12.62,-2.81,.17)),S(11.43,-4.22,119,"walktalk",(13.35,-3.57,.17))),
    shot(101,"Pre-Chorus 2","Through the café glass",(2.20,-1.53,1.55),(4.1,-4.38,1.34),31,
         S(5.4,-4.70,-90,"walk",(.56,-4.23,.17)),S(4.55,-4.24,-90,"walk",(1.56,-4.16,.17)),(1.62,-1.62,1.56),(1.28,-4.20,1.29)),
    shot(108,"Pre-Chorus 2","This time they wait",(1.47,-6.46,1.61),(1.04,-4.20,1.49),46,
         S(.56,-4.23,73,"stumble"),S(1.56,-4.16,-75,"wait")),
    shot(117,"Chorus 2","Laugh against the window",(2.09,-6.46,1.65),(1.01,-4.15,1.44),42,
         S(.56,-4.23,70,"laugh"),S(1.56,-4.16,-63,"lean")),
    shot(124,"Chorus 2","The hand offer",(1.05,-6.49,1.56),(1.09,-4.27,1.37),42,
         S(.56,-4.23,66,"hold"),S(1.50,-4.27,-62,"hold")),
    shot(131,"Chorus 2","The shop lights come on",(-.36,-4.15,1.84),(1.53,-5.56,1.36),34,
         S(.56,-4.23,14,"walkhold",(2.90,-9.0,.17)),S(1.24,-4.30,14,"walkhold",(3.57,-9.10,.17)),
         (1.92,-7.78,1.85),(3.03,-9.62,1.37)),
    shot(143,"Bridge","Let the pauses play",(4.04,-11.42,1.73),(3.23,-9.18,1.48),47,
         S(2.90,-9.0,55,"bridge"),S(3.57,-9.10,-42,"squeeze")),
    shot(163,"Final Chorus","Bell and empty basket",(-2.94,-2.07,2.13),(-1.97,-3.43,1.63),38,
         S(-1.68,-4.93,178,"walk",(-1.58,-1.05,.17)),S(-2.13,-4.11,180,"bag",(-2.13,-.71,.17))),
    shot(172,"Final Chorus","The last peach",(2.86,-.48,1.67),(1.47,-1.94,1.18),40,
         seated_s,S(2.25,-1.94,-87,"roll")),
    shot(182,"Final Chorus","Pull the chair around",(1.35,.23,1.68),(1.55,-1.95,1.25),36,
         S(.70,-1.94,43,"chair",(1.75,-2.29,.17)),S(2.25,-1.94,-65,"sitlaugh"),
         (1.25,.42,1.78),(1.65,-2.06,1.24)),
    shot(195,"Outro","One more tongue twister",(2.15,-.61,1.51),(1.92,-2.14,1.40),49,
         S(1.75,-2.29,121,"sitlaugh"),S(2.25,-1.94,-58,"sitlaugh")),
]

def smooth(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)

def mix(a,b,t):
    return V(a).lerp(V(b),t)

def frame(sec):
    return min(END,round(sec*FPS)+1)

def aim_rotation(name,desired,parent_pose):
    rest=rig_rest[name]
    parent=bones[name][2]
    local_rest=rig_rest[parent].inverted()@rest if parent else rest
    return (local_rest.inverted() @ parent_pose.inverted() @ desired).to_euler('XYZ')

def bone_pose(name,start,end):
    rest=rig_rest[name]
    direction=(end-start).normalized()
    axis=(rest.to_3x3()@V((0,1,0))).normalized()
    rotated=axis.rotation_difference(direction).to_matrix()@rest.to_3x3()
    posed=rotated.to_4x4()
    posed.translation=start
    return posed

def point_joint(a,b,length1,length2,direction):
    axis=b-a
    dist=min(max(axis.length,.018),length1+length2-.001)
    axis.normalize()
    along=(dist*dist+length1*length1-length2*length2)/(2*dist)
    normal=direction-axis*direction.dot(axis)
    if normal.length<.001:
        normal=V((1,0,0))
    normal.normalize()
    return a+axis*along+normal*math.sqrt(max(0,length1*length1-along*along)),a+axis*dist

rig_rest={n:singer[0].data.bones[n].matrix_local.copy() for n in bones}
bone_lengths={n:(V(t)-V(h)).length for n,(h,t,_) in bones.items()}

def pose(cast,spec,t,u,f):
    rig,face=cast
    p0,p1,yaw,mode=spec
    walking=mode.startswith("walk") or mode=="backwalk"
    seated=mode.startswith("sit") or mode in ("napkin","roll","chair")
    speech=mode in ("stumble","walktalk","bridge","point","sitlaugh","laugh","lean")
    laughter=mode in ("sitlaugh","laugh","lean")
    rhythm=sin(2*pi*t/.82)
    bob=(.021*cos(4*pi*t/1.22) if walking else .009*sin(t*2))
    fraction=(u if walking else smooth(u))
    if mode=="bag":
        fraction=min(1,u*1.75)
        walking=(u < .575 and p0!=p1)
    loc=mix(p0,p1,fraction)
    loc.z+=bob-(.255 if seated else 0)
    rig.location=w(loc)
    rig.rotation_euler.z=yaw+(sin(t*2)*.036 if walking else 0)
    for channel in ("location","rotation_euler"):
        rig.keyframe_insert(channel,frame=f)
    rig.pose.bones["head"].rotation_euler=(
        .11*sin(t*3) if laughter else (.11*(1-smooth(u*2)) if mode=="napkin" else .046*sin(t*2.7)),
        .050*sin(t*1.9), .11*sin(t*1.4)+(.15 if mode=="lean" else 0))
    rig.pose.bones["head"].keyframe_insert("rotation_euler",frame=f)
    face.scale.z=(.013+.017*abs(sin(t*14))*max(0,sin(u*pi))) if speech else .009
    face.keyframe_insert("scale",frame=f,index=2)

    contacts={}
    for side,d in (("L",1),("R",-1)):
        arm=f"upper.{side}"
        fore=f"fore.{side}"
        hand=f"hand.{side}"
        shoulder=V(bones[arm][0])
        reach=V((d*.286,-.045,.817))
        if walking:
            reach.y+=sin(2*pi*t/1.22+(pi if d==1 else 0))*.13
        if mode=="bag":
            reach=V((d*.142,-.302,1.02))
        if mode in ("catch","offer","reach","roll","napkin","hold","bridge","squeeze","walkhold"):
            active=(side=="R" if mode in ("catch","offer","roll","napkin","bridge") else side=="L")
            if mode in ("hold","walkhold"):
                active=side==("L" if rig==singer[0] else "R")
            if active:
                envelope=smooth(u*4) if mode not in ("hold","walkhold","squeeze") else smooth(u*8)
                reach=reach.lerp(V((d*.20,-.405,1.10 if mode!="napkin" else 1.08)),envelope)
        if mode in ("point","stumble","walktalk") and side=="L":
            energy=max(0,sin(u*pi))*(.78+.19*rhythm)
            reach=reach.lerp(V((d*.18,-.33,1.41 if mode=="point" else 1.17)),energy)
        if seated and mode not in ("roll","napkin"):
            reach=reach.lerp(V((d*.205,-.265,1.075)),.86)
        if mode=="lean" and side=="R":
            reach=V((-.24,-.15,1.18))
        elbow,wrist=point_joint(shoulder,reach,bone_lengths[arm],bone_lengths[fore],V((d*.75,.25,-1)))
        upper_pose=bone_pose(arm,shoulder,elbow)
        fore_pose=bone_pose(fore,elbow,wrist)
        hand_tip=wrist+(wrist-elbow).normalized()*.10
        hand_pose=bone_pose(hand,wrist,hand_tip)
        for name,matrix,parent in ((arm,upper_pose,rig_rest["chest"]),(fore,fore_pose,upper_pose),(hand,hand_pose,fore_pose)):
            pb=rig.pose.bones[name]
            pb.rotation_euler=aim_rotation(name,matrix,parent)
            pb.keyframe_insert("rotation_euler",frame=f)
        contacts[side]=w(loc)+Matrix.Rotation(rig.rotation_euler.z,3,'Z')@wrist.lerp(hand_tip,.55)
        thigh,shin,foot=(part+"."+side for part in ("thigh","shin","foot"))
        hip=V(bones[thigh][0])
        stride,lift=gait(t/1.22,side) if walking else (0,0)
        if mode=="backwalk":
            stride=-stride
        ankle=V((d*.132,stride-(.30 if seated else 0),.113+lift+(.255 if seated else -bob)))
        knee,ankle=point_joint(hip,ankle,bone_lengths[thigh],bone_lengths[shin],V((0,-1,0)))
        thigh_pose=bone_pose(thigh,hip,knee)
        shin_pose=bone_pose(shin,knee,ankle)
        foot_pose=bone_pose(foot,ankle,ankle+V((0,-.15,-.04-lift*.24)))
        for name,matrix,parent in ((thigh,thigh_pose,rig_rest["hips"]),(shin,shin_pose,thigh_pose),(foot,foot_pose,shin_pose)):
            pb=rig.pose.bones[name]
            pb.rotation_euler=aim_rotation(name,matrix,parent)
            pb.keyframe_insert("rotation_euler",frame=f)
    return contacts

def place(obj,f,p,rot=None):
    obj.location=p
    obj.keyframe_insert("location",frame=f)
    if rot is not None:
        obj.rotation_euler=rot
        obj.keyframe_insert("rotation_euler",frame=f)

def shot_camera(data,a,b):
    nm=data["title"]
    camera=bpy.data.objects.new(nm,bpy.data.cameras.new(nm))
    s.collection.objects.link(camera)
    camera.data.lens=data["lens"]
    camera.data.clip_end=300
    for f,p,target in ((a,data["camera"],data["target"]),
                       (b,data["camera_end"] or data["camera"],data["target_end"] or data["target"])):
        place(camera,f,w(p),(w(target)-w(p)).to_track_quat('-Z','Y').to_euler())
    if nm=="Peaches through the door":
        for f in range(a+5,b,5):
            fraction=(f-a)/(b-a)
            target=mix(data["target"],data["target_end"],min(1,fraction*1.75))
            position=mix(data["camera"],data["camera_end"],fraction)
            place(camera,f,w(position),(target-position).to_track_quat('-Z','Y').to_euler())
    marker=s.timeline_markers.new(data["chapter"]+" | "+nm,frame=a)
    marker.camera=camera
    return camera

def adjust_prop(obj,f,sec,visible,p,rotation=None):
    if not visible:
        p=V((0,0,-12))
    place(obj,f,p,rotation)

for index,data in enumerate(story):
    start=frame(data["time"])
    end=frame(story[index+1]["time"])-1 if index+1<len(story) else END
    cam=shot_camera(data,start,end)
    if index==0:
        s.camera=cam
    for f in sorted(set(range(start,end+1,5))|{end}):
        sec=(f-1)/FPS
        t=(f-start)/FPS
        u=(f-start)/max(1,end-start)
        lead=pose(singer,data["lead"],t,u,f)
        guest=pose(visitor,data["guest"],t,u,f)
        if index in (0,1):
            bag_pos=(guest["L"]+guest["R"])*.5+V((0,0,.08))
        else:
            bag_pos=w((-2.36,-.19,1.34))
        adjust_prop(bag,f,sec,sec<41,bag_pos,(0,.10*sin(t*3),0))
        if 12<=sec<17:
            p=mix(w((-2.22,-.08,1.22)),w((-1.57,-.07,1.22)),smooth((sec-12)/2.5))
            p=p.lerp(lead["R"],smooth((sec-15.1)*1.4))
        elif 17<=sec<24:
            p=lead["R"]
        elif 24<=sec<30:
            p=lead["R"].lerp(guest["L"],smooth((sec-25)/1.7))
        elif 44<=sec<49:
            p=mix(w((1.84,-1.98,1.035)),w((1.18,-1.98,1.035)),smooth((sec-45)/2.5))
        elif 172<=sec<195:
            p=guest["R"].lerp(w((1.49,-2.08,1.034)),smooth((sec-172.7)/2.2)) if sec<176 else w((1.49,-2.08,1.034))
        else:
            p=w((1.49,-2.08,1.034))
        adjust_prop(fruit,f,sec,12<=sec<30 or 44<=sec<49 or 172<=sec,p,(0,sec*2 if 12<=sec<15 or 44<=sec<49 else 0,0))
        if sec<166.6:
            basket_pos=(guest["L"]+guest["R"])*.5+V((0,0,-.12))
        else:
            basket_pos=guest["L"].lerp(w((-2.23,-.18,1.24)),smooth((sec-166.6)/1.9)) if sec<169 else w((-2.23,-.18,1.24))
        adjust_prop(basket,f,sec,163<=sec,basket_pos)
        if 12<=sec<17:
            place(napkin,f,w((1.19,-2.16,.967)))
        if 49<=sec<=54:
            place(napkin,f,w((1.19+.035*sin(t*3),-2.16,.967)),(0,0,.14*sin(t*2)))
        if 182<=sec<=195:
            place(singer_chair,f,mix(w((.70,-1.94,.16)),w((1.75,-2.29,.16)),smooth(u)),(0,0,-pi/2+smooth(u)*3.68))

print("Shot and character animation keyed",flush=True)
for sec in (0,29,36,39,44,100,106,108,136,165,207.2):
    f=frame(sec)
    a=S(-.30,-.85,167,"sit")
    b=S(-.91,-.90,190,"sit")
    if 100<=sec<=108:
        a=S(2.60,-1.94,125,"point")
        b=S(2.91,-1.36,175,"wait")
    pose(regular_a,a,sec%6,.5,f)
    pose(regular_b,b,sec%7,.5,f)
for sec,x in ((0,-.45),(36,-.45),(38.1,-1.53),(207.2,-1.53)):
    place(sliding_mug,frame(sec),w((x,-.19,1.23)))
for when in (1.2,164.0):
    for dt,angle in ((-.25,0),(0,0),(.75,-1.33),(3.4,-1.33),(4.4,0)):
        door.rotation_euler.z=angle
        door.keyframe_insert("rotation_euler",frame=frame(when+dt))
    for i in range(19):
        bell.rotation_euler.y=.27*sin(i*1.65)*math.exp(-i*.14)
        bell.keyframe_insert("rotation_euler",frame=frame(when+i*.085))
for sec,power in ((0,0),(123,0),(132,340),(207.2,340)):
    evening.energy=power
    evening.keyframe_insert("energy",frame=frame(sec))

# A packed copy of the song plays with the editorial camera cuts.
seq=s.sequence_editor_create()
strips=seq.strips if hasattr(seq,"strips") else seq.sequences
audio=strips.new_sound("I See You • soundtrack",str(args.song.resolve()),1,1)
bpy.ops.file.pack_all()
s.sync_mode='AUDIO_SYNC'
s.world.color=(.25,.25,.25)
s.use_nodes=True
nodes=s.node_tree.nodes
nodes.clear()
render_layer=nodes.new("CompositorNodeRLayers")
fade=nodes.new("CompositorNodeMixRGB")
fade.inputs[2].default_value=(0,0,0,1)
output=nodes.new("CompositorNodeComposite")
s.node_tree.links.new(render_layer.outputs["Image"],fade.inputs[1])
s.node_tree.links.new(fade.outputs[0],output.inputs["Image"])
for sec,amount in ((0,0),(202.5,0),(207.15,1)):
    fade.inputs[0].default_value=amount
    fade.inputs[0].keyframe_insert("default_value",frame=frame(sec))

# Unify interpolation so hand and gait samples play without overshoot.
for rig,face in (singer,visitor,regular_a,regular_b):
    for ob in (rig,face):
        if ob.animation_data and ob.animation_data.action:
            for channel in ob.animation_data.action.fcurves:
                for keyframe in channel.keyframe_points:
                    keyframe.interpolation='LINEAR'

s.render.engine='CYCLES'
s.cycles.samples=48
s.cycles.use_denoising=False
s.render.image_settings.file_format='FFMPEG'
s.render.ffmpeg.format='MPEG4'
s.render.ffmpeg.codec='H264'
s.render.ffmpeg.audio_codec='AAC'
s.render.filepath="//I-See-You.mp4"
s.frame_set(1)
for screen in bpy.data.screens:
    for area_ in screen.areas:
        if area_.type=='VIEW_3D':
            area_.spaces.active.region_3d.view_perspective='CAMERA'
args.output.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)

if args.stills:
    args.stills.mkdir(parents=True,exist_ok=True)
    s.render.use_sequencer=False
    s.render.resolution_percentage=28
    s.cycles.samples=16
    s.render.image_settings.file_format='PNG'
    for i,sec in enumerate((2,10,14.5,21,39,56,68,84,105,126,150,176,190,199)):
        s.frame_set(frame(sec))
        s.render.filepath=str((args.stills/f"{i:02d}.png").resolve())
        bpy.ops.render.render(write_still=True)
