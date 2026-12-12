"""Blender --background --factory-startup --python render_bay.py"""
import bpy
import math
from pathlib import Path
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine='CYCLES'
sc.cycles.samples=22
sc.cycles.use_denoising=True
sc.render.resolution_x, sc.render.resolution_y = 1728,888
sc.render.resolution_percentage=100
sc.render.film_transparent=True
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGBA'
sc.world=bpy.data.worlds.new("Studio")
sc.world.use_nodes=True
sc.world.node_tree.nodes.get('Background').inputs[0].default_value=(0.82,0.88,1,1)
sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.64
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
def mat(n,c,metal=.05):
    m=bpy.data.materials.new(n);m.diffuse_color=(*c,1)
    m.use_nodes=True
    shader=m.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=(*c,1)
    shader.inputs['Metallic'].default_value=metal
    shader.inputs['Roughness'].default_value=.43
    return m
concrete=mat('Cast slab',(.48,.545,.57))
white=mat('Paint',(.94,.96,.95))
steel=mat('Steel',(.08,.127,.155),.45)
ochre=mat('Safety',(.96,.49,.072))
teal=mat('I',(.015,.325,.31),.23)
blue=mat('T',(.045,.13,.24),.23)
iron=mat('Edges',(.32,.46,.52),.55)
def box(x,y,z,w,d,h,m,bevel=0,rot=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z))
    o=bpy.context.object;o.dimensions=(w,d,h)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.rotation_euler.y=rot;o.data.materials.append(m)
    if bevel:
        mod=o.modifiers.new('Chamfer','BEVEL');mod.width=bevel;mod.segments=3
    return o
def lettering(x,y,z,mark,sz,m):
    bpy.ops.object.text_add(location=(x,y,z),rotation=(math.pi/2,0,0))
    o=bpy.context.object;t=o.data;t.body=mark;t.size=sz;t.align_x='CENTER';t.align_y='CENTER'
    t.extrude=.012;t.materials.append(m)
box(0,0,-.17,12,5.85,.34,concrete,.055)
for x in (-5.8,0,5.8):
    box(x,0,.012,.07,4.8,.02,white)
for y in (-2.38,2.38):
    box(0,y,.012,11.6,.08,.02,white)
    box(0,1.13*y,.05,12,.135,.1,steel,.012)
    box(0,1.13*y,.12,12,.053,.04,iron)
for x in (-2.85,2.85):
    for i in range(12):
        for y in (-1.96,1.96): box(x-2.19+i*.39,y,.022,.24,.08,.02,ochre)
    for i in range(10):
        for dx in (-2.39,2.39):box(x+dx,-1.78+i*.395,.022,.08,.25,.02,ochre)
# Rear trussed runway and its columns, outside the clear floor.
for x in (-5.78,0,5.78):
    box(x,2.7,1.08,.19,.22,1.96,iron,.02)
    box(x,2.7,.32,.33,.36,.49,ochre,.025)
for z in (1.75,2.17):box(0,2.7,z,12,.21,.115,steel,.018)
for i in range(25):box(-5.76+i*.48,2.7,1.96,.054,.08,.63,iron,0,(-1)**i*.86)
def hull(x,c,name):
    for a in (-1.66,0,1.66):
        box(x+a,0,.145,.39,3.38,.29,steel,.04)
        box(x+a,0,.314,.48,3.6,.06,iron)
    box(x,0,.44,4.46,3.68,.20,c,.04)
    for y in (-1.78,1.78):box(x,y,1.065,4.46,.15,1.31,c,.022)
    for dx in (-2.125,2.125):
        box(x+dx,0,1.115,.19,3.68,1.5,c,.035)
        box(x+dx,0,1.882,.22,3.72,.057,iron,.012)
    for dx in (-1.4,-.71,0,.71,1.4):box(x+dx,0,.866,.09,3.52,.74,c,.025)
    for y in (-1.04,0,1.04):box(x,y,.86,4.28,.11,.72,c,.016)
    for dx in (-1.85,-1.5,-1.15,-.8,.8,1.15,1.5,1.85):
        box(x+dx,-1.892,1.06,.067,.12,1.26,c,.012)
    for y in (-1.85,1.85):box(x,y,1.72,4.46,.14,.068,iron,.012)
    lettering(x,-1.864,1.076,name,1.26,white)
    for a in (-1.94,1.94):
        for y in (-1.6,1.6):box(x+a,y,1.81,.19,.19,.27,ochre,.035)
hull(2.85,blue,"T")
def point(o):o.rotation_euler=(Vector((0,0,.9))-o.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.light_add(type='AREA',location=(-3,-5,10))
light=bpy.context.object;light.data.energy=1420;light.data.shape='DISK';light.data.size=7;point(light)
bpy.ops.object.camera_add(location=(4,-23,15))
sc.camera=bpy.context.object;sc.camera.data.type='ORTHO';sc.camera.data.ortho_scale=13.10;point(sc.camera)
dst=Path(__file__).resolve().parent/'bay'
dst.mkdir(exist_ok=True)
for state in ('after','before'):
    if state=='before':hull(-2.85,teal,"I")
    sc.render.filepath=str(dst/(state+'.png'))
    bpy.ops.render.render(write_still=True)
