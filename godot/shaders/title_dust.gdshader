shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, skip_vertex_transform, shadows_disabled;
// The title screen's near stars (title/showpiece.gd): each a soft point of light, streaming slowly toward the
// camera as the view drifts on through them, wrapping round to the far end of their box.

uniform sampler2D tex : source_color;
uniform float drift = 2.4;        // units a second
uniform float reach = 420.0;      // the box's depth
uniform float size = 1.1;

varying vec4 tone;

void vertex() {
	vec3 c = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 eye = INV_VIEW_MATRIX[3].xyz;
	vec3 rel = c - eye;
	rel.z = mod(rel.z + TIME * drift + reach, reach) - reach;
	rel.x += sin(TIME * 0.02) * 2.0;
	vec3 at = (VIEW_MATRIX * vec4(eye + rel, 1.0)).xyz;
	float far = clamp(-rel.z / reach, 0.0, 1.0);
	float fade = smoothstep(1.0, 0.85, far) * smoothstep(0.0, 0.08, far);
	float s = size * (0.6 + 0.6 * COLOR.a) * (1.0 + 2.0 * far);
	VERTEX = at + vec3(VERTEX.xy * s, 0.0);
	tone = vec4(COLOR.rgb * (0.6 + 1.2 * COLOR.a), fade);
}

void fragment() {
	float a = texture(tex, UV).a * tone.a;
	ALBEDO = tone.rgb * a;
	ALPHA = a;
}
