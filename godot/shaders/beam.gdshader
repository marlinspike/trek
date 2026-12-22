shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, skip_vertex_transform, shadows_disabled;
// A beam of light from `from` to `to` (world space), always turned to face the camera about its own line: a hot
// white core inside a soft coloured glow, brightest where it leaves the emitter (title/title_fx.gd Beam). `level`
// fades it; values above 1 bloom.

uniform vec3 from = vec3(0.0);
uniform vec3 to = vec3(0.0, 0.0, -1.0);
uniform float width = 0.3;
uniform vec4 color : source_color = vec4(1.0, 0.63, 0.29, 1.0);
uniform float level = 1.0;
uniform float core = 0.6;

varying float across;
varying float along;

void vertex() {
	vec3 p = mix(from, to, UV.y);
	vec3 axis = normalize(to - from + vec3(1e-5));
	vec3 eye = INV_VIEW_MATRIX[3].xyz;
	vec3 side = normalize(cross(axis, eye - p));
	vec3 w = p + side * (UV.x - 0.5) * width;
	VERTEX = (VIEW_MATRIX * vec4(w, 1.0)).xyz;
	across = (UV.x - 0.5) * 2.0;
	along = UV.y * length(to - from);
}

void fragment() {
	float glow = exp(-across * across * 5.0);
	float hot = exp(-across * across * 60.0);
	float start = 1.0 + 1.5 * exp(-along * 1.2);
	vec3 c = color.rgb * glow * 1.4 + mix(color.rgb, vec3(1.0), 0.6) * hot * core * 3.0;
	ALBEDO = c * level * start;
	ALPHA = clamp(glow * level, 0.0, 1.0);
}
