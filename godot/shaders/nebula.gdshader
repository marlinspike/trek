shader_type canvas_item;
// Deep space behind the map, as seen from our own ship. The stars are far beyond the battle: they never slide
// as the map pans or follows a ship. They turn as we turn (`turn`, our course, eased), drift back past us with
// our speed (`travel`, hardly at all at low warp) and stretch into streaks behind us at high warp (`streak`).
// After a run at high warp the sky is somewhere else: `sky_b` is the new sky, faded in by `fade` under the
// streaks, `sky_a` the one we left. `drift` is the nebula's own slow clock, stopped while the battle pauses.
uniform vec2 cam = vec2(0.0);     // the map's centre, world units (unused: kept for older screens' values)
uniform vec2 res = vec2(1600.0, 900.0);
uniform float drift = 0.0;
uniform float glow = 0.35;         // how much colour the nebula has; kept low so ships and words stand out
uniform float turn = 0.0;          // our course, radians: the sky is drawn turned so that ahead is up
uniform float travel = 0.0;        // how far the nearest stars have gone back past us, screen heights
uniform float streak = 0.0;        // the nearest stars' tails, screen heights
uniform float sky_a = 0.0;         // the sky we are in, and the one that fades in after a warp run
uniform float sky_b = 0.0;
uniform float fade = 0.0;          // 0: sky_a alone, 1: sky_b alone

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
// A star per lit cell, drawn as a short line from where it is to where it was (`tail`, cells): a point when
// the tail is nil. The two cells it may reach into are looked at as well, so a tail crosses cell edges.
vec3 star_in(vec2 g, vec2 id, float density, vec2 tail, float sky) {
	id += sky * 113.0;
	g += sky * 113.0;
	float h = hash(id);
	if (h > density) return vec3(0.0);
	vec2 off = vec2(hash(id + 3.1), hash(id + 7.7)) - 0.5;
	vec2 c = id + 0.5 + off * 0.7;
	vec2 pa = g - c;
	float len2 = dot(tail, tail);
	float t = len2 > 1e-6 ? clamp(dot(pa, tail) / len2, 0.0, 1.0) : 0.0;
	float d = length(pa - tail * t);
	float core = smoothstep(0.06, 0.0, d) + 0.2 * smoothstep(0.2, 0.0, d);
	core *= mix(1.0, 0.35, t) / (1.0 + 1.5 * sqrt(len2));   // brightest at the head, the light spread along it
	vec3 tint = mix(vec3(0.75, 0.85, 1.0), vec3(1.0, 0.88, 0.75), hash(id + 1.3));
	return tint * core * (0.5 + 0.9 * hash(id + 5.0));
}
vec3 stars(vec2 uv, float scale, float density, vec2 tail_uv, float sky) {
	vec2 g = uv * scale; vec2 id = floor(g);
	vec2 tail = tail_uv * scale;
	vec2 back = -sign(tail);           // the heads of tails that reach this cell sit on the far side of it
	vec3 col = star_in(g, id, density, tail, sky);
	if (dot(tail, tail) > 1e-6) {
		col = max(col, star_in(g, id + vec2(back.x, 0.0), density, tail, sky));
		col = max(col, star_in(g, id + vec2(0.0, back.y), density, tail, sky));
		col = max(col, star_in(g, id + back, density, tail, sky));
	}
	return col;
}
vec3 sky_at(vec2 q, float sky) {
	vec2 p = q * 0.9 + vec2(sky * 7.3, sky * 3.1 - travel * 0.05);   // the gas, further off than any star
	float n = fbm(p * 3.0 + vec2(drift * 0.004, -drift * 0.003));
	float m = fbm(p * 5.0 + n * 1.6 + vec2(-drift * 0.003, drift * 0.002));
	float dust = smoothstep(0.42, 0.8, m) * (0.35 + 0.65 * smoothstep(0.3, 0.7, n));
	vec3 neb = mix(vec3(0.05, 0.11, 0.2), vec3(0.17, 0.06, 0.19), smoothstep(0.3, 0.8, fbm(p * 2.0 + 4.0)));
	vec3 col = (neb * dust + neb * n * 0.12) * glow;
	vec2 tail = vec2(0.0, -streak);                       // ahead is up in q: where a star was is above it
	vec2 back = vec2(0.0, -travel);
	col += stars(q + back * 0.17, 90.0, 0.08, tail * 0.17, sky) * 0.4;   // far, middle and near layers
	col += stars(q + back * 0.42, 45.0, 0.05, tail * 0.42, sky) * 0.6;
	col += stars(q + back, 22.0, 0.03, tail, sky) * 0.85;
	return col;
}
void fragment() {
	vec2 uv = (UV - 0.5) * res / res.y;
	float c = cos(turn); float s = sin(turn);
	vec2 q = vec2(uv.x * c + uv.y * s, -uv.x * s + uv.y * c);   // our course points up in q
	vec3 col = vec3(9.0, 16.0, 31.0) / 255.0;
	if (fade < 0.999) col += sky_at(q, sky_a) * (1.0 - fade);
	if (fade > 0.001) col += sky_at(q, sky_b) * fade;
	COLOR = vec4(pow(col, vec3(2.2)), 1.0);    // designed in sRGB; the 2D canvas is linear (HDR)
}
