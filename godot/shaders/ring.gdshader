shader_type canvas_item;
render_mode blend_add;
// A soft ring of light spreading from a blast and fading as it goes.
uniform float t = 0.0;            // 0..1 through its life
uniform float power = 1.0;
uniform vec4 tint : source_color = vec4(1.0, 0.7, 0.4, 1.0);

void fragment() {
	float r = length(UV * 2.0 - 1.0);
	float edge = mix(0.2, 1.0, t);
	float w = mix(0.06, 0.02, t);
	float ring = exp(-pow((r - edge) / w, 2.0));
	float a = ring * pow(1.0 - t, 1.6);
	COLOR = vec4(tint.rgb * power * a, a);
}
