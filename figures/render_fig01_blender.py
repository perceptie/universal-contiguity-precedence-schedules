"""Reproducible Blender 5.2.2 LTS script rendering paired 3D shipyard bay states
for Figure 1 (Annals of Operations Research).

Renders two identical-camera isometric/orthographic shipyard assembly-bay scenes
at time t = 4:
  1. fig01_blender_orig.png  -- Original execution: hull block A locked at (0,0),
                                block B at (1,0), locked resident at (2,0).
  2. fig01_blender_usn.png   -- Normalized execution: block A vacated (0,0) before
                                t = 4 (dashed painted pad exposed), B and resident
                                unchanged at (1,0) and (2,0).

Visual design: cool slate-blue shipyard concrete paving, dark industrial red
portal gantry crane framing the rear rail (never occluding the three bay
footprints), beveled marine hull-block steel superstructures with deck ribs and
lifting lugs, and soft studio global illumination. All typography and callout
leaders are added in vector form by compose_fig01.py.
"""
import math
import os
import sys
import bpy
from mathutils import Vector, Euler

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(OUT_DIR, "blender_raw")
os.makedirs(RAW_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, base_color, roughness=0.55, metallic=0.0, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_box(name, center, size, mat, bevel=0.0, collection=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    obj.data.materials.append(mat)
    if collection is not None:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        collection.objects.link(obj)
    return obj


def add_cylinder(name, center, radius, depth, rot=(0, 0, 0), mat=None, vertices=24, collection=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=center, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if mat is not None:
        obj.data.materials.append(mat)
    if collection is not None:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        collection.objects.link(obj)
    return obj


def add_dashed_rect(prefix, cx, cy, w, h, z, dash_len, gap_len, stroke_w, mat, col):
    """Build crisp painted floor stripes along a rectangle perimeter."""
    objs = []
    # Bottom and top edges along X
    for side_idx, y in enumerate([cy - h / 2, cy + h / 2]):
        x = cx - w / 2
        end = cx + w / 2
        k = 0
        while x < end - 1e-4:
            seg = min(dash_len, end - x)
            o = add_box(f"{prefix}_x{side_idx}_{k}", (x + seg / 2, y, z), (seg, stroke_w, 0.008), mat, collection=col)
            objs.append(o)
            x += dash_len + gap_len
            k += 1
    # Left and right edges along Y
    for side_idx, x in enumerate([cx - w / 2, cx + w / 2]):
        y = cy - h / 2
        end = cy + h / 2
        k = 0
        while y < end - 1e-4:
            seg = min(dash_len, end - y)
            o = add_box(f"{prefix}_y{side_idx}_{k}", (x, y + seg / 2, z), (stroke_w, seg, 0.008), mat, collection=col)
            objs.append(o)
            y += dash_len + gap_len
            k += 1
    return objs


def add_solid_frame(prefix, cx, cy, w, h, z, stroke_w, mat, col):
    # Slightly stagger X vs Y bars by 0.0015 in z to avoid any coplanar z-fighting at corners
    add_box(f"{prefix}_b", (cx, cy - h / 2, z), (w + stroke_w, stroke_w, 0.007), mat, collection=col)
    add_box(f"{prefix}_t", (cx, cy + h / 2, z), (w + stroke_w, stroke_w, 0.007), mat, collection=col)
    add_box(f"{prefix}_l", (cx - w / 2, cy, z + 0.0012), (stroke_w, h - stroke_w, 0.007), mat, collection=col)
    add_box(f"{prefix}_r", (cx + w / 2, cy, z + 0.0012), (stroke_w, h - stroke_w, 0.007), mat, collection=col)


def build_hull_block(prefix, cx, cy, footprint_w, footprint_d, height, main_mat, deck_mat, trim_mat, style="A", col=None):
    """Build a recognizable marine hull-block superstructure sitting squarely
    inside a unit assembly-bay footprint (never overhanging its slot)."""
    objs = []
    bw = footprint_w * 0.84
    bd = footprint_d * 0.82
    base_h = 0.055
    # Heavy welded keel skid / base plate
    objs.append(add_box(f"{prefix}_keel", (cx, cy, base_h / 2), (bw, bd, base_h), trim_mat, bevel=0.008, collection=col))

    # Main hull compartment body
    body_h = height * 0.68
    body_z = base_h + body_h / 2
    objs.append(add_box(f"{prefix}_body", (cx, cy, body_z), (bw * 0.96, bd * 0.95, body_h), main_mat, bevel=0.018, collection=col))

    # Stepped upper deck superstructure (gives authentic shipyard hull-section silhouette)
    top_h = height * 0.28
    top_z = base_h + body_h + top_h / 2
    if style == "A":
        # Asymmetric bilge-to-deck section with longitudinal bulkhead ribs
        objs.append(add_box(f"{prefix}_upper", (cx - 0.04, cy + 0.03, top_z), (bw * 0.72, bd * 0.74, top_h), deck_mat, bevel=0.014, collection=col))
        for rx in (-0.28, -0.10, 0.08, 0.26):
            objs.append(add_box(f"{prefix}_rib_{rx:.2f}", (cx + rx, cy, base_h + body_h + 0.018), (0.028, bd * 0.88, 0.036), trim_mat, collection=col))
        # Four yellow/metallic crane lifting padeyes on top corners
        for lx in (-0.26, 0.22):
            for ly in (-0.24, 0.24):
                objs.append(add_box(f"{prefix}_lug_{lx:.2f}_{ly:.2f}", (cx + lx, cy + ly, base_h + body_h + top_h + 0.025), (0.045, 0.030, 0.05), trim_mat, bevel=0.005, collection=col))
    elif style == "B":
        # Twin-bay transverse hull section with side coamings
        objs.append(add_box(f"{prefix}_upper_l", (cx - 0.17, cy, top_z), (bw * 0.34, bd * 0.82, top_h * 0.92), deck_mat, bevel=0.012, collection=col))
        objs.append(add_box(f"{prefix}_upper_r", (cx + 0.17, cy, top_z), (bw * 0.34, bd * 0.82, top_h * 0.92), deck_mat, bevel=0.012, collection=col))
        for ry in (-0.24, 0.0, 0.24):
            objs.append(add_box(f"{prefix}_cross_{ry:.2f}", (cx, cy + ry, base_h + body_h + 0.018), (bw * 0.88, 0.032, 0.036), trim_mat, collection=col))
    else:
        # Locked resident: massive dark-steel stern/engine-room block with raised coaming & diagonal clamp rails
        objs.append(add_box(f"{prefix}_upper", (cx, cy, top_z), (bw * 0.82, bd * 0.80, top_h * 1.15), deck_mat, bevel=0.015, collection=col))
        objs.append(add_box(f"{prefix}_hatch", (cx, cy, base_h + body_h + top_h * 1.15 + 0.028), (bw * 0.44, bd * 0.42, 0.055), trim_mat, bevel=0.008, collection=col))
        # Corner tie-down stanchions indicating physically locked occupancy
        for lx in (-bw * 0.48, bw * 0.48):
            for ly in (-bd * 0.46, bd * 0.46):
                objs.append(add_box(f"{prefix}_clamp_{lx:.2f}_{ly:.2f}", (cx + lx, cy + ly, 0.065), (0.065, 0.065, 0.13), trim_mat, bevel=0.006, collection=col))
    return objs


def build_gantry_crane(col, mat_red, mat_red_dark, mat_steel, mat_yellow):
    """Build an authentic shipyard Goliath portal gantry crane straddling the rear
    rail so it gives unmistakable shipyard identity while keeping all three bay
    footprints 100% unobstructed from the isometric camera."""
    rail_y_back = 1.18
    rail_y_front = -1.06
    crane_x = 1.92  # Positioned cleanly to the upper-right over the rear/right end

    # Steel crane tracks running full length along front & back edges of assembly bay
    for tag, ry in (("back", rail_y_back), ("front", rail_y_front)):
        add_box(f"rail_bed_{tag}", (0.0, ry, 0.012), (5.8, 0.13, 0.024), mat_steel, collection=col)
        add_box(f"rail_bar_{tag}", (0.0, ry, 0.032), (5.8, 0.045, 0.022), mat_red_dark, collection=col)

    # Crane portal girder spanning across the bay along Y at x = crane_x (well behind slot (2,0) right edge)
    beam_z = 1.62
    span_y = rail_y_back - rail_y_front + 0.34
    mid_y = (rail_y_back + rail_y_front) / 2.0

    # Rear leg & front leg bogies + slanted A-frame legs (kept at x = 1.92, outside the 3×1 bay [-1.5, 1.5])
    for tag, ry in (("back", rail_y_back), ("front", rail_y_front)):
        # Wheeled bogie sill beam along X
        add_box(f"crane_bogie_{tag}", (crane_x, ry, 0.095), (0.58, 0.14, 0.11), mat_red_dark, bevel=0.008, collection=col)
        # Safety yellow bumper tips
        for dx in (-0.30, 0.30):
            add_box(f"crane_bump_{tag}_{dx:.1f}", (crane_x + dx, ry, 0.095), (0.04, 0.145, 0.10), mat_yellow, collection=col)
        # Dual slanted portal legs rising to the main box girder
        for dx in (-0.19, 0.19):
            p0 = Vector((crane_x + dx, ry, 0.13))
            p1 = Vector((crane_x + dx * 0.45, ry, beam_z - 0.06))
            mid = (p0 + p1) / 2.0
            vec = p1 - p0
            length = vec.length
            leg = add_box(f"crane_leg_{tag}_{dx:.2f}", mid, (0.09, 0.10, length), mat_red, bevel=0.008, collection=col)
            leg.rotation_mode = "QUATERNION"
            leg.rotation_quaternion = vec.to_track_quat("Z", "Y")

    # Main horizontal Goliath overhead box girder (iconic shipyard red beam)
    add_box("crane_girder_main", (crane_x, mid_y, beam_z), (0.20, span_y, 0.22), mat_red, bevel=0.012, collection=col)
    add_box("crane_girder_cap", (crane_x, mid_y, beam_z + 0.12), (0.23, span_y + 0.04, 0.03), mat_red_dark, collection=col)
    # Trolley carriage perched along the girder
    add_box("crane_trolley", (crane_x - 0.02, 0.35, beam_z - 0.13), (0.28, 0.30, 0.12), mat_red_dark, bevel=0.008, collection=col)
    add_box("crane_cab", (crane_x - 0.18, 0.56, beam_z - 0.15), (0.14, 0.16, 0.14), mat_steel, bevel=0.008, collection=col)


def build_background_context(col, mat_concrete, mat_apron, mat_road, mat_building, mat_dock_water, mat_line_white):
    """Low-contrast architectural shipyard ground apron & distant context
    inspired by Fig01_shipyard_problem.png."""
    # Main concrete assembly yard apron
    add_box("yard_ground", (0.0, 0.0, -0.06), (12.0, 9.0, 0.12), mat_concrete, collection=col)
    # Raised central assembly bay platform framing the 3×1 unit bay cleanly
    add_box("bay_pad_surround", (0.0, 0.0, -0.006), (3.42, 1.46, 0.016), mat_apron, bevel=0.008, collection=col)
    # Subtle road / haul lane stripe in front
    add_box("front_lane", (0.0, -1.68, -0.002), (10.0, 0.78, 0.006), mat_road, collection=col)
    # Distant low-contrast dry-dock water / wharf strip in far background for maritime context
    add_box("rear_wharf_edge", (0.0, 2.05, 0.015), (12.0, 0.24, 0.04), mat_apron, collection=col)
    add_box("rear_water", (0.0, 3.45, -0.05), (14.0, 2.6, 0.04), mat_dock_water, collection=col)
    # Painted assembly-bay grid divisions for the three unit footprints:
    # Slot (0,0) center x = -1.0; Slot (1,0) center x = 0.0; Slot (2,0) center x = +1.0; y = 0.0
    add_solid_frame("bay_outer_frame", 0.0, 0.0, 3.04, 1.04, 0.007, 0.032, mat_line_white, col)
    # Two internal bay dividers at x = -0.5 and x = +0.5 (slightly higher than frame to avoid overlap)
    add_box("bay_div_1", (-0.5, 0.0, 0.009), (0.024, 0.99, 0.007), mat_line_white, collection=col)
    add_box("bay_div_2", (0.5, 0.0, 0.009), (0.024, 0.99, 0.007), mat_line_white, collection=col)


def setup_camera_and_lighting(scene):
    # Soft overcast studio sky matching the crisp cool architectural palette of Fig01_shipyard_problem.png
    world = bpy.data.worlds.new("ShipyardStudio")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.70, 0.76, 0.82, 1.0)
    bg.inputs["Strength"].default_value = 0.55

    # Primary key sun light (soft architectural shadow toward back-right)
    sun_data = bpy.data.lights.new(name="KeySun", type="SUN")
    sun_data.energy = 1.85
    sun_data.angle = math.radians(10.0)  # Soft crisp shadows
    sun_data.color = (1.0, 0.985, 0.96)
    sun_obj = bpy.data.objects.new(name="KeySun", object_data=sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = Euler((math.radians(46), math.radians(14), math.radians(-38)), "XYZ")

    # Cool fill area light from opposite side to prevent harsh black crevices
    fill_data = bpy.data.lights.new(name="CoolFill", type="AREA")
    fill_data.energy = 55.0
    fill_data.size = 6.0
    fill_data.color = (0.82, 0.89, 0.98)
    fill_obj = bpy.data.objects.new(name="CoolFill", object_data=fill_data)
    scene.collection.objects.link(fill_obj)
    fill_obj.location = (3.8, -3.6, 4.2)
    direction = Vector((0.0, 0.0, 0.2)) - fill_obj.location
    fill_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # Isometric-style orthographic camera looking obliquely across the 3x1 bay
    # Framed so all three unit footprints (0,0), (1,0), (2,0) and the full Goliath crane girder fit cleanly.
    cam_data = bpy.data.cameras.new(name="BayCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 5.05
    cam_obj = bpy.data.objects.new(name="BayCam", object_data=cam_data)
    scene.collection.objects.link(cam_obj)
    cam_target = Vector((0.22, 0.14, 0.36))
    cam_obj.location = cam_target + Vector((-4.2, -5.8, 5.2))
    cam_dir = cam_target - cam_obj.location
    cam_obj.rotation_euler = cam_dir.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj


def configure_render(scene, width=1680, height=1180):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.45


def main():
    clear_scene()
    scene = bpy.context.scene

    # Collections
    col_site = bpy.data.collections.new("Site")
    col_block_a = bpy.data.collections.new("BlockA_Present")
    col_block_a_vac = bpy.data.collections.new("BlockA_Vacated")
    col_others = bpy.data.collections.new("Blocks_B_and_Resident")
    for c in (col_site, col_block_a, col_block_a_vac, col_others):
        scene.collection.children.link(c)

    # Materials (calibrated to Fig01_shipyard_problem.png cool slate-blue concrete + ANOR Okabe-Ito identity)
    mat_concrete = make_mat("Concrete", (0.36, 0.42, 0.49), roughness=0.84)
    mat_apron = make_mat("BayApron", (0.28, 0.34, 0.40), roughness=0.78)
    mat_road = make_mat("HaulRoad", (0.23, 0.28, 0.34), roughness=0.86)
    mat_building = make_mat("DistantShed", (0.44, 0.50, 0.56), roughness=0.76)
    mat_water = make_mat("DockWater", (0.22, 0.30, 0.38), roughness=0.32)
    mat_line_white = make_mat("BayLineWhite", (0.94, 0.96, 0.98), roughness=0.45)

    # Block A: Rich Okabe-Ito deep marine blue (#0072B2 family)
    mat_a_main = make_mat("BlockA_Blue", (0.02, 0.25, 0.49), roughness=0.40, metallic=0.18)
    mat_a_deck = make_mat("BlockA_Deck", (0.05, 0.36, 0.64), roughness=0.38, metallic=0.14)
    mat_a_trim = make_mat("BlockA_Trim", (0.01, 0.14, 0.30), roughness=0.48, metallic=0.35)

    # Vacated footprint (0,0) paint: crisp pale blue-slate floor pad + deep marine dashed border
    mat_vac_pad = make_mat("VacatedPad", (0.52, 0.63, 0.74), roughness=0.72)
    mat_vac_dash = make_mat("VacatedDash", (0.02, 0.28, 0.55), roughness=0.45)

    # Block B: Rich architectural ochre-amber steel (#C67D28 family)
    mat_b_main = make_mat("BlockB_Amber", (0.58, 0.34, 0.08), roughness=0.44, metallic=0.18)
    mat_b_deck = make_mat("BlockB_Deck", (0.72, 0.46, 0.14), roughness=0.40, metallic=0.12)
    mat_b_trim = make_mat("BlockB_Trim", (0.36, 0.20, 0.04), roughness=0.52, metallic=0.32)

    # Locked Resident: Deep industrial charcoal steel
    mat_res_main = make_mat("Resident_Dark", (0.11, 0.13, 0.17), roughness=0.50, metallic=0.30)
    mat_res_deck = make_mat("Resident_Deck", (0.18, 0.21, 0.26), roughness=0.46, metallic=0.25)
    mat_res_trim = make_mat("Resident_Trim", (0.06, 0.08, 0.10), roughness=0.55, metallic=0.42)

    # Goliath crane: industrial crimson red portal gantry framing the rear rail
    mat_crane_red = make_mat("Crane_Red", (0.38, 0.08, 0.07), roughness=0.46, metallic=0.25)
    mat_crane_dark = make_mat("Crane_Dark", (0.20, 0.05, 0.05), roughness=0.54, metallic=0.35)
    mat_steel = make_mat("Steel", (0.30, 0.33, 0.37), roughness=0.45, metallic=0.55)
    mat_yellow = make_mat("SafetyYellow", (0.85, 0.66, 0.12), roughness=0.45, metallic=0.10)

    # Build static site, crane, and persistent blocks B & Resident
    build_background_context(col_site, mat_concrete, mat_apron, mat_road, mat_building, mat_water, mat_line_white)
    build_gantry_crane(col_site, mat_crane_red, mat_crane_dark, mat_steel, mat_yellow)

    # Slot (1,0) -> x = 0.0: Block B (stays present in both snapshots)
    build_hull_block("BlockB", 0.0, 0.0, 1.0, 1.0, 0.50, mat_b_main, mat_b_deck, mat_b_trim, style="B", col=col_others)
    # Slot (2,0) -> x = +1.0: Locked resident (stays present in both snapshots)
    build_hull_block("Resident", 1.0, 0.0, 1.0, 1.0, 0.56, mat_res_main, mat_res_deck, mat_res_trim, style="R", col=col_others)

    # Slot (0,0) -> x = -1.0: State 1 (Block A present)
    build_hull_block("BlockA", -1.0, 0.0, 1.0, 1.0, 0.52, mat_a_main, mat_a_deck, mat_a_trim, style="A", col=col_block_a)

    # Slot (0,0) -> x = -1.0: State 2 (Block A vacated -> clean open concrete pad + painted dashed outline)
    add_box("VacatedFloorPad", (-1.0, 0.0, 0.006), (0.86, 0.84, 0.005), mat_vac_pad, collection=col_block_a_vac)
    add_dashed_rect("VacatedOutline", -1.0, 0.0, 0.78, 0.76, 0.012, 0.11, 0.065, 0.036, mat_vac_dash, col_block_a_vac)

    setup_camera_and_lighting(scene)
    configure_render(scene, width=1680, height=1180)

    # Render 1: Original execution at t = 4 (Block A locked in slot (0,0))
    col_block_a.hide_render = False
    col_block_a_vac.hide_render = True
    out_orig = os.path.join(RAW_DIR, "fig01_blender_orig.png")
    scene.render.filepath = out_orig
    bpy.ops.render.render(write_still=True)

    # Render 2: Normalized execution at t = 4 (Block A vacated slot (0,0))
    col_block_a.hide_render = True
    col_block_a_vac.hide_render = False
    out_usn = os.path.join(RAW_DIR, "fig01_blender_usn.png")
    scene.render.filepath = out_usn
    bpy.ops.render.render(write_still=True)

    print("RENDERED:", out_orig, out_usn)


if __name__ == "__main__":
    main()
