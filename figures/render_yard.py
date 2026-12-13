"""Generate both views in Figure 1. Run in Blender 5.2 with --background --factory-startup --python render_yard.py."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

QUICK = "--draft" in sys.argv
HERE = Path(__file__).resolve().parent / "bay"
HERE.mkdir(exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.samples = 5 if QUICK else 56
sc.cycles.use_denoising = True
sc.cycles.seed = 24
sc.cycles.max_bounces = 6
sc.render.resolution_x, sc.render.resolution_y = (920, 464) if QUICK else (2300, 1160)
sc.render.resolution_percentage = 100
sc.render.film_transparent = True
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
sc.world = bpy.data.worlds.new("Skylight")
sc.world.node_tree.nodes['Background'].inputs[0].default_value = (0.90, 0.94, 1.0, 1)
sc.world.node_tree.nodes['Background'].inputs[1].default_value = .82
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = -.12


def pigment(name, code, metal=.12, rough=.46):
    m = bpy.data.materials.new(name)
    bs = m.node_tree.nodes['Principled BSDF']
    rgb = tuple((int(code[i:i + 2], 16)/255)**2.2 for i in (0, 2, 4))
    bs.inputs['Base Color'].default_value = (*rgb, 1)
    bs.inputs['Metallic'].default_value = metal
    bs.inputs['Roughness'].default_value = rough
    return m


floor = pigment("Precast surface", "D6DDE5", .01, .87)
side = pigment("Plinth", "8293A7")
shadow = pigment("Railway and underbody", "344154", .3)
steel = pigment("Steel", "637E93", .48)
zinc = pigment("Galvanized", "AFBECD", .43)
chalk = pigment("Edge paint", "F9FBFF", 0)
coal = pigment("Lifting cable", "293340")
yellow = pigment("Gantry", "E99724", .18)
sand = pigment("Light rails", "F6BB52")
blue = pigment("Port block", "1862BE", .18)
lip = pigment("Port block reinforcements", "479FF2", .18)
plum = pigment("Starboard block", "32435D", .38)
pale = pigment("Starboard block reinforcements", "7497B4", .28)


def mesh(name, points, faces, mat, bevel=.0):
    m = bpy.data.meshes.new(name)
    m.from_pydata(points, [], faces)
    m.update()
    ob = bpy.data.objects.new(name, m)
    sc.collection.objects.link(ob)
    ob.data.materials.append(mat)
    if bevel:
        mod = ob.modifiers.new("Lip", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.harden_normals = True
        ob.modifiers.new("Facet normals", "WEIGHTED_NORMAL")
    return ob


def block(name, base, whd, mat, bevel=.016):
    h = Vector(whd)/2
    points = [(i*h.x, j*h.y, k*h.z) for k in (-1,1) for j in (-1,1) for i in (-1,1)]
    faces = [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)]
    ob = mesh(name, points, faces, mat, bevel)
    ob.location = base
    return ob


def rod(a, b, w, mat, height=None):
    d = Vector(b) - Vector(a)
    ob = block("Section", (Vector(a)+Vector(b))/2, (w,height or w,d.length), mat, .1*w)
    ob.rotation_euler = d.to_track_quat('Z','Y').to_euler()
    return ob


def skin(path, vector, mat, thickness=.105):
    v = Vector(vector)
    pts = list(map(Vector,path))
    faces = [(i,i+1,i+1+len(pts),i+len(pts)) for i in range(len(pts)-1)]
    ob = mesh("Formed plate", pts+[p+v for p in pts], faces, mat)
    ex = ob.modifiers.new("Plate", "SOLIDIFY")
    ex.offset = 0
    ex.thickness = thickness
    b = ob.modifiers.new("Edge", "BEVEL")
    b.width = min(.022,thickness*.35)
    b.segments = 2


def yard():
    block("Concrete base", (0,0,-.39), (23.3,10.55,.57), side, .09)
    for i in range(10):
        for j in range(4):
            block("Floor panel", (-10.44+i*2.32,-3.945+j*2.63,-.056), (2.30,2.61,.112), floor)
    for y in (-4.77,4.55):
        block("Track trench", (0,y,.006), (23,.34,.033), shadow, .007)
        block("Rail", (0,y,.037), (23,.126,.087), zinc)
    for x in (-5.37,5.37):
        for j in (-1,1):
            block("Safe limits", (x,3.84*j,.01), (9.98,.11,.013), steel,.0)
            block("Safe limits", (x+4.94*j,0,.01), (.10,7.76,.013), steel,.0)
            for i in range(12):
                block("Floor paint", (x-4.48+i*.818,3.56*j,.01), (.50,.12,.014), sand, .0)
            for k in (-1,1):
                block("Corner mark", (x+4.48*k,3.53*j,.02), (.75,.18,.02),chalk,.0)
                block("Corner mark", (x+4.78*k,3.22*j,.02), (.15,.80,.02),chalk,.0)
    for x in (-10.92,10.92):
        for y in (-3.48,-1.65,.18,2.01,3.84):
            block("Guard", (x,y,.06), (.44,1.55,.11), zinc)
    for j in range(28):
        x = -11.25 + j*.83
        block("Recess", (x,-5.278,-.345), (.46,.018,.14), shadow,.0)
    # Rear runway and a travelling hoist. Both stay at the same coordinates.
    for x in (-10.82,-.22,10.82):
        for z,w,h,mat in ((.19,.83,.38,steel),(.58,.60,.55,yellow),(3.19,.34,4.8,zinc)):
            block("Stanchion", (x,4.58,z), (w,w,h), mat)
        for d in (-1,1):
            if abs(x+d*1.26) < 11.4:
                rod((x,4.58,4.02),(x+d*1.26,4.58,5.28),.18,steel)
    for z,w,h,mat in ((5.22,.79,.18,steel),(5.56,.40,.58,yellow),(5.87,.74,.10,sand)):
        block("Crane girder", (0,4.58,z), (22.96,w,h),mat)
    for j in range(25):
        block("Girder web",(-11.08+j*.923,4.37,5.56),(.066,.18,.53),sand)
    for j in range(15):
        x = -11.05+j*1.58
        block("Rail post",(x,4.83,6.20),(.052,.052,.68),steel,.006)
    block("Rail", (0,4.83,6.51),(22.2,.063,.064),steel,.006)
    for j in (1,-1):
        x = 1.0+j*.64
        block("Trolley",(x,4.04,5.46),(.30,1.52,1.09),shadow,.05)
    block("Lifting mechanism", (1.0,3.65,5.43), (2.20,1.12,.84),yellow,.08)
    for d in (-1,1):
        x = 1.0+d*.35
        rod((x,3.46,5.37),(1+d*.13,3.46,3.72),.055,coal)
    block("Hook housing", (1,3.46,3.72), (.54,.46,.52),shadow,.10)
    block("Hook housing", (1,3.20,3.72), (.28,.08,.34),yellow,.02)
    for j in range(9):
        def pt(i):
            t = math.pi*.5+i*.53
            return 1+.24*math.cos(t),3.44,3.28+.24*math.sin(t)
        rod(pt(j),pt(j+1),.085,shadow)


def assembly(cx, primary, trim, reflected):
    # Each unit travels with its support skids. Local cross sections describe
    # the rounded transition between the double bottom and the shell.
    d = -1 if reflected else 1
    def p(x,y,z):
        return (cx+x*d,y,z)
    for x in (-2.85,1.42,3.18):
        block("Cradle", p(x,0,.18), (.63,6.05,.35), shadow)
        block("Cradle cap",p(x,0,.39),(.74,6.10,.12), steel)
    path = [(-4.02,3.42),(-3.91,2.48),(-3.66,1.62),(-3.18,.95),(-2.49,.58),(-1.56,.49),(4.01,.49)]
    skin([p(x,-2.92,z) for x,z in path], (0,5.84,0), primary,.16)
    # End plates preserve the silhouette. Inner floors and frames give depth.
    def panel(y):
        poly = path+[(4.01,2.85),(-2.22,2.85)]
        vertices = [p(x,yy,z) for yy in (y-.063,y+.063) for x,z in poly]
        n = len(poly)
        faces = [list(range(n)), list(reversed(range(n,2*n)))]
        faces += [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
        if d == -1:
            faces = [tuple(reversed(f)) for f in faces]
        mesh("Watertight floor", vertices, faces, primary,.03)
    for y in (-2.90,2.90):
        panel(y)
        rod(p(-2.22,y,2.86),p(4.05,y,2.86),.14,trim)
        rod(p(-4.02,y,3.44),p(-2.22,y,2.86),.14,trim)
    for x in (-2.16,-.08,1.99,3.96):
        block("Girder",p(x,0,1.717),(.124,5.82,2.26),primary)
        block("Rider plate",p(x,0,2.85),(.22,6.02,.105),trim)
    rod(p(-4.02,-3,3.44),p(-4.02,3,3.44),.17,trim)
    for y in (-1.46,0,1.46):
        panel(y)
        rod(p(-3.96,y,3.42),p(-2.20,y,2.90),.116,trim)
        rod(p(-2.23,y,2.90),p(4,y,2.90),.116,trim)
    for x in (-2.15,-.07,1.99,3.94):
        block("Face stiffener",p(x,-3.05,1.72),(.094,.19,2.30),trim)
    for x in (-1.76,2.52):
        block("Padeye",p(x,-2.63,3.03),(.45,.18,.37),sand,.08)
        block("Padeye",p(x,2.63,3.03),(.45,.18,.37),sand,.08)
    for y in (-2.21,-.735,.735,2.21):
        rod(p(-4.08,y,3.46),p(-3.99,y,2.47),.085,trim)
        rod(p(-3.99,y,2.47),p(-3.74,y,1.62),.085,trim)
        rod(p(-3.74,y,1.62),p(-3.27,y,.95),.085,trim)


def aim(ob, center):
    ob.rotation_euler=(Vector(center)-ob.location).to_track_quat('-Z','Y').to_euler()


def softbox(xyz, watt, span):
    light = bpy.data.lights.new("Softbox", 'AREA')
    light.shape = 'DISK'
    light.energy = watt
    light.size = span
    lamp = bpy.data.objects.new("Softbox",light)
    sc.collection.objects.link(lamp)
    lamp.location=xyz
    aim(lamp,(0,0,1))


yard()
assembly(5.37,plum,pale,True)
before = set(sc.objects)
assembly(-5.37,blue,lip,False)
moved = set(sc.objects)-before
cam = bpy.data.cameras.new('Orthographic')
cam.type = 'ORTHO'
cam.ortho_scale = 26.4
sc.camera = bpy.data.objects.new('View',cam)
sc.collection.objects.link(sc.camera)
sc.camera.location=(4.8,-39,26.5)
aim(sc.camera,(0,0,2.79))
softbox((-8,-9,18),3600,9)
softbox((12,-9,12),1850,10)
softbox((1,10,14),2350,9)
for frame in ('before','after'):
    if frame == 'after':
        for obj in moved:
            obj.hide_render = True
    sc.render.filepath = str(HERE/(frame+('_draft' if QUICK else '')+'.png'))
    bpy.ops.render.render(write_still=True)
