class_name WeaponsPanel
extends PanelKit
## The Weapons panel (hud.WeaponsPanel): a cell per phaser bank (charge, mode, role; a click fires it, a
## right-click holds it back for point defence) and per torpedo tube (what it holds, filling as it loads),
## the spread, fire mode and point-defence buttons, and the torpedo, autoload, probe and detonate buttons.
## When the fire is split between ships each cell carries the tag of the ship it is on.

const BANK_GLOW := 0.55           # seconds a bank's cell glows after it fires
const MODE_LETTER := {"manual": "M", "assisted": "A", "automatic": "★"}
const MODE_CYCLE := ["manual", "assisted", "automatic"]
const ROLE := {"offense": "O", "flex": "", "defense": "PD"}
const SPLIT_COLOURS := [Look.CAUTION, Look.CREW]

var fired_at: Dictionary = {}     # bank index -> the screen second it last fired
var now := 0.0                    # the screen's seconds (see _process)


func _init() -> void:
	super._init()
	title = "Weapons"
	accent = Look.PHASER


func min_height() -> float:
	return 164.0


func tab_label() -> String:
	return "Weapons · split" if not own().get("split_locks", {}).is_empty() else title


## The screen's own seconds, as Pygame's time.monotonic: a bank's cell glows for BANK_GLOW real seconds after
## the news of its shot arrives. Battle time would not do: it is divided by the clock's speed, so a shot heard
## while time crawled (taking stock, a check-in) or stood still came out minutes in the future, and its cell
## glowed far past white (a lerp beyond 1 is HDR light) until the battle caught up with it.
func _process(delta: float) -> void:
	now += delta
	super._process(delta)


## The game's events: our banks that fired light their cells.
func take(events: Array) -> void:
	var me: Variant = picture.get("player")
	for e: Dictionary in events:
		if e.get("kind") == "PhaserFired" and me != null and int(e.get("ship_id", -1)) == int(me):
			fired_at[int(e.get("bank", 0))] = now


## How lit bank `i`'s cell is: 1 as it fires, 0 once BANK_GLOW has gone by. Never more than 1, never less than 0.
func bank_lit(i: int) -> float:
	return clampf(1.0 - (now - float(fired_at.get(i, -99.0))) / BANK_GLOW, 0.0, 1.0)


## {ship: [tag, name, colour]} while the weapons are divided between ships, the target first (hud.split_tags).
func split_tags(ship: Dictionary) -> Dictionary:
	var groups: Dictionary = ship.get("split_locks", {})
	if groups.is_empty():
		return {}
	var order: Array = groups.keys()
	var tgt := str(int(ship["target"])) if ship.get("target") != null else ""
	order.sort_custom(func(a: String, b: String) -> bool:
		var ka := [a != tgt, _first(groups[a])]
		var kb := [b != tgt, _first(groups[b])]
		return ka < kb)
	var names := {}
	for t: String in order:
		var c: Dictionary = picture.get("contacts", {}).get(t, {})
		names[t] = str(c["view"]["label"]).get_slice(" (", 0) if not c.is_empty() and bool(c["view"].get("identified", false)) else "#" + t
	var n := 1
	while n < 3:
		var seen := {}
		for t: String in order:
			seen[str(names[t]).substr(0, n).to_lower()] = true
		if seen.size() >= order.size():
			break
		n += 1
	var out := {}
	for k in order.size():
		var t: String = order[k]
		var nm: String = names[t]
		out[t] = [nm if nm.begins_with("#") else nm.substr(0, n).capitalize(), nm, SPLIT_COLOURS[mini(k, SPLIT_COLOURS.size() - 1)]]
	return out


static func _first(g: Array) -> int:
	var lo := 1000
	for i: Variant in g[1]:
		lo = mini(lo, int(i))
	for i: Variant in g[0]:
		lo = mini(lo, 100 + int(i))
	return lo


func _draw() -> void:
	super._draw()
	var tags := split_tags(own())
	if framed and not tags.is_empty():
		_split_key(tags, 10 + width_of(title.to_upper(), 11, "display") + 14, 5, size.x - 10)


