shader_type spatial;
// Wreckage from a blast (title/title_fx.gd): dark plating, glowing hot as it is thrown out and cooling as it flies.

void fragment() {
	ALBEDO = vec3(0.13, 0.13, 0.14);
	METALLIC = 0.5;
	ROUGHNESS = 0.6;
	EMISSION = COLOR.rgb * COLOR.a * 5.0;
}
