shader_type spatial;
render_mode cull_disabled;
// The Borg cube (title/cube_fight.gd): a unit box covered at every scale in plating, conduits and machinery, dark
// grey-green, pricked with the hive's green lights, some of them pulsing. `dark` puts its lights out as it dies
// (`stutter` flickers them first); it breaks up as the starships do, kept to one side of up to two planes, glowing
// where it is torn open by `burn`.

uniform float dark = 0.0;
uniform float stutter = 0.0;
uniform vec3 hive : source_color = vec3(0.36, 1.0, 0.48);
uniform vec4 cut_a = vec4(1.0, 0.0, 0.0, 0.0);
uniform vec4 cut_b = vec4(0.0, 0.0, 1.0, 0.0);
uniform float keep_a = 0.0;
uniform float keep_b = 0.0;
uniform float burn = 0.0;

varying vec3 local;
varying vec3 facing;

void vertex() {
	local = VERTEX;
	facing = NORMAL;
}

float hash(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

void fragment() {
	float torn = 99.0;
	if (keep_a != 0.0) {
		float s = dot(local, cut_a.xyz) - cut_a.w + 0.03 * sin(local.x * 31.0 + local.y * 17.0);
		if (s * keep_a < 0.0) {
			discard;
		}
		torn = min(torn, abs(s));
	}
	if (keep_b != 0.0) {
		float s = dot(local, cut_b.xyz) - cut_b.w + 0.03 * sin(local.z * 29.0 + local.x * 13.0);
		if (s * keep_b < 0.0) {
			discard;
		}
		torn = min(torn, abs(s));
	}
	vec3 hot = vec3(1.0, 0.5, 0.18) * burn;
	vec3 an = abs(facing);
	vec2 f;
	float face;
	if (an.x > an.y && an.x > an.z) {
		f = local.zy;
		face = sign(facing.x) * 1.0;
	} else if (an.y > an.z) {
		f = local.xz;
		face = sign(facing.y) * 2.0;
	} else {
		f = local.xy;
		face = sign(facing.z) * 3.0;
	}
	f += 0.5;
	float tone = 0.0;
	float lines = 1.0;
	float lights = 0.0;
	float rough = 0.0;
	float scales[4] = float[](5.0, 13.0, 37.0, 101.0);
	for (int i = 0; i < 4; i++) {
		float s = scales[i];
		vec2 c = floor(f * s);
		vec2 q = fract(f * s);
		float h = hash(c + vec2(face * 17.0, float(i) * 71.0));
		float edge = min(min(q.x, 1.0 - q.x), min(q.y, 1.0 - q.y));
		float w = i == 0 ? 0.035 : 0.06;
		if (h > 0.35) {
			tone += (h - 0.6) * (0.5 - float(i) * 0.08);
			lines *= mix(0.45, 1.0, smoothstep(0.0, w, edge));
		}
		rough += h * 0.1;
		if (i >= 2) {
			float odds = i == 2 ? 0.955 : 0.985;
			if (h > odds) {
				float pulse = 0.6 + 0.4 * sin(TIME * (1.0 + h * 3.0) + h * 40.0);
				lights += smoothstep(0.42, 0.1, length(q - 0.5)) * pulse * (i == 2 ? 1.0 : 1.6);
			}
		}
	}
	// the conduits: a few long lines of green light along each face
	vec2 lane = fract(f * 5.0);
	float conduit = step(0.93, hash(floor(f.yx * vec2(5.0, 1.0)) + face)) * smoothstep(0.03, 0.0, abs(lane.x - 0.5));
	vec3 metal = vec3(0.17, 0.19, 0.18) * clamp(0.75 + tone, 0.25, 1.5) * lines;
	ALBEDO = metal;
	METALLIC = 0.65;
	ROUGHNESS = clamp(0.45 + rough, 0.3, 0.85);
	float flicker = stutter > 0.0 ? step(stutter * 0.9, fract(sin(floor(TIME * 14.0) * 12.9898) * 43758.5)) : 1.0;
	float on = (1.0 - dark) * flicker;
	EMISSION = hive * (lights * 2.2 + conduit * 0.9) * on + hot * 4.0 * exp(-torn * 40.0);
	if (!FRONT_FACING) {          // inside it, seen where it is torn open
		ALBEDO = vec3(0.015);
		EMISSION = hot * (3.0 * exp(-torn * 25.0) + 0.06) + hive * 0.05 * (1.0 - dark);
	}
}
