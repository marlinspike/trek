shader_type canvas_item;
// The title lettering (scenes/title.gd): the baked gold art (assets/title.png), revealed as the screen opens and now
// and then swept by a slow sheen of light across the metal.

uniform float sheen = -1.0;       // where the sheen is across the letters, 0..1 (below 0: none)
uniform float reveal = 1.0;

void fragment() {
	vec4 c = texture(TEXTURE, UV);
	float metal = smoothstep(0.35, 0.65, max(c.r, c.g)) * c.a;
	float band = exp(-pow((UV.x - sheen + (UV.y - 0.5) * 0.3) * 12.0, 2.0)) * step(0.0, sheen);
	c.rgb += vec3(1.0, 0.93, 0.72) * band * metal * 0.6;
	c.a *= reveal;
	COLOR = c;
}
