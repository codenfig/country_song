"""Build the animated Country Song scene with Blender 4.3+ and bundled Cycles."""
import argparse
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector, Matrix
from mathutils.noise import noise_vector

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, default=Path("country_song.blend"))
parser.add_argument("--preview", type=Path)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
rng = random.Random(823)
sin, cos, pi = math.sin, math.cos, math.pi
END = 1440
FPS = 30
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_end = END
scene.render.fps = FPS

def material(name, color, roughness=.7, noise=0, bump=.1):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    if noise:
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = noise
        coord = nodes.new("ShaderNodeTexCoord")
        link.new(coord.outputs["Object"], tex.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        for stop, factor in zip(ramp.color_ramp.elements, (.56, 1.25)):
            stop.color = (*(min(c * factor, 1) for c in color), 1)
        link.new(tex.outputs["Fac"], ramp.inputs[0])
        link.new(ramp.outputs[0], bsdf.inputs["Base Color"])
        relief = nodes.new("ShaderNodeBump")
        relief.inputs["Strength"].default_value = bump
        relief.inputs["Distance"].default_value = .14
        link.new(tex.outputs["Fac"], relief.inputs["Height"])
        link.new(relief.outputs[0], bsdf.inputs["Normal"])
    return mat

stone = material("Weathered limestone", (.49,.39,.29), noise=7)
pavers = [material("Cobbles %s" % i, (v,v*.82,v*.64), noise=13) for i,v in enumerate((.34,.39,.44,.50,.56))]
plasters = [material("Lime plaster %s" % i, color, noise=5) for i,color in enumerate(((.83,.62,.36),(.89,.71,.48),(.78,.51,.31),(.91,.76,.59)))]
tiles = [material("Clay tile %s" % i, (v,v*.24,v*.105), noise=16) for i,v in enumerate((.28,.38,.46,.53))]
slate = [material("Blue slate %s" % i, (v*.53,v*.72,v), noise=14) for i,v in enumerate((.10,.15,.19))]
wood = material("Carved oak", (.22,.085,.031), noise=6)
iron = material("Black iron", (.027,.036,.038), .34)
glass = material("Blue glazing", (.037,.18,.28), .18)
gold = material("Brass", (.76,.43,.10), .26)
grass = material("Alpine meadow", (.18,.36,.060), noise=1.8, bump=.25)
leaves = [material("Leaf %s" % i, (v*.62,v,v*.115), noise=8) for i,v in enumerate((.13,.22,.32,.43))]
pine = material("Fir needles", (.034,.15,.063), noise=4)
snow = material("Snow", (.81,.90,.98), noise=5)
rock = material("Mountain rock", (.21,.28,.32), noise=3)
white = material("Cream linen", (.87,.77,.58))
colors = [material(n,c) for n,c in (("Scarlet",(.78,.042,.024)),("Cobalt",(.035,.31,.68)),("Ochre",(.96,.61,.035)),("Magenta",(.66,.057,.24)),("Lavender",(.3,.15,.7)))]
water = material("Flowing alpine water", (.012,.25,.33), .19)
nodes = water.node_tree.nodes
links = water.node_tree.links
bsdf = nodes.get("Principled BSDF")
bsdf.inputs["Transmission Weight"].default_value = .22
wave_noise = nodes.new("ShaderNodeTexNoise")
wave_noise.noise_dimensions = '4D'
wave_noise.inputs["Scale"].default_value = 3.8
clock = wave_noise.inputs["W"].driver_add("default_value")
clock.driver.expression = "frame / 24"
water_coords = nodes.new("ShaderNodeTexCoord")
links.new(water_coords.outputs["Object"], wave_noise.inputs["Vector"])
wave_bump = nodes.new("ShaderNodeBump")
wave_bump.inputs["Strength"].default_value = .43
wave_bump.inputs["Distance"].default_value = .17
links.new(wave_noise.outputs["Fac"], wave_bump.inputs["Height"])
links.new(wave_bump.outputs[0], bsdf.inputs["Normal"])
foam = material("Aerated water", (.46,.84,.89), .27)

def primitive(op, **kwargs):
    op(**kwargs)
    obj = bpy.context.object
    result = ([tuple(v.co) for v in obj.data.vertices], [tuple(p.vertices) for p in obj.data.polygons])
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    return result

cube = primitive(bpy.ops.mesh.primitive_cube_add, size=1)
ico = primitive(bpy.ops.mesh.primitive_ico_sphere_add, subdivisions=2, radius=1)
low_ico = primitive(bpy.ops.mesh.primitive_ico_sphere_add, subdivisions=1, radius=1)
cyl = primitive(bpy.ops.mesh.primitive_cylinder_add, vertices=16, radius=1, depth=1)

def mesh_object(name, vertices, faces, mat, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    if smooth:
        for face in mesh.polygons:
            face.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj

batches = {}

def piece(shape, mat, position, size, rotation=None, label="Details"):
    name = (label, mat)
    verts, faces = batches.setdefault(name, ([], []))
    offset = len(verts)
    for v in shape[0]:
        point = Vector((v[0]*size[0], v[1]*size[1], v[2]*size[2]))
        if rotation is not None:
            point = rotation @ point
        verts.append(tuple(point + Vector(position)))
    faces.extend(tuple(i+offset for i in f) for f in shape[1])

def box(mat, p, s, angle=0, label="Architecture"):
    piece(cube, mat, p, s, Matrix.Rotation(angle, 3, 'Z') if angle else None, label)

def beam(mat, start, end, radius, label="Details"):
    a, b = Vector(start), Vector(end)
    d = b-a
    piece(cyl, mat, (a+b)*.5, (radius,radius,d.length), d.to_track_quat('Z','Y').to_matrix(), label)

def cone(mat, x, y, z, r, height, top=0, n=12, label="Details"):
    verts = [(radius*cos(i*2*pi/n),radius*sin(i*2*pi/n),h) for radius,h in ((r,0),(top,height)) for i in range(n)]
    faces = [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    faces += [tuple(reversed(range(n))), tuple(range(n,2*n))]
    piece((verts,faces),mat,(x,y,z),(1,1,1),label=label)

def moving(name, shape, mat, scale):
    obj = mesh_object(name, *shape, mat, smooth=True)
    obj.scale = scale
    return obj

def key(obj, frame, position, rotation=None):
    obj.location = position
    obj.keyframe_insert("location", frame=frame)
    if rotation is not None:
        obj.rotation_euler = rotation
        obj.keyframe_insert("rotation_euler", frame=frame)

def loop_keys(obj):
    for curve in obj.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.modifiers.new('CYCLES')

# Meadow, riverbed and irregular stone paving.
def river_center(x):
    return -15 + 1.9*sin(x*.086)

def terrain_height(x,y):
    edge = abs(y-river_center(x))
    if edge < 2.8:
        return -1.03 + .65*(edge/2.8)**3
    if -16 < y < 17 and abs(x)<20:
        return -.08
    outside = min(1, max(0, (max(abs(x)-20,y-17,-y-17))/10))
    return -.08 + outside*(.75*sin(x*.115)*sin(y*.11)+.46*cos(y*.14))

def grid(name, xs, ys, point, mat, smooth=True):
    verts = [point(x,y) for y in ys for x in xs]
    width = len(xs)
    faces = [(j*width+i,j*width+i+1,(j+1)*width+i+1,(j+1)*width+i) for j in range(len(ys)-1) for i in range(width-1)]
    return mesh_object(name,verts,faces,mat,smooth)

grid("Sculpted meadow and riverbed", [i*.5 for i in range(-156,157)], [i*.5 for i in range(-116,158)], lambda x,y:(x,y,terrain_height(x,y)), grass)
# Moving coordinates carry fine ripples downstream through the shader.
river_mat = water.copy()
river_mat.name = "River • downstream current"
river_nodes = river_mat.node_tree.nodes
river_links = river_mat.node_tree.links
coordinates = river_nodes.get(water_coords.name)
noise = river_nodes.get(wave_noise.name)
offset = river_nodes.new("ShaderNodeCombineXYZ")
offset.inputs["X"].driver_add("default_value").driver.expression = "-frame*1.35/30"
advection = river_nodes.new("ShaderNodeVectorMath")
advection.operation = 'ADD'
river_links.new(coordinates.outputs["Object"],advection.inputs[0])
river_links.new(offset.outputs[0],advection.inputs[1])
river_links.new(advection.outputs["Vector"],noise.inputs["Vector"])

RIVER_SPEED = 1.35
stream = grid("River surface",[i*.24 for i in range(-283,284)],
              [i*.078 for i in range(-30,31)],
              lambda x,v:(x,river_center(x)+v,-.54),river_mat)
stream.shape_key_add(name="Mean water level")
for wave_index,(frequency,amplitude,angle) in enumerate(((2.65,.038,1.8),(4.7,.022,-2.4))):
    for phase,component in ((0,sin),(pi/2,cos)):
        wave = stream.shape_key_add(name=f"Downstream wave {wave_index+1} {component.__name__}")
        wave.slider_min = -1
        for vertex in wave.data:
            x,y,_ = vertex.co
            across = y-river_center(x)
            vertex.co.z += amplitude*component(frequency*x+angle*across)
        wave.driver_add("value").driver.expression = f"cos(frame*{frequency*RIVER_SPEED}/30+{phase})"

# Small broken foam filaments are carried through the bends and under the bridge.
foam_rng = random.Random(3401)
for i in range(110):
    lateral = foam_rng.uniform(-1.94,1.94)
    speed = RIVER_SPEED*(1-.24*(lateral/2.1)**2)
    phase = foam_rng.uniform(0,124)
    length = foam_rng.uniform(.16,.78)
    width = foam_rng.uniform(.012,.045)
    ribbon = mesh_object("Drifting river foam",
        [(length*t,width*bend,0) for t,bend in ((0,0),(.27,-1),(.64,-.38),(1,.45),(.65,1.15),(.28,.55))],
        [(0,1,2,3,4,5)],foam)
    distance = f"((frame*{speed}/30+{phase})%124-62)"
    for axis,expression in enumerate((
        distance,
        f"-15+1.9*sin({distance}*.086)+{lateral}",
        f"-.528+.038*sin(2.65*{distance}+1.8*{lateral}-frame*2.65*1.35/30)"
        f"+.022*sin(4.7*{distance}-2.4*{lateral}-frame*4.7*1.35/30)",
    )):
        ribbon.driver_add("location",axis).driver.expression = expression

lawns = ((-10.6,-10.1,3.8,2.35), (14.15,-8.0,3.45,2.0))

def in_lawn(x, y):
    return any(((x-cx)/rx)**2+((y-cy)/ry)**2 < 1 for cx,cy,rx,ry in lawns)

for row in range(-24,26):
    y = row*.54
    for col in range(-27,28):
        x = (col + (row%2)*.5)*.68
        if (x/19)**2+(y/15.2)**2 > 1 or abs(y-river_center(x)) < 3 or x*x+y*y < 15:
            continue
        mat = rng.choice(pavers)
        position = (x+rng.uniform(-.035,.035),y,rng.uniform(-.025,.015))
        angle = rng.uniform(-.045,.045)
        if not in_lawn(x,y):
            box(mat,position,(.64,.50,.14),angle,"Square cobblestones")
for i in range(570):
    x = rng.uniform(-55,55)
    y = river_center(x)+rng.choice((-1,1))*rng.uniform(2.30,3.32)
    z = terrain_height(x,y)
    r = rng.uniform(.12,.48)
    piece(ico,rng.choice(pavers),(x,y,z),(r*1.35,r,r*.72),label="River stones")

# Stone bridge follows a grade over the river, with a visible arch and iron rail.
bridge_x = 7.4
bridge_y = river_center(bridge_x)
def deck(t):
    return .31 + 1.13*max(0,1-(t/4.9)**2)
for row in range(-14,15):
    t = row*.34
    slope = -2*1.13*t/4.9**2
    for j in range(-3,4):
        piece(cube,rng.choice(pavers),(bridge_x+j*.44,bridge_y+t,deck(t)),(.43,.35,.18),
              Matrix.Rotation(math.atan(slope),3,'X'),"Bridge deck")
    for side in (-1,1):
        x = bridge_x + side*1.59
        soffit = -.72 + 1.65*math.sqrt(max(0,1-(t/3.04)**2))
        for course in range(max(1,math.ceil((deck(t)-soffit)/.24))):
            z = max(soffit,deck(t)-(course+.5)*.24)
            box(rng.choice(pavers),(x,bridge_y+t,z),(.34,.343,.24),label="Bridge masonry")
        if row%3 == 0:
            beam(iron,(x,bridge_y+t,deck(t)),(x,bridge_y+t,deck(t)+.97),.046,"Bridge railing")
            piece(ico,iron,(x,bridge_y+t,deck(t)+.97),(.08,.08,.08),label="Bridge railing")
        if row < 14:
            for height in (.48,.86):
                beam(iron,(x,bridge_y+t,deck(t)+height),(x,bridge_y+t+.34,deck(t+.34)+height),.024,"Bridge railing")

def window(x, y, z, w=.8, h=1.07, shutter=True):
    box(wood,(x,y,z),(w+.15,.115,h+.14))
    box(glass,(x,y-.067,z),(w,.086,h))
    box(wood,(x,y-.123,z),(.048,.04,h))
    box(wood,(x,y-.123,z),(w,.04,.048))
    box(stone,(x,y-.105,z-h/2-.05),(w+.24,.22,.10))
    if shutter:
        for side in (-1,1):
            sx=x+side*(w*.68+.08)
            box(wood,(sx,y-.063,z),(.30,.08,h))
            for dz in (-.30,0,.30):
                box(gold,(sx,y-.113,z+dz),(.29,.025,.024))

def gable(x,y,z,w,d,rise,mat,roof,label):
    verts = [(-w/2,-d/2,0),(w/2,-d/2,0),(0,-d/2,rise),(-w/2,d/2,0),(w/2,d/2,0),(0,d/2,rise)]
    piece((verts,[(0,1,2),(5,4,3),(1,0,3,4),(0,2,5,3),(2,1,4,5)]),mat,(x,y,z),(1,1,1),label=label)
    half=w/2+.23
    angle=math.atan2(rise, w/2)
    length=math.hypot(half,half*math.tan(angle))
    for side in (-1,1):
        rotation=Matrix.Rotation(side*angle,3,'Y')
        piece(cube,roof[0],(x+side*half/2,y,z+rise-half/2*math.tan(angle)),(length,d+.56,.14),rotation,label)
        for i in range(math.ceil(length/.29)):
            run=min(half,(i+.48)*.29*cos(angle))
            for j in range(math.ceil((d+.52)/.31)):
                yy=y-(d+.52)/2+(j+.5)*.31
                piece(cube,rng.choice(roof),(x+side*run,yy,z+rise-run*math.tan(angle)+.10),(.34,.302,.084),rotation,label)
    beam(roof[-1],(x,y-d/2-.3,z+rise+.12),(x,y+d/2+.3,z+rise+.12),.10,label)

def house(x,y,w,d,h,mat,roof):
    front=y-d/2
    box(mat,(x,y,h/2),(w,d,h))
    box(stone,(x,y,.21),(w+.09,d+.09,.44))
    gable(x,y,h,w,d,w*.40,mat,roof,"Tiled cottage roofs")
    for dz in (.3,h-.22):
        box(wood,(x,front-.03,dz),(w,.10,.10))
    for side in (-1,1):
        box(wood,(x+side*(w/2-.12),front-.04,h/2),(.15,.13,h))
        for z in (1.38,h-.91):
            window(x+side*w*.28,front,z)
            if z>2:
                box(wood,(x+side*w*.28,front-.2,z-.67),(1.19,.34,.24))
                for j in range(8):
                    piece(low_ico,rng.choice(colors),(x+side*w*.28+rng.uniform(-.48,.48),front-.32,z-.5+rng.uniform(0,.12)),(.084,.085,.085),label="Window flowers")
    box(wood,(x,front-.021,1.05),(1.03,.17,2.08))
    piece(ico,gold,(x+.28,front-.13,1.08),(.052,.04,.052))
    window(x,front,h+w*.14,.72,.73,False)
    box(stone,(x+w*.25,y+.75,h+w*.29),(.53,.54,2))
    box(wood,(x+w*.25,y+.75,h+w*.29+1),(.66,.67,.13))

for i,(x,y,w,d,h) in enumerate([(-15,-5,7.3,5.6,4.8),(-17,5,5.5,5,4),(-14,16,5.4,4.6,4.2),(-1,14,6,5.0,4.4),(7.2,12,6.8,5.4,4.7),(15.2,12,6,5.2,4.4),(20,3,6.7,5.4,4.5),(21,-5,5.0,4.0,3.9),(-23,20,6,5,4),(17,22,5,4,3.7)]):
    house(x,y,w,d,h,plasters[i%len(plasters)],slate if i in (5,8) else tiles)

# Church and bell tower with arched doorway and stepped approach.
cx, cy = -8, 10
box(stone,(cx,cy,.46),(7.1,8.5,.92))
box(plasters[3],(cx,cy,3.4),(6.8,8,5.0))
gable(cx,cy,5.9,6.8,8,2.7,plasters[3],tiles,"Church roof")
tx, ty = -7.3,5.1
box(plasters[3],(tx,ty,4.53),(2.69,2.42,8.3))
for z in (1.0,5.75,8.4,8.7):
    box(stone,(tx,ty,z),(2.86,2.59,.22))
for side in (-1,1):
    for i in range(14):
        box(stone,(tx+side*1.25,ty-1.23,.73+i*.56),(.30+(.14 if i%2 else 0),.14,.25))
cone(slate[0],tx,ty,8.78,1.86,3.9,.06,4,"Slate spire")
# Turn the square spire footprint so its sides align with the tower.
verts, faces = batches[("Slate spire", slate[0])]
for i,(x,y,z) in enumerate(verts):
    dx,dy=x-tx,y-ty
    verts[i]=(tx+(dx-dy)/math.sqrt(2),ty+(dx+dy)/math.sqrt(2),z)
beam(gold,(tx,ty,12.66),(tx,ty,13.62),.045)
beam(gold,(tx-.30,ty,13.28),(tx+.30,ty,13.28),.045)

def arch(x,y,z,w,h,mat,trim):
    radius=w/2
    corners=[(-radius,0),(radius,0)]+[(radius*cos(i*pi/12),h-radius+radius*sin(i*pi/12)) for i in range(13)]
    piece(([(a,0,b) for a,b in corners],[tuple(reversed(range(len(corners))))]),mat,(x,y,z),(1,1,1),label="Church opening")
    for (a,b),(c,d) in zip(corners[1:],corners[2:]):
        beam(trim,(x+a,y-.046,z+b),(x+c,y-.046,z+d),.068,"Carved arch trim")
    beam(trim,(x-radius,y-.046,z),(x-radius,y-.046,z+h-radius),.068)
arch(tx,ty-1.222,.95,1.36,2.45,wood,stone)
arch(tx,ty-1.222,4.13,.88,1.36,glass,stone)
arch(tx,ty-1.222,6.51,.88,1.46,iron,stone)
for i in range(6):
    box(stone,(tx,ty-1.31-i*.34,.916-i*.151),(3.9+i*.13,.46,.16),label="Church steps")
for x in (-10.4,-5.45):
    arch(x,cy-4.02,2.0,.72,2.58,glass,stone)

# Market canvas, planters, lanterns and a working windmill.
for stall,(x,y) in enumerate(((5.8,2.0),(10.0,1.0),(14.15,.0))):
    pigment=colors[stall]
    for a in (-1,1):
        for b in (-1,1):
            beam(wood,(x+a*1.65,y+b*1.05,.06),(x+a*1.65,y+b*1.05,2.66),.066)
    box(wood,(x,y-.48,.51),(3.35,.98,.93))
    for i in range(10):
        box(stone,(x-1.51+i*.33,y-.99,.54),(.021,.04,.76))
    for j in range(12):
        a=x-1.75+j*3.5/12
        widths=[(a,y+t,2.59+.67*(1-abs(t)/1.29)-.055*sin(j*pi)) for t in (-1.29,-.78,-.32,0,.32,.78,1.29)]
        verts=widths+[(px+3.5/12,py,pz) for px,py,pz in widths]
        piece((verts,[(k,k+7,k+8,k+1) for k in range(6)]),pigment if j%2==0 else white,(0,0,0),(1,1,1),label="Striped market awnings")
        box(pigment if j%2==0 else white,(a+3.5/24,y-1.29,2.50),(3.5/12,.055,.21))
    for i in range(64):
        piece(ico,rng.choice((pigment,colors[2],leaves[2])),(x+rng.uniform(-1.57,1.57),y+rng.uniform(-.9,-.18),rng.uniform(1,1.11)),(.095,.099,.093),label="Market produce")

for x,y in ((-12,-8),(-11,1),(2,9),(16,-8),(-2,-10),(18,7),(5,-10)):
    cone(iron,x,y,.04,.20,.28,.14)
    beam(iron,(x,y,.24),(x,y,2.94),.055)
    box(gold,(x,y,3.07),(.27,.27,.36))
    cone(iron,x,y,3.25,.27,.22,.045,4)
    for dx in (-.14,.14):
        for dy in (-.14,.14):
            beam(iron,(x+dx,y+dy,2.88),(x+dx,y+dy,3.27),.023)

wx,wy,wz=22,24,terrain_height(22,24)
cone(plasters[2],wx,wy,wz,1.55,5.1,1.08,18,"Windmill tower")
cone(tiles[0],wx,wy,wz+5.0,1.37,1.42,0,18,"Windmill roof")
hub=mesh_object("Windmill rotor",[(0,0,0)],[],wood)
hub.location=(wx,wy-1.26,wz+4.68)
for i in range(4):
    a=i*pi/2
    r=Matrix.Rotation(a,3,'Y')
    v=[tuple(r@Vector(p)) for p in ((-.07,0,.0),(.07,0,.0),(.07,0,3.48),(-.07,0,3.48),(.08,0,1.15),(.77,0,1.15),(.62,0,3.43),(.08,0,3.43))]
    sail=mesh_object("Windmill sail",v,[(0,1,2,3),(4,5,6,7)],white)
    sail.parent=hub
    thickness=sail.modifiers.new("Wood and canvas thickness",'SOLIDIFY')
    thickness.thickness=.05
hub.driver_add("rotation_euler",1).driver.expression="frame * 0.018"

# Tiered fountain. Animated droplets use a ballistic trajectory until the basin
# catches them. Independent impact meshes expand and disappear at the surface.
cone(stone,0,0,-.04,3.27,.22,3.27,64,"Fountain foundation")
cone(water,0,0,.18,2.48,.28,2.48,64,"Basin water")
for i in range(52):
    a=i*2*pi/52
    for z in (.24,.52):
        box(pavers[(i+int(z*5))%len(pavers)],(2.59*cos(a),2.59*sin(a),z),(.29,.309,.275),a,"Fountain masonry")
cone(stone,0,0,.25,.72,1.0,.36,30,"Fountain pedestal")
cone(stone,0,0,1.10,1.22,.23,1.53,44,"Lower fountain bowl")
cone(water,0,0,1.325,1.45,.041,1.45,44,"Lower bowl water")
cone(stone,0,0,1.34,.39,.85,.26,30,"Fountain pedestal")
cone(stone,0,0,2.08,.68,.20,.90,36,"Upper fountain bowl")
cone(water,0,0,2.262,.85,.035,.85,40,"Upper bowl water")
cone(stone,0,0,2.26,.24,.30,.125,20,"Fountain nozzle")

def particle_driver(obj, phase, duration, equations):
    for index,expression in enumerate(equations):
        driver=obj.driver_add("location",index).driver
        driver.expression=expression.replace("AGE",f"(((frame+{phase})%{duration})/30)")
def droplet(i, start, angle, speed_xy, speed_z, target):
    duration=FPS*(speed_z+math.sqrt(speed_z**2+2*9.81*(start[2]-target)))/9.81
    droplet_obj=moving("Fountain gravity droplet",low_ico,foam,(.037,.037,.066))
    particle_driver(droplet_obj,round(i*2.381,3),round(duration,4),(
        f"{start[0]}+{speed_xy*cos(angle)}*AGE",f"{start[1]}+{speed_xy*sin(angle)}*AGE",
        f"{start[2]}+{speed_z}*AGE-4.905*AGE**2"))
for i in range(110):
    angle=i*2.39996
    if i < 36:
        droplet(i,(0,0,2.52),angle,rng.uniform(.16,.58),rng.uniform(2.6,3.65),2.29)
    elif i < 66:
        droplet(i,(.84*cos(angle),.84*sin(angle),2.29),angle,rng.uniform(.50,1.08),.21,1.36)
    else:
        droplet(i,(1.43*cos(angle),1.43*sin(angle),1.36),angle,rng.uniform(.65,1.83),.28,.461)
for i in range(14):
    a=i*2.39996
    r=1.76+i%3*.16
    obj=mesh_object("Basin impact ripple",[(rad*cos(j*pi/16),rad*sin(j*pi/16),0) for rad in (.88,1) for j in range(32)],[(j,(j+1)%32,(j+1)%32+32,j+32) for j in range(32)],foam)
    obj.location=(r*cos(a),r*sin(a),.465)
    for axis in (0,1):
        obj.driver_add("scale",axis).driver.expression=f".025+((frame+{i*7})%34)*.006"
    obj.driver_add("location",2).driver.expression=f".466-.04*(((frame+{i*7})%34)/34)**5"

# Wind drives moving canopy clusters and free leaves under drag and gravity.
def tree(x,y,h,kind):
    z = terrain_height(x,y)
    if kind=="fir" and y>29:
        beam(wood,(x,y,z),(x,y,z+h*.75),h*.026,"Distant fir trunks")
        for j in range(6):
            cone(pine,x,y,z+h*(.18+j*.115),h*(.235-j*.034),h*.29,0,14,"Distant evergreen forest")
        return

    tree_rng = random.Random(f"{x},{y},{h}")
    pivot = bpy.data.objects.new("Tree canopy wind pivot" if kind!="fir" else "Fir wind pivot",None)
    scene.collection.objects.link(pivot)
    pivot.location = (x,y,z)
    phase = tree_rng.uniform(0,9)
    vertices, faces, shades = [], [], []
    bark_vertices, bark_faces = [], []

    def branch(points, radii):
        offset = len(bark_vertices)
        sides = 8
        for index,(point,radius) in enumerate(zip(points,radii)):
            tangent = points[min(index+1,len(points)-1)]-points[max(0,index-1)]
            basis = tangent.to_track_quat('Z','Y').to_matrix()
            for j in range(sides):
                a = j*2*pi/sides
                uneven = 1+.13*sin(j*5+index*.7)
                bark_vertices.append(tuple(point+basis@Vector((radius*uneven*cos(a),radius*uneven*sin(a),0))))
        for ring in range(len(points)-1):
            row = offset+ring*sides
            bark_faces.extend((row+j,row+(j+1)%sides,row+(j+1)%sides+sides,row+j+sides) for j in range(sides))
        bark_faces.append(tuple(offset+(len(points)-1)*sides+j for j in range(sides)))

    def foliage(center, span, length):
        for _ in range(length):
            angle = tree_rng.uniform(0,2*pi)
            u = tree_rng.uniform(-1,1)
            radius = tree_rng.random()**(1/3)
            flat = math.sqrt(1-u*u)
            pos = center+Vector((span[0]*radius*flat*cos(angle),span[1]*radius*flat*sin(angle),span[2]*radius*u))
            direction = Vector((cos(angle),sin(angle),tree_rng.uniform(-.7,.65)))
            across = Vector((-sin(angle),cos(angle),tree_rng.uniform(-.36,.36)))
            size = h*tree_rng.uniform(.018,.035)
            width = size*(.31 if kind=="fir" else .59)
            idx = len(vertices)
            vertices.extend((tuple(pos-direction*size),tuple(pos+across*width),
                             tuple(pos+direction*size),tuple(pos-across*width),
                             tuple(pos+Vector((0,0,size*.23)))))
            faces.extend(((idx,idx+1,idx+4,idx+3),(idx+1,idx+2,idx+3,idx+4)))
            shade = tree_rng.choices(range(4),weights=(2,4,5,2))[0]
            shades.extend((shade,shade))

    trunk = [Vector((h*.025*sin(j*.73+phase),h*.018*sin(j*.77),h*(j*.138-.015))) for j in range(8)]
    branch(trunk,[h*(.047*(1-j/8)**1.35+.002) for j in range(8)])
    for j in range(5):
        a = j*2*pi/5+phase
        root = Vector((cos(a)*h*.15,sin(a)*h*.15,-h*.023))
        branch([root,root*.42+Vector((0,0,h*.045)),trunk[0]+Vector((0,0,h*.105))],
               [h*.005,h*.018,h*.023])

    if kind=="fir":
        for tier in range(10):
            origin = Vector((0,0,h*(.19+tier*.075)))
            spread = h*(.28-tier*.023)
            for j in range(7):
                a = j*2*pi/7+tier*.72
                radial = Vector((cos(a),sin(a),0))
                elbow = origin+radial*spread*.59+Vector((0,0,-h*.027))
                tip = origin+radial*spread+Vector((0,0,h*.012))
                branch([origin,elbow,tip],[h*.009,h*.004,h*.001])
                for k in range(4):
                    pos = elbow.lerp(tip,k/3)
                    foliage(pos,(spread*.30,spread*.30,h*.038),19)
        foliage(trunk[-1],(h*.052,h*.052,h*.087),230)
    else:
        for j in range(15):
            a = j*2.39996+phase
            radial = Vector((cos(a),sin(a),0))
            side = Vector((-sin(a),cos(a),0))
            origin = trunk[2+j%4]
            spread = h*tree_rng.uniform(.115,.27)*(1-.30*(j%4)/3)
            elbow = origin+radial*spread*.46+Vector((0,0,h*.105))
            tip = origin+radial*spread+Vector((0,0,h*tree_rng.uniform(.16,.28)))
            branch([origin,elbow,tip],[h*.017,h*.009,h*.0025])
            for k in (-1,0,1):
                start = elbow.lerp(tip,.40 if k else .73)
                end = tip+side*k*h*.095+radial*h*.041+Vector((0,0,h*.032))
                branch([start,start.lerp(end,.57)+Vector((0,0,h*.016)),end],[h*.005,h*.003,h*.001])
                foliage(end,(h*.10,h*.095,h*.076),150)

    bark = mesh_object("Tapered trunk, roots and branches",bark_vertices,bark_faces,wood,True)
    bark.parent = pivot
    colors_for_tree = [pine,*leaves[:3]] if kind=="fir" else leaves
    canopy = mesh_object("Individual folded foliage",vertices,faces,colors_for_tree[0],True)
    canopy.parent = pivot
    for mat in colors_for_tree[1:]:
        canopy.data.materials.append(mat)
    for polygon,shade in zip(canopy.data.polygons,shades):
        polygon.material_index = shade
    for obj in (bark,canopy):
        obj.shape_key_add(name="Still air")
        breeze = obj.shape_key_add(name="Branch wind")
        breeze.slider_min = -1
        for vertex in breeze.data:
            weight = max(0,vertex.co.z/h)**2
            vertex.co.x += weight*h*.035
            vertex.co.y += weight*h*.017*sin(vertex.co.x/h*8+phase)
        breeze.driver_add("value").driver.expression = f".75*sin(frame/31+{phase})+.25*sin(frame/12+{phase})"
    pivot.driver_add("rotation_euler",1).driver.expression = f".004*sin(frame/37+{phase})"

for i,(x,y,h) in enumerate(((-17,-11,9.4),(-12,3,4.8),(-4,9,4),(2,16,4),(12,15,5),(18,-8,5),(13,-21,5),(-7,-20,5),(19,18,5),(-19,9,5))):
    tree(x,y,h,"fir" if i in (1,2,4) else "deciduous")
for i in range(120):
    x,y=rng.uniform(-69,69),rng.uniform(21,71)
    if 17<x<26 and 21<y<27:
        continue
    tree(x,y,rng.uniform(2.3,7.3),"fir")

for i in range(46):
    source_x,source_y = (-17,-11) if i<29 else (18,-8)
    x=source_x+rng.uniform(-2.1,2.1)
    y=source_y+rng.uniform(-1.5,1.5)
    z=terrain_height(x,y)+rng.uniform(2.7,6.5)
    pos=Vector((x,y,z))
    vel=Vector((rng.uniform(.10,.42),rng.uniform(-.18,.04),0))
    obj=moving("Falling leaf • gravity and drag",low_ico,rng.choice(leaves),(.127,.063,.022))
    spawn=1+i*8%230
    period=330
    key(obj,spawn-1,(x,y,-4))
    key(obj,spawn,pos)
    for step in range(1,period-10):
        t=step/FPS
        air=Vector((.79+.42*sin(t*2+i),.19*cos(t*1.5+i),.16*sin(t*3+i)))
        vel+=((air-vel)*4.9+Vector((0,0,-9.81)))/FPS
        pos+=vel/FPS
        ground=terrain_height(pos.x,pos.y)+.10
        if pos.z<=ground:
            pos.z=ground
            key(obj,spawn+step,pos,(0,0,t))
            key(obj,spawn+period-3,pos,(0,0,t))
            break
        if step%3==0:
            key(obj,spawn+step,pos,(t*2.5,sin(t*5+i),t+i))
    key(obj,spawn+period-2,(x,y,-4))
    loop_keys(obj)

for i in range(1500):
    a=rng.uniform(0,2*pi)
    mode=i%3
    if mode==0:
        r=rng.uniform(2.96,3.73); x,y=r*cos(a),r*sin(a)
    elif mode==1:
        x=rng.uniform(-20,21); y=river_center(x)+rng.choice((-1,1))*rng.uniform(2.9,4.2)
        if abs(x-bridge_x)<2.1:
            continue
    else:
        x=-15+rng.uniform(-4,3); y=-10+rng.uniform(-2,1.2)
    base=max(.04,terrain_height(x,y)+.08)
    h=rng.uniform(.09,.34)
    piece(low_ico,rng.choice(leaves),(x,y,base+h*.25),(.12,.095,h*.59),label="Flower bed foliage")
    piece(low_ico,rng.choice(colors+[white]),(x,y,base+h),(.046,.043,.039),label="Alpine wildflowers")

# A flock follows offset flight paths. Independent wing hinges flap and bank.
for i in range(9):
    bird=moving("Bird body",ico,iron,(.36,.105,.106))
    bird.driver_add("location",0).driver.expression=f"-4+22*cos(frame/165+{i*.117})"
    bird.driver_add("location",1).driver.expression=f"2+17*sin(frame/165+{i*.117})"
    bird.driver_add("location",2).driver.expression=f"12+{i*.21}+1.6*sin(frame/79+{i*.34})"
    bird.driver_add("rotation_euler",2).driver.expression=f"atan2(17*cos(frame/165+{i*.117}),-22*sin(frame/165+{i*.117}))"
    for side in (-1,1):
        wing=mesh_object("Flight feather wing",[(.19,0,0),(-.17,0,0),(-.44,side*.42,0),(-.43,side*.86,.025),(-.09,side*.54,.03)],[(0,1,2,3,4)],iron)
        wing.parent=bird
        wing.matrix_parent_inverse=Matrix.Diagonal((1/.36,1/.105,1/.106,1))
        wing.driver_add("rotation_euler",0).driver.expression=f"{side}*(.65*sin(frame*.69+{i*1.2})+.12)"
        mod=wing.modifiers.new("Feather thickness",'SOLIDIFY')
        mod.thickness=.016

# Ridged mountain range with elevation-dependent snow and a procedural daylight sky.
for index,(mx,my,r,h) in enumerate(((-57,72,30,16),(-26,84,37,23),(12,97,42,35),(46,85,33,25),(76,74,31,19))):
    def mountain(x,y):
        dx,dy=x/r,y/(r*.69)
        theta=math.atan2(dy,dx)
        dist=math.hypot(dx,dy)
        sharp=(.76+.24*cos(5*theta+index*.75)) if dist>.01 else 1
        ridge=max(0,1-dist/sharp)**1.18
        noise=noise_vector(Vector((x*.11,y*.11,index*3))).x
        z=-.4+h*ridge + noise*5*min(1,dist*6)*max(0,1-dist)
        return (mx+x,my+y,z)
    obj=grid("Alpine massif %s"%index,[i*r/26 for i in range(-26,27)],[i*r*.69/24 for i in range(-24,25)],mountain,rock)
    obj.data.materials.append(snow)
    for face in obj.data.polygons:
        x,y,z=face.center
        snowline=h*.51+noise_vector(Vector((x*.16,y*.16,6))).z*8
        if z>snowline and face.normal.z>.35:
            face.material_index=1

# Grassy riverbanks and planted lawns frame the paved center.
for x,y,h,kind in (
    (-12.2,-9.6,5.1,"deciduous"),(-5.7,-12.8,3.7,"deciduous"),
    (15.9,-8.1,4.5,"deciduous"),(22.8,-17.6,6.1,"deciduous"),
    (-13.4,-20.3,5.7,"deciduous"),(-18.8,15.2,5.8,"fir"),
    (-3.7,17.0,5.0,"deciduous"),(3.0,18.0,5.4,"fir"),
    (10.9,18.4,5.1,"deciduous"),(18.8,16.6,5.9,"fir"),
    (27.0,15.0,6.2,"fir"),(24.7,8.6,4.8,"deciduous"),
):
    tree(x,y,h,kind)

for cx,cy,rx,ry in lawns:
    for index in range(48):
        angle = index*2*pi/48
        x,y = cx+rx*cos(angle),cy+ry*sin(angle)
        tangent = math.atan2(ry*cos(angle),-rx*sin(angle))
        box(stone,(x,y,.048),(.46,.21,.17),tangent,"Lawn stone edging")

plant_rng = random.Random(1937)
grass_mats = [material("Grass blade "+color,rgb,.82) for color,rgb in (
    ("fern",(.12,.31,.032)),("spring",(.24,.45,.052)),
    ("lime",(.32,.49,.081)),("olive",(.18,.30,.033)),
)]
grass_vertices,grass_faces,grass_indices,grass_tip_weights = [],[],[],[]

def grass_tuft(x, y, height):
    z = terrain_height(x,y)-.018
    for i in range(5):
        angle = plant_rng.uniform(0,2*pi)
        dx,dy = cos(angle),sin(angle)
        lean = plant_rng.uniform(.04,.16)
        h = height*plant_rng.uniform(.58,1.24)
        width = plant_rng.uniform(.014,.032)
        bx,by = x+dx*.05,y+dy*.05
        index = len(grass_vertices)
        grass_vertices.extend((
            (bx-dy*width,by+dx*width,z),(bx+dy*width,by-dx*width,z),
            (bx+dx*lean*.38-dy*width*.66,by+dy*lean*.38+dx*width*.66,z+h*.64),
            (bx+dx*lean*.38+dy*width*.66,by+dy*lean*.38-dx*width*.66,z+h*.64),
            (bx+dx*lean,by+dy*lean,z+h),
        ))
        grass_faces.extend(((index,index+1,index+3,index+2),(index+2,index+3,index+4)))
        material_index = plant_rng.randrange(len(grass_mats))
        grass_indices.extend((material_index,material_index))
        grass_tip_weights.extend((0,0,.25,.25,1))

for cx,cy,rx,ry in lawns:
    for i in range(1800):
        angle = plant_rng.uniform(0,2*pi)
        radius = .97*math.sqrt(plant_rng.random())
        grass_tuft(cx+rx*radius*cos(angle),cy+ry*radius*sin(angle),plant_rng.uniform(.11,.29))

for i in range(6000):
    x = plant_rng.uniform(-37,37)
    side = plant_rng.choice((-1,1))
    y = river_center(x)+side*plant_rng.uniform(2.95,6.9)
    if abs(x-bridge_x)<2.1 or in_lawn(x,y):
        continue
    if side == 1 and (x/19)**2+(y/15.2)**2 <= 1:
        continue
    grass_tuft(x,y,plant_rng.uniform(.12,.37))

grass_blades = mesh_object("Riverbank and lawn grass",grass_vertices,grass_faces,grass_mats[0],smooth=True)
for mat in grass_mats[1:]:
    grass_blades.data.materials.append(mat)
for polygon,index in zip(grass_blades.data.polygons,grass_indices):
    polygon.material_index = index
grass_blades.shape_key_add(name="Still air")
for label,phase in (("Wind swell",0),("Cross breeze",pi/2)):
    key_shape = grass_blades.shape_key_add(name=label)
    for vert,weight in zip(key_shape.data,grass_tip_weights):
        bend = weight*.10*sin(vert.co.x*.82+vert.co.y*.44+phase)
        vert.co.x += bend
        vert.co.y += bend*.45
    key_shape.slider_min = -1
    key_shape.driver_add("value").driver.expression = f"sin(frame/22+{phase})"

# Park furniture and a low fence frame the foreground garden.
for x,y in ((-12.5,-9.35),(-2.2,-9.9),(3.9,7.2)):
    for side in (-1,1):
        box(iron,(x+side*.68,y,.23),(.075,.63,.45))
        beam(iron,(x+side*.68,y+.27,.20),(x+side*.68,y+.35,1.02),.042)
    for i in range(4):
        box(wood,(x,y-.27+i*.15,.47),(1.72,.13,.067))
    for i in range(3):
        box(wood,(x,y+.34,.68+i*.146),(1.72,.074,.117))
for i in range(6):
    x=-18+i*1.45
    y=-12.25+.15*i
    box(wood,(x,y,.41),(.18,.20,.92))
    if i<5:
        for z in (.31,.65):
            beam(wood,(x,y,z),(x+1.45,y+.15,z),.074)

for (label,mat),(verts,faces) in batches.items():
    mesh_object(label,verts,faces,mat)

world=bpy.data.worlds.new("Alpine daylight")
scene.world=world
world.use_nodes=True
nodes=world.node_tree.nodes
links=world.node_tree.links
background=nodes.get("Background")
background.inputs["Strength"].default_value=.36
sky=nodes.new("ShaderNodeTexSky")
sky.sky_type='NISHITA'
sky.sun_disc=False
sky.sun_elevation=math.radians(37)
sky.sun_rotation=math.radians(225)
links.new(sky.outputs["Color"],background.inputs["Color"])
sun_data=bpy.data.lights.new("Afternoon sun",'SUN')
sun_data.energy=2.1
sun_data.angle=.08
sun=bpy.data.objects.new("Afternoon sun",sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler=Vector((.58,.54,-.79)).to_track_quat('-Z','Y').to_euler()

def camera(name,lens):
    obj=bpy.data.objects.new(name,bpy.data.cameras.new(name))
    obj.data.lens=lens
    obj.data.clip_end=500
    scene.collection.objects.link(obj)
    return obj

def pose(obj,where,look,frame=None):
    rotation=(Vector(look)-Vector(where)).to_track_quat('-Z','Y').to_euler()
    if frame is None:
        obj.location,obj.rotation_euler=where,rotation
    else:
        key(obj,frame,where,rotation)

hero=camera("Reference view • bridge and square",27)
pose(hero,(13,-26,7.4),(0,1,3.4))
top=camera("Overhead • entire village",35)
pose(top,(1,1,65),(1,1,0))
for name,position,target in (
    ("South", (0,-37,12),(0,4,4)),("East",(38,0,14),(0,3,4)),
    ("North",(0,40,16),(0,2,4)),("West",(-39,0,14),(0,4,4))):
    pose(camera(name+" • village view",37),position,target)

tour=camera("Aerial tour • animated",31)
focus=bpy.data.objects.new("Aerial tour look target",None)
scene.collection.objects.link(focus)
track=tour.constraints.new('TRACK_TO')
track.target=focus
track.track_axis='TRACK_NEGATIVE_Z'
track.up_axis='UP_Y'
for frame,where,look,label in (
    (1,(13,-26,7.4),(0,1,3.4),"Bridge"),
    (180,(16,-20,12),(6,-4,2),"River"),
    (370,(23,-6,17),(8,4,2.7),"Market"),
    (555,(17,14,24),(0,2,3.6),"Fountain"),
    (745,(-7,22,30),(-5,6,3.4),"Church"),
    (920,(-24,8,28),(-2,5,2),"West rooftops"),
    (1100,(-13,-9,38),(2,4,1.5),"Overhead square"),
    (1270,(22,10,25),(21,24,3.8),"Windmill"),
    (1440,(30,27,30),(8,6,3),"Village panorama")):
    key(tour,frame,where)
    key(focus,frame,look)
    scene.timeline_markers.new(label,frame=frame)
scene.camera=tour
scene.render.engine='CYCLES'
scene.cycles.samples=64
scene.cycles.use_denoising=False
scene.render.resolution_x=1920
scene.render.resolution_y=1080
scene.view_settings.view_transform='AgX'
scene.view_settings.look='AgX - Medium High Contrast'
scene.frame_set(1)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'

args.output.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True)
if args.preview:
    args.preview.parent.mkdir(parents=True,exist_ok=True)
    scene.camera=hero
    scene.render.resolution_percentage=35
    scene.cycles.samples=64
    scene.render.filepath=str(args.preview.resolve())
    bpy.ops.render.render(write_still=True)