func body(y: float) -> void:
	var ship := own()
	if ship.is_empty():
		return
	var systems: Dictionary = ship.get("systems", {})
	var cls := cls_of(str(ship.get("cls", "")))
	var rules: Dictionary = catalogue.get("rules", {})
	var tgt: Variant = picture.get("contacts", {}).get(str(int(ship["target"])), null) if ship.get("target") != null else null
	var x0 := 12.0
	var tags := split_tags(ship)
	var me := int(ship["id"])
	text("Phasers", Vector2(x0, y), Look.TEXT_DIM, 12, "ui-medium")
	var banks: Array = ship.get("banks", [])
	var tubes: Array = ship.get("tubes", [])
	var cells := maxi(1, maxi(banks.size(), tubes.size()))
	var bw := maxf(26.0, minf(40.0, floorf((size.x - 12 - (x0 + 64) - 4 * (cells - 1)) / cells)))
	var full := float(cls.get("banks_charge", 10.0))
	for i in banks.size():
		var b: Dictionary = systems.get(str(banks[i]), {})
		var r := Rect2(x0 + 64 + i * (bw + 4), y - 2, bw, 30)
		var frac := float(b.get("charge", 0.0)) / full
		var on_brg: Variant = _aim(ship, b.get("lock"), tags, tgt)
		var bears := on_brg != null and in_arc(fposmod(float(on_brg) - float(ship["course"]), 360.0), float(b["arc"][0]), float(b["arc"][1]))
		var edge := Look.GOOD if bears else Look.BORDER
		_round(r, Look.BG_INPUT, 3)
		_round(r, edge, 3, false)
		var glow := bank_lit(i)
		if glow > 0.0:
			_round(r.grow(-1), Look.BG_INPUT.lerp(Look.PHASER, 0.35 * glow), 3)
			draw_rect(r, edge.lerp(Look.PHASER, glow), false, 2.0)
		var intact := bool(b.get("intact", true))
		var col := (Look.GOOD if frac >= 0.999 else Look.CAUTION) if intact else Look.health(_h(b), bool(b.get("destroyed", false)))
		bar(Rect2(r.position.x + 4, r.end.y - 8, r.size.x - 8, 4), frac if intact else 0.0, col)
		var role := str(ROLE.get(str(b.get("role", "flex")), ""))
		text("%d" % (i + 1), r.position + Vector2(5, 3), Look.TEXT if intact else Look.ALERT, 11, "mono")
		if not _tag(r, b.get("lock") if str(b.get("role", "")) != "defense" else null, tags):
			text(str(MODE_LETTER.get(str(b.get("fire_mode", "manual")), "M")) + (" " + role if role != "" else ""),
				Vector2(r.end.x - 4, r.position.y + 3), Look.TEXT_DIM, 10, "ui", "topright")
		var lock := str(int(b["lock"])) if b.get("lock") != null else ""
		var bank := i
		add(r, func() -> void: link.request("orders.fire_phasers", {"banks": [bank]}),
			"Bank %d: %.1f/%d · arc %d° · %s · %s" % [i + 1, float(b.get("charge", 0.0)), roundi(full), roundi(float(b["arc"][1])), b.get("fire_mode", ""), b.get("role", "")]
			+ (" · on the %s" % tags[lock][1] if tags.has(lock) else "") + ". Click fires, right-click toggles PD reserve.",
			func() -> void: link.request("orders.toggle_reserve", {"bank": bank}))
	var yy := y + 34
	var inner := size.x - 12 - x0
	button(Rect2(x0, yy, 104, 22), "Fire phasers (F)", func() -> void: link.request("orders.fire_phasers", {"banks": null}),
		"Fire every charged bank that bears on the target", false, Look.PHASER)
	var b0: Dictionary = systems.get(str(banks[0]), {}) if not banks.is_empty() else {}
	var sp := float(b0.get("spread", 45.0))
	var sx := x0 + 108
	button(Rect2(sx, yy, 22, 22), "−", func() -> void: issue({"type": "SetPhaserSpread", "ship_id": me, "spread": maxf(10.0, sp - 5)}), "Narrower spread: more damage")
	text("%d°" % roundi(sp), Vector2(sx + 42, yy + 11), Look.TEXT, 12, "mono", "center")
	button(Rect2(sx + 62, yy, 22, 22), "+", func() -> void: issue({"type": "SetPhaserSpread", "ship_id": me, "spread": minf(45.0, sp + 5)}), "Wider spread: easier to hit")
	var mode := str(b0.get("fire_mode", "manual"))
	var nm: String = MODE_CYCLE[(MODE_CYCLE.find(mode) + 1) % 3]
	var mx := sx + 88
	var mw := 104.0
	button(Rect2(mx, yy, mw, 22), "Mode: %s" % mode, func() -> void: issue({"type": "SetFireMode", "ship_id": me, "weapon": "phaser", "mode": nm}),
		"Manual: on your order. Assisted: computer fires at your target when the shot is good. Automatic: computer picks targets.",
		mode != "manual", Look.PHASER)
	OwnShipPanel.pd_button(self, ship, Rect2(mx + mw + 4, yy, x0 + inner - (mx + mw + 4), 22))
	yy += 30
	var loaded := 0
	text("Tubes", Vector2(x0, yy + 1), Look.TEXT_DIM, 12, "ui-medium")
	var n_bear := 0
	for i in tubes.size():
		var t: Dictionary = systems.get(str(tubes[i]), {})
		var r := Rect2(x0 + 64 + i * (bw + 4), yy, bw, 30)
		var on_brg: Variant = _aim(ship, t.get("lock"), tags, tgt)
		var aimed := on_brg != null
		var bears := false
		if aimed:
			bears = not bool(rules.get("tube_arcs", false)) or _tube_bears(ship, i, float(on_brg))
		var state := str(t.get("state", "empty"))
		var mark := str(t.get("loaded") if t.get("loaded") != null else t.get("load_ordnance", "")).to_upper()
		if state == "loaded":
			loaded += 1
		_round(r, Look.BG_INPUT, 3)
		_round(r, Look.GOOD if bears and t.get("loaded") != null else Look.BORDER, 3, false)
		var charge := float(t.get("charge", 0.0))
		var frac := 1.0 if state == "loaded" else clampf(charge / 100.0, 0.0, 1.0) if state == "arming" else 0.0
		var lab := ""
		var col := Look.TEXT_FAINT
		match state:
			"loaded":
				lab = mark.substr(0, 4)
				col = Look.GOOD if bears or not aimed else Look.TEXT_DIM
			"damaged":
				lab = "DMG"
				col = Look.ALERT
			"dry":
				lab = "none"
				col = Look.ALERT
			"empty":
				lab = "—"
			_:
				lab = mark.substr(0, 4) if mark != "" else "%d%%" % roundi(charge)
				col = Look.CAUTION
		text("%d" % (i + 1), r.position + Vector2(4, 2), Look.TEXT_DIM, 10, "mono")
		_tag(r, t.get("lock"), tags)
		text(lab, Vector2(r.get_center().x, r.position.y + 17), col, 10, "mono", "center")
		if state == "loaded" or state == "arming":
			bar(Rect2(r.position.x + 4, r.end.y - 5, r.size.x - 8, 3), frac, Look.GOOD if state == "loaded" else Look.CAUTION)
		var prox := float(t.get("loaded_prox") if t.get("loaded") != null else t.get("load_prox", 0.0) if t.get("load_prox") != null else 0.0)
		var what: String = {"loaded": "loaded, %s prox %d" % [mark, roundi(prox)], "arming": "arming %s %d%%" % [mark, roundi(charge)],
			"empty": "empty (autoload off: 'load' arms it)", "damaged": "damaged", "dry": "no torpedoes left to load"}.get(state, state)
		var lock := str(int(t["lock"])) if t.get("lock") != null else ""
		var tube := i
		add(r, func() -> void: link.request("orders.fire_torpedoes", {"tubes": [tube]}),
			"Tube %d: %s · autoload %s %s" % [i + 1, what, "on" if bool(t.get("autoload", false)) else "off", str(t.get("load_ordnance", "")).to_upper()]
			+ (" · arc %d°" % roundi(_tube_arc(ship, i)[1]) if bool(rules.get("tube_arcs", false)) else "")
			+ (" · on the %s" % tags[lock][1] if tags.has(lock) else "")
			+ (" · target outside its arc" if aimed and not bears else "") + ". Click fires it.")
		if t.get("loaded") != null and bears:
			n_bear += 1
	if not tubes.is_empty():
		text("%d/%d" % [loaded, tubes.size()], Vector2(x0, yy + 18), Look.GOOD if loaded > 0 else Look.TEXT_FAINT, 10, "mono")
		add(Rect2(x0, yy, 60, 30), Callable(), "%d of %d tubes loaded" % [loaded, tubes.size()] + ("; %d bear on the target" % n_bear if tgt != null else ""))
	yy += 34
	var tw := 96.0
	var lw := 82.0
	var dw := 82.0
	var aw := maxf(60.0, inner - tw - lw - dw - 12)
	button(Rect2(x0, yy, tw, 22), "Fire torps (T)", func() -> void: link.request("orders.fire_torpedoes", {"tubes": null}),
		"Fire every loaded tube whose arc covers the target", false, Look.TORPEDO, 12, Callable(), not tubes.is_empty())
	var ax := x0 + tw + 4
	if not tubes.is_empty():
		var t0: Dictionary = systems.get(str(tubes[0]), {})
		var on := bool(t0.get("autoload", false))
		var ord := str(t0.get("load_ordnance", ""))
		var spec: Dictionary = catalogue.get("torpedoes", {}).get(ord, {})
		var pr := float(t0.get("load_prox")) if t0.get("load_prox") != null and float(t0["load_prox"]) != 0.0 else float(spec.get("max_prox", 0.0))
		var words := "Autoload %s · %d" % [ord.to_upper(), roundi(pr)] if on else "Autoload off"
		button(Rect2(ax, yy, aw, 22), words, func() -> void: issue({"type": "ConfigureAutoload", "ship_id": me, "weapon": "tube", "enabled": not on}),
			"Autoload %s: %s, proximity %d. It keeps the tubes loaded and never fires. Console: 'al tor al mk7 250'" % ["on" if on else "off", ord.to_upper(), roundi(pr)],
			on, Look.GOOD)
	var px := ax + aw + 4
	var launchers: Array = ship.get("launchers", [])
	var ready := 0
	var states := PackedStringArray()
	for sid: Variant in launchers:
		var l: Dictionary = systems.get(str(sid), {})
		if l.get("loaded") != null:
			ready += 1
			states.append(str(l["loaded"]))
		else:
			states.append("damaged" if not bool(l.get("intact", true)) else "loading")
	button(Rect2(px, yy, lw, 22), "Probe (P) %d" % ready if not launchers.is_empty() else "Probe (P)",
		func() -> void: link.request("orders.launch_probe", {}),
		"Launch a probe at the target. Launchers: " + (", ".join(states) if not states.is_empty() else "none"),
		false, Look.PROBE, 12, Callable(), not launchers.is_empty())
	var mine := 0
	for o: Dictionary in picture.get("ordnance", {}).values():
		if bool(o.get("friendly", false)) and str(o.get("kind", "")) == "probe" and int(o.get("owner", -1)) == me:
			mine += 1
	button(Rect2(px + lw + 4, yy, dw, 22), "Detonate %d" % mine if mine > 0 else "Detonate",
		func() -> void: issue({"type": "ControlProbe", "ship_id": me, "detonate": true}), "Detonate all our probes",
		false, Look.ALERT, 12, Callable(), mine > 0)
	if not tags.is_empty() and not framed and yy + 44 <= size.y:     # in a tab there is no title to key
		text("Split", Vector2(x0, yy + 30), Look.TEXT_DIM, 12, "ui-medium")
		_split_key(tags, x0 + 64, yy + 30, x0 + inner)


