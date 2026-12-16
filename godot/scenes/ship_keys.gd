class_name ShipKeys
## The orders behind the battle's single keys and map clicks, as the Pygame screen gives them (ui/battle/input.py
## SHIP_KEYS, _left_click, _right_click): each returns the order in the wire format (or null when there is
## nothing to do), so the keys and the mouse send exactly what Pygame's would.

const TURN := 15.0                 # degrees A and D turn; with Shift, TURN_FINE
const TURN_FINE := 5.0
const FKEYS := {KEY_F2: "F2", KEY_F3: "F3", KEY_F4: "F4", KEY_F5: "F5", KEY_F6: "F6", KEY_F7: "F7", KEY_F8: "F8",
	KEY_F10: "F10", KEY_F11: "F11", KEY_F12: "F12"}   # key macros (common.FKEYS): F1 is the manual, F9 the debug view


## W and S: the next whole warp factor up (to her best) or down (to a stop).
static func warp(own: Dictionary, step: int) -> Dictionary:
	var now := float(own.get("desired_warp", 0.0))
	var w := minf(float(own.get("max_warp", 0.0)), floorf(now + 1.0)) if step > 0 else maxf(0.0, ceilf(now - 1.0))
	return {"type": "SetHelm", "ship_id": int(own["id"]), "warp": w}


## A and D: turn the ordered course 15 degrees (5 with Shift).
static func turn(own: Dictionary, sign: int, fine: bool) -> Dictionary:
	var c := fposmod(float(own.get("desired_course", 0.0)) + sign * (TURN_FINE if fine else TURN), 360.0)
	return {"type": "SetHelm", "ship_id": int(own["id"]), "course": c}


## Tab and Shift-Tab: the next contact by distance from her current target (the nearest first); null with none.
static func cycle_target(own: Dictionary, contacts: Dictionary, step: int) -> Variant:
	var ids: Array = []
	for id: String in contacts:
		ids.append(int(id))
	if ids.is_empty():
		return null
	var at := Vector2(float(own.get("x", 0.0)), float(own.get("y", 0.0)))
	ids.sort_custom(func(a: int, b: int) -> bool:
		var va: Dictionary = contacts[str(a)].get("view", {})
		var vb: Dictionary = contacts[str(b)].get("view", {})
		var da := at.distance_to(Vector2(float(va.get("x", 0.0)), float(va.get("y", 0.0))))
		var db := at.distance_to(Vector2(float(vb.get("x", 0.0)), float(vb.get("y", 0.0))))
		return da < db if da != db else a < b)
	var cur: Variant = own.get("target")
	var i := ids.find(int(cur)) if cur != null else -1
	var nxt: int = ids[posmod(i + step, ids.size())]
	return {"type": "SelectTarget", "ship_id": int(own["id"]), "target": nxt, "subsystem": own.get("target_subsystem")}


## R: aim at the next of her systems (the whole ship first); null with no target.
static func next_aim(own: Dictionary, groups: Array) -> Variant:
	if own.get("target") == null or groups.is_empty():
		return null
	var i := groups.find(own.get("target_subsystem"))
	var nxt: Variant = groups[(maxi(i, 0) + 1) % groups.size()]
	return {"type": "SelectTarget", "ship_id": int(own["id"]), "target": int(own["target"]), "subsystem": nxt}


## G: shields down if any is up, else up.
static func shields(own: Dictionary) -> Dictionary:
	var any_up := false
	for sid: Variant in own.get("shields", []):
		any_up = any_up or bool(own.get("systems", {}).get(str(sid), {}).get("up", false))
	return {"type": "SetShields", "ship_id": int(own["id"]), "up": not any_up}


## A right-click on empty space: steer for it, at her ordered warp, or cruise if she is about stopped.
static func steer(own: Dictionary, cls: Dictionary, world: Vector2) -> Dictionary:
	var crs := roundf(PanelKit.bearing(world.x - float(own.get("x", 0.0)), world.y - float(own.get("y", 0.0))))
	var w := float(own.get("desired_warp", 0.0))
	if w <= 0.5:
		var cruise := float(cls.get("max_warp", 0.0)) * float(cls.get("warp_efficiency", 1.0))
		w = minf(cruise, float(own.get("max_warp", cruise)))
	return {"type": "SetHelm", "ship_id": int(own["id"]), "course": fposmod(crs, 360.0), "warp": w}


## Shift and a right-click on a ship: close on her.
static func pursue(own: Dictionary, target: int) -> Dictionary:
	return {"type": "Pursue", "ship_id": int(own["id"]), "target": target,
		"warp": maxf(float(own.get("desired_warp", 0.0)), 1.0)}


## The name of a key macro for this key press ("F5", "^a"), or "" when it can't be one.
static func macro_name(k: InputEventKey) -> String:
	if FKEYS.has(k.keycode):
		return FKEYS[k.keycode]
	if k.ctrl_pressed and k.keycode >= KEY_A and k.keycode <= KEY_Z:
		return "^" + char(k.keycode - KEY_A + 97)
	return ""
