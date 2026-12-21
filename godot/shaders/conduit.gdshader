shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled;
// A transwarp conduit's mouth (title/cube_fight.gd): five green spiral arms turning into a white-hot heart,
// inside a rim of light. `open` 0..1 is how far it has opened; `flash` the burst as it does.

uniform float open = 0.0;
uniform float flash = 0.0;
uniform vec3 hive : source_color = vec3(0.36, 1.0, 0.48);

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float r = length(q) / max(open, 0.001);
	if (r > 1.3) {
		discard;
	}
	float a = atan(q.y, q.x);
	float arms = 0.0;
	for (int k = 0; k < 2; k++) {
		float spin = a + 2.4 * log(max(r, 0.02)) - TIME * (1.4 + float(k) * 0.6);
		arms += pow(0.5 + 0.5 * cos(spin * 5.0 + float(k) * 1.3), 6.0) * (k == 0 ? 1.0 : 0.5);
	}
	float body = smoothstep(1.0, 0.15, r);
	float heart = exp(-r * r * 9.0);
	float rim = exp(-pow((r - 1.0) * 9.0, 2.0));
	vec3 c = hive * (arms * body * 1.4 + rim * 0.9 + body * 0.25) + mix(hive, vec3(1.0), 0.7) * heart * 2.2;
	c += vec3(0.85, 1.0, 0.9) * flash * exp(-r * r * 1.5) * 3.0;
	float v = open;
	ALBEDO = c * v;
	ALPHA = clamp(max(max(arms * body, rim), heart) * v, 0.0, 1.0);
}
