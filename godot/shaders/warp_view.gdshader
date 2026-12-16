shader_type canvas_item;
// The view ahead from the bridge as we go to warp or drop out of it: stars spread out from the point we are
// heading for, lengthening into streaks with `speed` (0: stars drifting by, 1: full warp), with a `flash` at
// the moment of the jump. `travel` is how far we have come (the script advances it); `res` the size in pixels.
uniform vec2 res = vec2(1600.0, 900.0);
uniform float travel = 0.0;
uniform float speed = 0.0;
uniform float flash = 0.0;
uniform vec3 tint = vec3(0.78, 0.86, 1.0);

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

void fragment() {
	vec2 uv = (UV - 0.5) * res / res.y;
	float r = length(uv);
	float a = atan(uv.y, uv.x) / 6.2831853 + 0.5;
	vec3 col = vec3(0.0015, 0.0025, 0.005);   // linear light: deep space, nearly black
	for (int layer = 0; layer < 4; layer++) {
		float sectors = 90.0 + float(layer) * 37.0;
		float s = a * sectors + float(layer) * 0.37;
		float id = floor(s);
		for (int k = 0; k < 2; k++) {
			float sid = id + float(k) - 0.5 + step(0.5, fract(s)) ;     // this sector and its nearer neighbour
			vec2 key = vec2(sid, float(layer));
			float lit = step(0.45, hash(key + 9.1));
			float z = fract(hash(key) - travel * (0.45 + 0.35 * hash(key + 2.7)));   // depth: 1 far, 0 at us
			z = max(z, 0.02);
			float head = 0.045 / z;
			float tail = 0.045 / (z + 0.02 + speed * 0.55 * z);            // the streak reaches back toward the centre
			float centre = (sid + 0.5 + (hash(key + 4.4) - 0.5) * 0.6) / sectors;
			float da = abs(fract(a - centre + 0.5) - 0.5) * 6.2831853 * r;   // sideways distance, in screen heights
			float width = 0.0012 + 0.0016 * (1.0 - z);
			float along = smoothstep(tail - 0.004, tail, r) * (1.0 - smoothstep(head, head + 0.004, r));
			float b = lit * along * smoothstep(width * 2.0, 0.0, da) * (1.0 - z) * (1.0 - z);
			b *= mix(1.0, 0.7, speed) * (r > tail ? mix(0.35, 1.0, (r - tail) / max(1e-4, head - tail)) : 1.0);
			col += tint * b * (1.4 + speed * 1.8);
		}
	}
	col += vec3(0.75, 0.85, 1.0) * flash * (0.01 + 1.4 * exp(-r * 10.0));   // the jump: a burst of white from ahead
	col += vec3(0.12, 0.22, 0.5) * speed * 0.06 * exp(-r * 4.0);             // and the glow of warp around it
	COLOR = vec4(col, 1.0);
}
