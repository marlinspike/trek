class_name StarshipModel
extends Node3D
## A starship in 3D. By default the Enterprise of the warp scenes and the title screen: the menu's showpiece heavy
## cruiser, baked from the same design as her sprite (tools/bake_ship_mesh.py, from tools/render_ship.py): saucer,
## neck, engineering hull, pylons and nacelles, with her plating, panel lines, lit windows, blue grilles and bussard
## caps. KLINGON is the title screen's battle cruiser, baked the same way from its sprite's design. Read from the
## game's assets. Forward is −Z. `drive` (0..1+) is how hard the warp engines are working: the grilles and caps
## brighten with it. `damage` (0..1) sets fires flickering on her hull (the Enterprise's). `cloak` (0..1) hides
## her behind a cloak's ripple; `dark` (0..1) puts her own lights out, as a dying ship's fail.

const MODEL := "ships/model"
const KLINGON := "ships/model-klingon"
const WINDOW_LIGHT := 1.8          # how bright her own lights are (windows, deflector, impulse, navigation)
const WARP_IDLE := 0.8             # the grilles and caps at rest, and how much brighter each unit of drive makes them
const WARP_PER_DRIVE := 3.0

var drive := 0.25:
	set(v):
		drive = v
		_glow()
var damage := 0.0
var cloak := 0.0:
	set(v):
		cloak = v
		_cloaking()
var dark := 0.0:
	set(v):
		dark = v
		for m: ShaderMaterial in [_material, _cloak_material]:
			if m != null:
				m.set_shader_parameter("dark", v)

var model := MODEL               # which ship: set before she is added to the scene
var _material: ShaderMaterial
var _cloak_material: ShaderMaterial
var _hull: MeshInstance3D
var _fires: Array[OmniLight3D] = []
var _t := 0.0

static var _meshes: Dictionary = {}
static var _textures: Dictionary = {}


func _init(which := MODEL) -> void:
	model = which


func _ready() -> void:
	_hull = MeshInstance3D.new()
	_hull.mesh = model_mesh(model)
	_material = _paint(preload("res://shaders/starship.gdshader"))
	_cloak_material = _paint(preload("res://shaders/starship_cloak.gdshader"))
	add_child(_hull)
	_cloaking()
	if model != MODEL:
		_glow()
		return
	for i in 3:                # where she burns when hurt: the saucer's top, the hull's flank, a nacelle
		var fire := OmniLight3D.new()
		fire.light_color = Color(1.0, 0.45, 0.15)
		fire.omni_range = 2.2
		fire.light_energy = 0.0
		fire.position = [Vector3(1.35, 0.75, -4.0), Vector3(-0.8, 0.1, 2.9), Vector3(-2.55, 0.55, 5.0)][i]
		add_child(fire)
		_fires.append(fire)
	_glow()


## A ship's baked mesh (mesh.bin.gz: int32 vertex and index counts, float32 positions, normals, uvs, int32
## indices), read once for every scene.
static func model_mesh(which := MODEL) -> ArrayMesh:
	if _meshes.has(which):
		return _meshes[which]
	var mesh := ArrayMesh.new()
	_meshes[which] = mesh
	var path := Look.assets_dir().path_join(which).path_join("mesh.bin.gz")
	var packed := FileAccess.get_file_as_bytes(path)
	if packed.is_empty():
		push_warning("no ship model at " + path)
		return mesh
	var raw := packed.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)
	var nv := raw.decode_s32(0)
	var ni := raw.decode_s32(4)
	var at := 8
	var pos := raw.slice(at, at + nv * 12).to_float32_array()
	at += nv * 12
	var nrm := raw.slice(at, at + nv * 12).to_float32_array()
	at += nv * 12
	var uv := raw.slice(at, at + nv * 8).to_float32_array()
	at += nv * 8
	var idx := raw.slice(at, at + ni * 4).to_int32_array()
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	verts.resize(nv)
	normals.resize(nv)
	uvs.resize(nv)
	for i in nv:
		verts[i] = Vector3(pos[3 * i], pos[3 * i + 1], pos[3 * i + 2])
		normals[i] = Vector3(nrm[3 * i], nrm[3 * i + 1], nrm[3 * i + 2])
		uvs[i] = Vector2(uv[2 * i], uv[2 * i + 1])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = idx
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


static func _texture(which: String, name: String) -> Texture2D:
	var key := which + "/" + name
	if _textures.has(key):
		return _textures[key]
	var img := Image.load_from_file(Look.assets_dir().path_join(which).path_join(name + ".png"))
	var tex: Texture2D = null
	if img != null and not img.is_empty():
		img.generate_mipmaps()
		tex = ImageTexture.create_from_image(img)
	_textures[key] = tex
	return tex


func _process(delta: float) -> void:
	_t += delta
	for i in _fires.size():   # a hurt ship flickers where she burns
		var lit := clampf(damage * 2.0 - 0.4 - i * 0.35, 0.0, 1.0)
		_fires[i].light_energy = lit * (2.0 + 1.4 * sin(_t * (13.0 + i * 4.1)) + 0.8 * sin(_t * 31.0 + i))


## Keep only one piece of her, as a ship breaking up (title/title_fx.gd Breakup): the side `keep_a` (±1, 0 for
## none) of the plane `a` (her own space: normal and offset), and likewise of `b`, glowing by `burn` where torn.
func cut(a: Vector4, keep_a: float, b: Vector4, keep_b: float, burn: float) -> void:
	for k: String in ["cut_a", "cut_b", "keep_a", "keep_b", "burn"]:
		var v: Variant = {"cut_a": a, "cut_b": b, "keep_a": keep_a, "keep_b": keep_b, "burn": burn}[k]
		_material.set_shader_parameter(k, v)


func _paint(shader: Shader) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = shader
	for name: String in ["albedo", "light", "warp"]:
		m.set_shader_parameter(name + "_tex", _texture(model, name))
	m.set_shader_parameter("light_level", WINDOW_LIGHT)
	m.set_shader_parameter("dark", dark)
	return m


## Solid, she draws as any ship; while the cloak is up at all, through the cloak's shader (which sees what is
## behind her, so costs more).
func _cloaking() -> void:
	if _hull == null:
		return
	_cloak_material.set_shader_parameter("cloak", cloak)
	_hull.material_override = _cloak_material if cloak > 0.0 else _material


func _glow() -> void:
	for m: ShaderMaterial in [_material, _cloak_material]:
		if m != null:
			m.set_shader_parameter("warp_level", WARP_IDLE + drive * WARP_PER_DRIVE)
