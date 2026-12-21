shader_type sky;
// The title screen's sky: the menu's deep navy (theme.BG) with faint drifts of blue and violet gas and two depths
// of stars, a few of them twinkling. `turn` slowly turns it, as the Pygame menu drifts through its stars.

uniform float turn = 0.0;
uniform vec3 deep : source_color = vec3(0.035, 0.063, 0.122);

float hash(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float noise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

float fbm(vec3 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 5; i++) {
		v += a * noise(p);
		p = p * 2.03 + vec3(1.7, 9.2, 3.1);
		a *= 0.5;
	}
	return v;
}

float stars(vec3 d, float cells, float odds, float size) {
	vec3 p = d * cells;
	vec3 c = floor(p);
	float h = hash(c);
	if (h > odds) {
		return 0.0;
	}
	vec3 at = c + 0.5 + (vec3(hash(c + 1.3), hash(c + 2.7), hash(c + 5.1)) - 0.5) * 0.7;
	float r = length(p - at);
	return smoothstep(size, 0.0, r) * (0.35 + 0.65 * hash(c + 9.0));
}

void sky() {
	float c = cos(turn);
	float s = sin(turn);
	vec3 d = vec3(EYEDIR.x * c - EYEDIR.z * s, EYEDIR.y, EYEDIR.x * s + EYEDIR.z * c);
	float gas = fbm(d * 2.2 + vec3(0.0, 4.0, 0.0));
	float wisp = fbm(d * 5.0 + vec3(gas * 2.0));
	vec3 col = deep * (0.75 + 0.5 * gas);
	col += vec3(0.05, 0.08, 0.2) * smoothstep(0.45, 0.85, gas) * 0.55;
	col += vec3(0.11, 0.06, 0.18) * smoothstep(0.55, 0.9, wisp) * smoothstep(0.4, 0.7, gas) * 0.5;
	float twinkle = 0.75 + 0.25 * sin(TIME * 2.3 + hash(floor(d * 260.0)) * 40.0);
	float far = stars(d, 260.0, 0.06, 0.16) * 0.55;
	float near = stars(d, 90.0, 0.03, 0.12) * 1.3 * twinkle;
	vec3 tint = mix(vec3(0.8, 0.87, 1.0), vec3(1.0, 0.9, 0.78), hash(floor(d * 90.0) + 3.0));
	COLOR = col + tint * (far + near);
}
