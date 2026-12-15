class_name Changes
extends RefCounted
## Rebuilds the battle's picture from the changes the game sends (src/begin/remote/changes.py, whose `apply` this
## follows step for step): a dictionary that changed in part lists its changed keys, keys that went away are
## listed under "$removed", and anything else is sent whole.

const REMOVED := "$removed"


## `old` with `changes` applied. `old` is changed in place where it is a dictionary, and returned.
static func apply(old: Variant, changes: Variant) -> Variant:
	if not (old is Dictionary and changes is Dictionary):
		return changes
	var into: Dictionary = old
	var diff: Dictionary = changes
	for key: Variant in diff.get(REMOVED, []):
		into.erase(key)
	for key: String in diff:
		if key == REMOVED:
			continue
		var was: Variant = into.get(key)
		var value: Variant = diff[key]
		into[key] = apply(was, value) if was is Dictionary and value is Dictionary else value
	return into
