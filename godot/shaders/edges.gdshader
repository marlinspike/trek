shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled;
// The edges of a box, glowing (title/cube_fight.gd): the cube's adaptation ripple spreading from it, and the
// cage round a Borg torpedo. Faces show faintly; edges bright.

uniform vec4 tint : source_color = vec4(0.36, 1.0, 0.48, 1.0);
uniform float level = 1.0;
uniform float face = 0.08;

varying vec3 local;

void vertex() {
	local = VERTEX;
}

void fragment() {
	vec3 a = abs(local) * 2.0;
	float e1 = max(a.x, a.y);
	float e2 = max(a.y, a.z);
	float e3 = max(a.x, a.z);
	float edge = max(max(smoothstep(0.93, 1.0, min(a.x, a.y)), smoothstep(0.93, 1.0, min(a.y, a.z))), smoothstep(0.93, 1.0, min(a.x, a.z)));
	float v = (edge * 1.6 + face) * level;
	ALBEDO = tint.rgb * v;
	ALPHA = clamp(v, 0.0, 1.0);
}
