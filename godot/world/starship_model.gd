class_name StarshipModel
extends Node3D
## A Federation starship for the warp scenes, built from simple shapes (no model files): a saucer, a neck, the
## engineering hull with its deflector, two nacelles on pylons with glowing grilles and collectors. Forward is −Z.
## `drive` (0..1+) is how hard the warp engines are working: the grilles and collectors brighten with it. `damage`
## (0..1) scorches the hull and sets fires flickering on it.

const HULL := Color(0.62, 0.65, 0.70)
const GRILLE := Color(0.35, 0.62, 1.0)
const COLLECTOR := Color(1.0, 0.25, 0.12)
const DEFLECTOR := Color(0.45, 0.7, 1.0)

var drive := 0.25:
	set(v):
		drive = v
		_glow()
var damage := 0.0

var _grilles: Array[StandardMaterial3D] = []
var _collectors: Array[StandardMaterial3D] = []
var _deflector: StandardMaterial3D
var _fires: Array[OmniLight3D] = []
var _t := 0.0


func _ready() -> void:
	var hull := _hull_material()
	# the saucer: two shallow lenses, wide and thin, with the bridge dome on top
	_part(_sphere(4.2, 0.42), Vector3(0, 0.78, -2.6), hull)
	_part(_sphere(4.0, 0.3), Vector3(0, 0.5, -2.6), hull)
	_part(_sphere(0.9, 0.3), Vector3(0, 1.2, -2.9), hull)
	_windows(Vector3(0, 0.62, -2.6), 4.12)
	# the neck, sloping back from under the saucer to the engineering hull
	_part(_box(Vector3(1.1, 1.0, 2.6)), Vector3(0, -0.05, 0.1), hull).rotation = Vector3(-0.32, 0, 0)
	# the engineering hull, long and slim, the deflector dish at its bow
	var eng := _part(_capsule(0.8, 8.0), Vector3(0, -0.85, 2.6), hull)
	eng.rotation = Vector3(PI / 2, 0, 0)
	eng.scale = Vector3(1.15, 1.0, 0.85)
	_deflector = _glow_material(DEFLECTOR, 2.5)
	var dish := _part(_disc(0.58, 0.14), Vector3(0, -0.85, -1.36), _deflector)
	dish.rotation = Vector3(PI / 2, 0, 0)
	for side: float in [-1.0, 1.0]:
		# pylons up and out from the engineering hull to the nacelles, long and thin, behind the saucer
		var pylon := _part(_box(Vector3(0.16, 2.2, 1.5)), Vector3(1.45 * side, -0.1, 3.9), hull)
		pylon.rotation = Vector3(0, 0, -1.02 * side)
		var nacelle := _part(_capsule(0.34, 8.2), Vector3(2.4 * side, 0.55, 4.1), hull)
		nacelle.rotation = Vector3(PI / 2, 0, 0)
		nacelle.scale = Vector3(1.0, 1.0, 0.8)
		var grille := _glow_material(GRILLE, 1.0)
		_grilles.append(grille)
		_part(_box(Vector3(0.07, 0.2, 6.6)), Vector3((2.4 - 0.31) * side, 0.62, 4.3), grille)
		var collector := _glow_material(COLLECTOR, 1.0)
		_collectors.append(collector)
		_part(_sphere(0.3, 0.27), Vector3(2.4 * side, 0.55, 0.15), collector)
	_part(_box(Vector3(1.8, 0.14, 0.1)), Vector3(0, 0.7, 1.58), _glow_material(Color(1.0, 0.2, 0.1), 1.6))   # impulse
	for i in 3:
		var fire := OmniLight3D.new()
		fire.light_color = Color(1.0, 0.45, 0.15)
		fire.omni_range = 2.2
		fire.light_energy = 0.0
		fire.position = [Vector3(1.6, 0.95, -1.8), Vector3(-0.5, -0.7, 3.4), Vector3(-2.2, 0.7, -3.4)][i]
		add_child(fire)
		_fires.append(fire)
	_glow()


## Rows of lit windows round the saucer's rim (not at the back, where the impulse engines are).
func _windows(centre: Vector3, r: float) -> void:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	var dot := BoxMesh.new()
	dot.size = Vector3(0.06, 0.035, 0.02)
	dot.material = _glow_material(Color(1.0, 0.9, 0.68), 1.3)
	mm.mesh = dot
	var spots: Array[Transform3D] = []
	var rng := RandomNumberGenerator.new()
	rng.seed = 1701
	for row in 2:
		for i in 140:
			var a := TAU * i / 140.0
			if absf(wrapf(a - PI / 2.0, -PI, PI)) < 0.5 or rng.randf() < 0.25:
				continue
			var rr := r - row * 0.35
			var p := centre + Vector3(cos(a) * rr, 0.06 - row * 0.12, sin(a) * rr)
			spots.append(Transform3D(Basis(Vector3.UP, -a + PI / 2.0), p))
	mm.instance_count = spots.size()
	for i in spots.size():
		mm.set_instance_transform(i, spots[i])
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	add_child(mi)


func _process(delta: float) -> void:
	_t += delta
	for i in _fires.size():   # a hurt ship flickers where she burns
		var lit := clampf(damage * 2.0 - 0.4 - i * 0.35, 0.0, 1.0)
		_fires[i].light_energy = lit * (2.0 + 1.4 * sin(_t * (13.0 + i * 4.1)) + 0.8 * sin(_t * 31.0 + i))


func _glow() -> void:
	for m in _grilles:
		m.emission_energy_multiplier = 1.0 + drive * 9.0
	for m in _collectors:
		m.emission_energy_multiplier = 1.0 + drive * 6.0


func _hull_material() -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = HULL
	m.metallic = 0.45
	m.roughness = 0.42
	return m


func _glow_material(c: Color, energy: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c * 0.4
	m.emission_enabled = true
	m.emission = c
	m.emission_energy_multiplier = energy
	return m


func _part(mesh: Mesh, at: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.position = at
	mi.material_override = mat
	add_child(mi)
	return mi


func _sphere(r: float, half_height: float) -> SphereMesh:
	var s := SphereMesh.new()
	s.radius = r
	s.height = half_height * 2.0
	s.radial_segments = 48
	s.rings = 16
	return s


func _capsule(r: float, length: float) -> CapsuleMesh:
	var c := CapsuleMesh.new()
	c.radius = r
	c.height = length
	c.radial_segments = 32
	return c


func _disc(r: float, depth: float) -> CylinderMesh:
	var c := CylinderMesh.new()
	c.top_radius = r
	c.bottom_radius = r * 0.85
	c.height = depth
	c.radial_segments = 40
	return c


func _box(size: Vector3) -> BoxMesh:
	var b := BoxMesh.new()
	b.size = size
	return b
