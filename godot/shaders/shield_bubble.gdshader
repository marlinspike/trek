shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled;
// A shield bubble round a ship (title/title_fx.gd Shield): unseen until something strikes it, then a faint hex
// lattice and rim lit round each blow, a torpedo's spreading in a ring over the bubble, as in the films. `up`
// brings a raised shield's faint shimmer; `fail` sets it flickering as it gives way.

uniform vec4 hits[6];         // xyz: where (the bubble's own unit sphere), w: life, 1 at the blow falling to 0
uniform float spread[6];      // 0: a local patch (a beam); 1: a ring running round the bubble (a torpedo)
uniform float up = 0.0;
uniform float fail = 0.0;
uniform vec4 tint : source_color = vec4(0.45, 0.72, 1.0, 1.0);
uniform float power = 1.0;

varying vec3 dir;

void vertex() {
	dir = normalize(VERTEX);
}

float hexd(vec2 p) {
	p = abs(p);
	return max(dot(p, normalize(vec2(1.0, 1.7320508))), p.x);
}

void fragment() {
	vec3 d = normalize(dir);
	float lit = 0.0;
	for (int i = 0; i < 6; i++) {
		float life = hits[i].w;
		if (life <= 0.0) {
			continue;
		}
		float ang = acos(clamp(dot(d, normalize(hits[i].xyz)), -1.0, 1.0));
		float spot = exp(-ang * ang * 7.0) * life * 1.6;
		float ring = spread[i] * exp(-pow((ang - (1.0 - life) * 2.2) * 5.0, 2.0)) * life * life * 0.45;
		lit += spot + ring;
	}
	float fres = pow(1.0 - abs(dot(NORMAL, VIEW)), 2.5);
	vec2 uv = vec2(atan(d.z, d.x) * 3.0, d.y * 5.0);
	vec2 h = uv * 3.2;
	vec2 gv = mod(h, vec2(1.0, 1.7320508)) - vec2(0.5, 0.8660254);
	vec2 gv2 = mod(h - vec2(0.5, 0.8660254), vec2(1.0, 1.7320508)) - vec2(0.5, 0.8660254);
	vec2 g = dot(gv, gv) < dot(gv2, gv2) ? gv : gv2;
	float lattice = smoothstep(0.38, 0.47, hexd(g));
	float shimmer = up * (0.05 + 0.08 * fres) * (0.8 + 0.2 * sin(TIME * 3.0 + d.y * 6.0));
	float flick = fail > 0.0 ? step(0.5, fract(TIME * 9.0 + d.x)) * fail : 0.0;
	float v = lit * (0.25 + 0.45 * lattice + fres * 0.9) + shimmer + flick * (0.3 + 0.7 * fres) * 0.6;
	vec3 c = tint.rgb * v * power;
	ALBEDO = c;
	ALPHA = clamp(v, 0.0, 1.0);
}
