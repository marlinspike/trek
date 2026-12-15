shader_type canvas_item;
// Deep space behind the map: dim nebula and three layers of stars drifting with the map. `calm` slows the
// nebula's drift to a stop when the battle pauses; `drift` is its own clock, advanced by the screen.
uniform vec2 cam = vec2(0.0);     // the map's centre, world units
uniform vec2 res = vec2(1600.0, 900.0);
uniform float drift = 0.0;
uniform float glow = 0.35;         // how much colour the nebula has; kept low so ships and words stand out

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) {
	float v = 0.0; float a = 0.5;
	for (int i = 0; i < 5; i++) { v += a * noise(p); p = p * 2.03 + vec2(1.7, 9.2); a *= 0.5; }
	return v;
}
vec3 stars(vec2 uv, float scale, float density) {
	vec2 g = uv * scale; vec2 id = floor(g); vec2 f = fract(g) - 0.5;
	float h = hash(id);
	if (h > density) return vec3(0.0);
	vec2 off = vec2(hash(id + 3.1), hash(id + 7.7)) - 0.5;
	float d = length(f - off * 0.7);
	float core = smoothstep(0.06, 0.0, d) + 0.2 * smoothstep(0.2, 0.0, d);
	vec3 tint = mix(vec3(0.75, 0.85, 1.0), vec3(1.0, 0.88, 0.75), hash(id + 1.3));
	return tint * core * (0.5 + 0.9 * hash(id + 5.0));
}
void fragment() {
	vec2 uv = (UV - 0.5) * res / res.y;
	vec2 p = uv * 0.9 + cam * 0.00003;
	float n = fbm(p * 3.0 + vec2(drift * 0.004, -drift * 0.003));
	float m = fbm(p * 5.0 + n * 1.6 + vec2(-drift * 0.003, drift * 0.002));
	float dust = smoothstep(0.42, 0.8, m) * (0.35 + 0.65 * smoothstep(0.3, 0.7, n));
	vec3 deep = vec3(9.0, 16.0, 31.0) / 255.0;
	vec3 neb = mix(vec3(0.05, 0.11, 0.2), vec3(0.17, 0.06, 0.19), smoothstep(0.3, 0.8, fbm(p * 2.0 + 4.0)));
	vec3 col = deep + (neb * dust + neb * n * 0.12) * glow;
	col += stars(uv + cam * 0.000010, 90.0, 0.08) * 0.4;
	col += stars(uv + cam * 0.000025, 45.0, 0.05) * 0.6;
	col += stars(uv + cam * 0.000060, 22.0, 0.03) * 0.85;
	COLOR = vec4(pow(col, vec3(2.2)), 1.0);    // designed in sRGB; the 2D canvas is linear (HDR)
}
