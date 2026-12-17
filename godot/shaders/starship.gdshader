shader_type spatial;
// The warp scenes' Enterprise (world/starship_model.gd): her baked paint, lit by the scene, with her own lights
// on top: windows, deflector, impulse and navigation lights at light_level, the warp drive's grilles and bussard
// caps at warp_level, which rises as the engines work harder.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D light_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D warp_tex : source_color, filter_linear_mipmap_anisotropic;
uniform float light_level = 1.8;
uniform float warp_level = 3.0;

void fragment() {
	ALBEDO = texture(albedo_tex, UV).rgb;
	METALLIC = 0.35;
	ROUGHNESS = 0.45;
	SPECULAR = 0.5;
	EMISSION = texture(light_tex, UV).rgb * light_level + texture(warp_tex, UV).rgb * warp_level;
}
