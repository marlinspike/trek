class_name Art
extends RefCounted
## The ships' baked sprites, read from the game's assets (src/begin/assets/ships), sized the way the Pygame map
## sizes them (ui/tactical.py and ui/fleet_art.py), and the soft round textures the effects are drawn with.
##
## Each class has twelve sprites, one per 30° of heading, lit so the light stays at the upper left whatever her
## heading: the screen picks the one nearest her course and turns it the rest of the way.

const BAKED := 12
const MIN_HULL_PX := 30.0          # ships never shrink below this many pixels on the map (hulls.py)
## The classes drawn with the hand-built heavy cruiser art (showpiece.py, fleet_art.HAND_BUILT): the heavy cruiser,
## and the dreadnought the Enterprise is, scaled to her length.
const SHOWPIECES: Array[String] = ["federation.hc", "federation.dn"]
const SHOWPIECE_PX := 7.0          # its sprite pixels per hull unit
const SHOWPIECE_CENTRE_Y := -1.0   # hull-unit y at its sprite's centre

static var _sprites: Dictionary = {}
static var _soft: Dictionary = {}


## Sprite pixels per hull unit that `length` world units of hull were baked at (fleet_art.art_px).
static func art_px(length: float) -> float:
	return maxf(2.5, minf(5.0, roundf(length * 1.25 / 100.0 * 2.0) / 2.0))


## Screen pixels per hull design unit for a hull `length` world units long at `zoom` pixels per world unit.
static func hull_k(length: float, zoom: float) -> float:
	return maxf(length * zoom, MIN_HULL_PX) / 100.0


## How many screen pixels long she is drawn.
static func drawn_length(length: float, zoom: float) -> float:
	return hull_k(length, zoom) * 100.0


## The baked sprite of class `cls` nearest `course`, or null if the class has none.
static func sprite(cls: String, course: float) -> Texture2D:
	var i := int(roundf(fposmod(course, 360.0) / (360.0 / BAKED))) % BAKED
	var key := "%s:%d" % [cls, i]
	if _sprites.has(key):
		return _sprites[key]
	var heading := i * 360 / BAKED
	var ships := Look.assets_dir().path_join("ships")
	var path := ships.path_join("heavy-cruiser-%03d.png" % heading) if cls in SHOWPIECES \
		else ships.path_join("fleet").path_join("%s-%03d.png" % [cls.replace(".", "-"), heading])
	var tex: Texture2D = null
	if FileAccess.file_exists(path):
		var img := Image.load_from_file(path)
		if img != null:
			img.generate_mipmaps()
			tex = ImageTexture.create_from_image(img)
	_sprites[key] = tex
	return tex


## The scale to draw a sprite of class `cls` at, for `k` screen pixels per hull unit.
static func sprite_scale(cls: String, length: float, k: float) -> float:
	return k / (SHOWPIECE_PX if cls in SHOWPIECES else art_px(length))


## Hull units from the hull origin to the sprite's centre, along her bow.
static func sprite_offset(cls: String) -> float:
	return SHOWPIECE_CENTRE_Y if cls in SHOWPIECES else 0.0


## A soft round texture: white in the middle falling to nothing at the edge (`core` sets how fast).
static func soft(size: int = 128, core: float = 0.25) -> Texture2D:
	var key := "%d:%.2f" % [size, core]
	if _soft.has(key):
		return _soft[key]
	var g := Gradient.new()
	g.colors = PackedColorArray([Color(1, 1, 1, 1), Color(1, 1, 1, 0.35), Color(1, 1, 1, 0)])
	g.offsets = PackedFloat32Array([0.0, core, 1.0])
	var t := GradientTexture2D.new()
	t.gradient = g
	t.width = size
	t.height = size
	t.fill = GradientTexture2D.FILL_RADIAL
	t.fill_from = Vector2(0.5, 0.5)
	t.fill_to = Vector2(1.0, 0.5)
	_soft[key] = t
	return t