## The bearing of the ship a mount works on: its own lock when the fire is split, else the target.
func _aim(ship: Dictionary, lock: Variant, tags: Dictionary, tgt: Variant) -> Variant:
	var c: Variant = tgt
	if not tags.is_empty() and lock != null:
		c = picture.get("contacts", {}).get(str(int(lock)), null)
	if c == null:
		return null
	return bearing(float(c["view"]["x"]) - float(ship["x"]), float(c["view"]["y"]) - float(ship["y"]))


func _tube_arc(ship: Dictionary, i: int) -> Array:
	var tubes: Array = ship.get("tubes", [])
	var a: Variant = ship.get("systems", {}).get(str(tubes[i]), {}).get("arc") if i < tubes.size() else null
	return [float(a[0]), float(a[1])] if a != null else [0.0, 360.0]


func _tube_bears(ship: Dictionary, i: int, brg: float) -> bool:
	var a: Array = _tube_arc(ship, i)
	return in_arc(fposmod(brg - float(ship["course"]), 360.0), a[0], a[1])


func _tag(r: Rect2, lock: Variant, tags: Dictionary) -> bool:
	var key := str(int(lock)) if lock != null else ""
	if tags.is_empty() or not tags.has(key):
		return false
	text(str(tags[key][0]), Vector2(r.end.x - 4, r.position.y + 2), tags[key][2], 10, "mono", "topright")
	return true


func _split_key(tags: Dictionary, x: float, y: float, right: float) -> void:
	for t: String in tags:
		if right - x < 30:
			break
		var tag: Array = tags[t]
		text(str(tag[0]), Vector2(x, y), tag[2], 11, "mono")
		x += width_of(str(tag[0]), 11, "mono") + 4
		var words := fit([str(tag[1]), str(tag[1]).substr(0, 1)], right - x, 11)
		text(words, Vector2(x, y), Look.TEXT_DIM, 11)
		x += width_of(words, 11) + 12


func _h(x: Dictionary) -> float:
	return float(x["health"]) if x.get("health") != null else 1.0
