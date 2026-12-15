shader_type canvas_item;
render_mode blend_add;
// A shield bubble lit where it is struck: a faint hex lattice in a soft rim, brightest at the bearing of the hit.
// A phaser lights a patch; a torpedo's energy flashes there and ripples round the whole bubble, as in the films.
uniform float hit_angle = 0.0;    // radians on screen, 0 = up, clockwise
uniform float strength = 1.0;     // 0..1: how much shield is left (low shields burn redder)
uniform float life = 1.0;         // 1 at the hit, falling to 0
uniform float collapsed = 0.0;    // 1: the shield gave way
uniform float spread = 0.0;       // 0: a local patch; 1: a ripple round the bubble
uniform float power = 1.0;        // how bright, already held under the glow cap by the screen
uniform vec4 tint : source_color = vec4(0.4, 0.7, 1.0, 1.0);

float hexd(vec2 p) {
	p = abs(p);
	return max(dot(p, normalize(vec2(1.0, 1.7320508))), p.x);
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float r = length(q);
	if (r > 1.0) discard;
	float a = atan(q.x, -q.y);
	float da = abs(mod(a - hit_angle + PI, TAU) - PI);
	float spot = exp(-da * da * 3.0) * life;
	float front = spread * exp(-pow((da - (1.0 - life) * PI) * 2.2, 2.0)) * life * 0.7;
	float rim = smoothstep(0.74, 0.97, r) * (1.0 - smoothstep(0.97, 1.0, r));
	vec2 h = q * 9.0;
	vec2 gv = mod(h, vec2(1.0, 1.7320508)) - vec2(0.5, 0.8660254);
	vec2 gv2 = mod(h - vec2(0.5, 0.8660254), vec2(1.0, 1.7320508)) - vec2(0.5, 0.8660254);
	vec2 g = dot(gv, gv) < dot(gv2, gv2) ? gv : gv2;
	float lattice = smoothstep(0.40, 0.48, hexd(g)) * smoothstep(0.4, 1.0, r);
	float ripple = 0.55 + 0.45 * sin(r * 26.0 - (1.0 - life) * 14.0);
	float flick = collapsed > 0.5 ? 0.55 + 0.45 * sin(TIME * 40.0) : 1.0;
	float v = (spot + front) * (rim * 1.2 + lattice * 0.6 * ripple) * flick;
	vec3 c = mix(vec3(1.0, 0.42, 0.3), tint.rgb, strength);
	COLOR = vec4(c * min(v, 1.0) * power, min(v, 1.0));
}
