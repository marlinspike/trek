class_name StarshipModel
extends Node3D
## The Enterprise for the warp scenes: the menu's showpiece heavy cruiser in 3D, baked from the same design as
## her sprite (tools/bake_ship_mesh.py, from tools/render_ship.py): saucer, neck, engineering hull, pylons and
## nacelles, with her plating, panel lines, lit windows, blue grilles and bussard caps. Read from the game's assets
## (ships/model). Forward is −Z. `drive` (0..1+) is how hard the warp engines are working: the grilles and caps
## brighten with it. `damage` (0..1) sets fires flickering on her hull.

const MODEL := "ships/model"
const WINDOW_LIGHT := 1.8          # how bright her own lights are (windows, deflector, impulse, navigation)
const WARP_IDLE := 0.8             # the grilles and caps at rest, and how much brighter each unit of drive makes them
const WARP_PER_DRIVE := 3.0

var drive := 0.25:
	set(v):
		drive = v
		_glow()
var damage := 0.0

var _material: ShaderMaterial
var _fires: Array[OmniLight3D] = []
var _t := 0.0

static var _mesh: ArrayMesh
static var _textures: Dictionary = {}


func _ready() -> void:
	var hull := MeshInstance3D.new()
	hull.mesh = model_mesh()
	_material = ShaderMaterial.new()
	_material.shader = preload("res://shaders/starship.gdshader")
	for name: String in ["albedo", "light", "warp"]:
		_material.set_shader_parameter(name + "_tex", _texture(name))
	_material.set_shader_parameter("light_level", WINDOW_LIGHT)
	hull.material_override = _material
	add_child(hull)
	for i in 3:                # where she burns when hurt: the saucer's top, the hull's flank, a nacelle
		var fire := OmniLight3D.new()
		fire.light_color = Color(1.0, 0.45, 0.15)
		fire.omni_range = 2.2
		fire.light_energy = 0.0
		fire.position = [Vector3(1.35, 0.75, -4.0), Vector3(-0.8, 0.1, 2.9), Vector3(-2.55, 0.55, 5.0)][i]
		add_child(fire)
		_fires.append(fire)
	_glow()


## The baked mesh (mesh.bin.gz: int32 vertex and index counts, float32 positions, normals, uvs, int32 indices),
## read once for every scene.
static func model_mesh() -> ArrayMesh:
	if _mesh != null:
		return _mesh
	_mesh = ArrayMesh.new()
	var path := Look.assets_dir().path_join(MODEL).path_join("mesh.bin.gz")
	var packed := FileAccess.get_file_as_bytes(path)
	if packed.is_empty():
		push_warning("no ship model at " + path)
		return _mesh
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
	_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return _mesh


static func _texture(name: String) -> Texture2D:
	if _textures.has(name):
		return _textures[name]
	var img := Image.load_from_file(Look.assets_dir().path_join(MODEL).path_join(name + ".png"))
	var tex: Texture2D = null
	if img != null and not img.is_empty():
		img.generate_mipmaps()
		tex = ImageTexture.create_from_image(img)
	_textures[name] = tex
	return tex


func _process(delta: float) -> void:
	_t += delta
	for i in _fires.size():   # a hurt ship flickers where she burns
		var lit := clampf(damage * 2.0 - 0.4 - i * 0.35, 0.0, 1.0)
		_fires[i].light_energy = lit * (2.0 + 1.4 * sin(_t * (13.0 + i * 4.1)) + 0.8 * sin(_t * 31.0 + i))


func _glow() -> void:
	if _material != null:
		_material.set_shader_parameter("warp_level", WARP_IDLE + drive * WARP_PER_DRIVE)
