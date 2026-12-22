shader_type spatial;
render_mode cull_disabled;
// A starship's baked paint (world/starship_model.gd), lit by the scene, with her own lights on top: windows,
// deflector, impulse and navigation lights at light_level, the warp drive's grilles and bussard caps at warp_level,
// which rises as the engines work harder. `dark` puts her own lights out and chars the hull, as a dying ship's.
// A ship breaking up is drawn as pieces of her: each keeps one side of up to two planes through her (`cut_a`,
// `cut_b`: the plane's normal and offset in her own space; `keep_a`, `keep_b` ±1 for the side kept, 0 for no cut),
// glowing where she is torn open by `burn`. While she cloaks or decloaks she draws with starship_cloak.gdshader.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D light_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D warp_tex : source_color, filter_linear_mipmap_anisotropic;
uniform float light_level = 1.8;
uniform float warp_level = 3.0;
uniform float dark = 0.0;
uniform vec4 cut_a = vec4(1.0, 0.0, 0.0, 0.0);
uniform vec4 cut_b = vec4(0.0, 0.0, 1.0, 0.0);
uniform float keep_a = 0.0;
uniform float keep_b = 0.0;
uniform float burn = 0.0;

varying vec3 local;

void vertex() {
	local = VERTEX;
}

void fragment() {
	float torn = 99.0;
	if (keep_a != 0.0) {
		float s = dot(local, cut_a.xyz) - cut_a.w;
		s += 0.25 * sin(local.x * 7.0 + local.z * 5.0) * sin(local.y * 9.0 + local.z * 3.0);
		if (s * keep_a < 0.0) {
			discard;
		}
		torn = min(torn, abs(s));
	}
	if (keep_b != 0.0) {
		float s = dot(local, cut_b.xyz) - cut_b.w;
		s += 0.25 * sin(local.z * 6.0 + local.y * 4.0) * sin(local.x * 8.0);
		if (s * keep_b < 0.0) {
			discard;
		}
		torn = min(torn, abs(s));
	}
	vec3 hot = vec3(1.0, 0.42, 0.12) * burn;
	METALLIC = 0.35;
	ROUGHNESS = 0.45;
	SPECULAR = 0.5;
	if (FRONT_FACING) {
		ALBEDO = texture(albedo_tex, UV).rgb * (1.0 - 0.55 * dark);
		EMISSION = (texture(light_tex, UV).rgb * light_level + texture(warp_tex, UV).rgb * warp_level) * (1.0 - dark);
		EMISSION += hot * 4.0 * exp(-torn * 6.0);
	} else {                      // inside her, seen where she is torn open
		ALBEDO = vec3(0.02);
		EMISSION = hot * (2.5 * exp(-torn * 3.0) + 0.08);
	}
}
