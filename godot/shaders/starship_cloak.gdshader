shader_type spatial;
render_mode depth_draw_always, cull_back;
// A starship behind her cloak (world/starship_model.gd while `cloak` is above 0): the stars behind her bend
// through a rippling outline, and as the cloak falls a shimmering front runs over her from bow to stern, leaving
// her solid behind it. cloak 1: gone but for the faintest bending of the light; 0: wholly there.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D light_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D warp_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D screen : hint_screen_texture, filter_linear;
uniform float light_level = 1.8;
uniform float warp_level = 3.0;
uniform float dark = 0.0;
uniform float cloak = 1.0;
uniform vec3 shimmer : source_color = vec3(0.55, 0.85, 1.0);

varying vec3 local;

void vertex() {
	local = VERTEX;
}

float hash(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float noise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

void fragment() {
	// the front: from the bow (−z) aft, wavering, so she comes out of the cloak as if through water
	float along = clamp((local.z + 7.0) / 14.0, 0.0, 1.0);
	float waver = noise(local * 1.3 + vec3(0.0, TIME * 1.6, 0.0)) * 0.35;
	float front = (1.0 - cloak) * 1.5 - 0.25;
	float solid = smoothstep(0.0, 0.12, front - along - waver + 0.17);
	float edge = exp(-pow((front - along - waver + 0.1) * 9.0, 2.0)) * step(0.001, 1.0 - cloak) * step(0.001, cloak);
	// the stars behind her, bent through her outline
	float ripple = sin(TIME * 7.0 + local.z * 2.3 + local.x * 1.7) * 0.5 + noise(local * 2.0 + TIME) - 0.5;
	vec2 bend = NORMAL.xy * (0.012 + 0.02 * edge) * (0.4 + ripple);
	vec3 behind = textureLod(screen, SCREEN_UV + bend, 0.0).rgb;
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	vec3 hull = texture(albedo_tex, UV).rgb * (1.0 - 0.55 * dark);
	ALBEDO = hull * solid;
	METALLIC = 0.35;
	ROUGHNESS = 0.45;
	SPECULAR = 0.5 * solid;
	vec3 own = (texture(light_tex, UV).rgb * light_level + texture(warp_tex, UV).rgb * warp_level) * (1.0 - dark);
	EMISSION = own * solid + behind * (1.0 - solid) + shimmer * (edge * 2.6 + rim * 0.25 * (1.0 - solid) * (1.0 - cloak * 0.6));
	ALPHA = 1.0;
}
