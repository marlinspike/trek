shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled;
// A blast's shockwave (title/title_fx.gd): a flat ring of light racing out and fading, brighter at its front.

uniform float t = 0.0;            // 0..1 through its life
uniform vec4 tint : source_color = vec4(1.0, 0.7, 0.4, 1.0);
uniform float power = 2.0;

void fragment() {
	float r = length(UV * 2.0 - 1.0);
	float front = mix(0.12, 1.0, pow(t, 0.6));
	float w = mix(0.05, 0.12, t);
	float ring = exp(-pow((r - front) / w, 2.0)) + 0.25 * smoothstep(front, 0.0, r) * (1.0 - t);
	float a = ring * pow(1.0 - t, 1.5) * step(r, 1.0);
	ALBEDO = tint.rgb * power * a;
	ALPHA = clamp(a, 0.0, 1.0);
}
