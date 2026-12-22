// The alien pilot's static premium head skin (art #196): one material for the whole head, Meshy's own sculpt with
// its painted eyes. The albedo (sRGB) holds the 2D's teal and mint; mask_tex (linear) holds R the skin tint mask
// (1 skin, 0 the eyes), G the roughness (wet eyes, softer lips, matte gills), B the subsurface and sheen weight.
// The colour slots (2026-10-23; tools/blender/alien_tint_mask.py): accent_tex (`<head>_accent.png`, linear RGB)
// holds R the lips, G the details (the chameleon's crest stripes, the axolotl's freckles and its gills'
// root-to-tip gradient), B the pale front; gill_tex (`<head>_gill.png`, linear, grey; v3: out of the accent's
// alpha) the whole gills (stalk and fringe). Both are data: lossless, no sRGB, no alpha (docs/godot.md).
// Every skin texel is recoloured from base_skin (the skin's own median, CS6b) to skin_color; the front from
// front_base to front_color (a tinted cream, set_colours' front mode); the details from detail_base to detail_color where
// detail_on (off: they follow the skin), the gills (gill_base to gill_color) with them by gill_mode (0 the skin, 1 the
// gradient: skin at the root to the details at the tips, 2 the whole gill); the lips from lip_base to lip_color.
// CS6 (2026-10-23): the recolour carries each texel's offset from its region's base (the region's median) onto the
// target in OKLab (shift): the base texel becomes the pick, the region's median within the albedo table's dE of it,
// and the paint's lighter and darker texels stay lighter and darker round it (CS6b: relative on a darker pick); on
// the raw albedo texel (linear), gated by the skin mask (the eyes keep their paint): the same maths as tools/web/alien_colour/colour.js's GLSL and alien_colour_geom.py's texel. Every
// target at its base is the identity. alien_static.gd builds this material from the imported glTF material and
// works out the targets from the player's picks (set_colours: the picks as picked, no guard rails since CS6).
//
// The "alive" levers (static_v2, 2026-10-22), each off at its default. The defaults are NOT the #288 material: static_v3
// dropped sss_mode_skin from the render mode, so the #288 heads are shown with alien_static_288.gdshader, the merged
// #288 shader kept byte for byte (static_v5):
// detail_tex (linear, baked from the dense original) holds R the cavity (1 open, 0 deep crease), G the thinness
// (1 thin: gills, crest, lips), B the flush region (lips, lids), A the eyes' limbal ring.
// - transmission: light through the thin parts (BACKLIGHT) in a saturated scatter colour;
// - micro: a fine procedural grain in object space (a bump from 3D value noise), faded with distance and pixel size,
//   and a roughness breakup from the same noise;
// - cavity, flush: the creases deeper and more saturated (never grey), the lips and lids a little flushed;
// - fuzz: a soft, lighter and more saturated sheen at grazing angles;
// - eye_coat: a wet clear coat on the eyes over a softer iris, the limbal ring darker.
// static_v3: the alive read is baked into the albedo; plain_tex (the albedo without it) and alive_mix scale it for the
// review grids (1 = the GLB's albedo as baked; above 1 extrapolates). The shader's cavity, flush and micro grain stay
// off in the pick (baked now; the grain read as orange peel).
// lively (2026-10-23): the gaze. gaze_on 0 (the default) leaves the merged look untouched. gaze_on 1 draws the eyes
// from sclera_tex (the albedo with the painted irises filled from the sclera around them, alien_lively_build.py) and
// a procedural iris on the build's fitted eye sphere: per eye (left = +X) its centre and gaze in this mesh's own
// space (alien_lively.gd moves both with the head bone), the iris and pupil caps' angles, the iris's radial colour
// profile (8 medians of the painted iris, pupil edge to limbus), the pupil's colour, a limbal ring and a painted
// catch light (catch_light 0: none, as the painted eyes have none).
// debug_mode: 1 grey with the normal map, 2 grey geometry only, 3 the albedo alone (emitted), 4 and 5 the colour
// slots' regions as flat codes and inverted (CS6's lit measurement), 6 the recoloured albedo alone (emitted; B4),
// 7 the eye mask's share alone (1 - mask R, emitted: where the gaze draws the sclera and iris; A3), 8 the rim rule
// (A3c, emitted: R the fragment's distance off the eye sphere over rim_band, G the eye share it gives, B the mask's),
// 9 the mask's G (roughness) alone, 10 the detail map's A (the limbal weight) alone, 11 the normal map's tilt (A3c's
// ring isolation; all emitted).
// A3c (the eye rim, 2026-10-24): the mask's edge follows the triangles and its texels (a texel staircase and a one-texel
// bleed each way along the rim), so with gaze_on the eye's share is decided per fragment from the geometry instead:
// within rim_band of the posed eyeball sphere (eye_sphere_l/r: centre and radius in this mesh's space,
// alien_lively.gd; radius 0: the mask alone, as before), a fragment off the sphere by less than rim_tol eye radii is
// the eyeball's, else the lid's, feathered over one pixel (fwidth); a fragment the mask misreads samples every map
// rim_pull texels further onto its own side (along the UV gradient of the angle from the eye's posed axis, eye_axis_l/r)
// so the lid keeps its own colour and shading and the sclera its own.
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;  // static_v3: no sss_mode_skin (its red profile browned the teal creases)

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mask_tex : hint_default_white, filter_linear_mipmap, repeat_disable;
uniform sampler2D detail_tex : hint_default_white, filter_linear_mipmap, repeat_disable;
uniform sampler2D plain_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float alive_mix : hint_range(0.0, 2.0) = 1.0;
uniform vec3 base_skin : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 skin_color : source_color = vec3(0.39, 0.77, 0.76);
// art #450: how strongly the texels lighter than the skin's base (the pale face, the light bands) stand out of the
// look's own darker skin: their lightness offset times this (1: shift as it was; alien_static.gd sets it only while no
// skin colour is picked, so a player's colour and the maths' mirrors are unchanged)
uniform float light_gain : hint_range(0.0, 3.0) = 1.0;
// with it: the pale texels' lean from grey to mint, OKLab a and b per unit of their lightness over the skin
uniform float light_knee : hint_range(0.0, 10.0) = 0.0;  // the bands lifted more than the already pale face
uniform float light_mint : hint_range(0.0, 0.5) = 0.0;
uniform sampler2D accent_tex : hint_default_black, filter_linear_mipmap, repeat_disable;
uniform sampler2D gill_tex : hint_default_black, filter_linear_mipmap, repeat_disable;
uniform vec3 lip_base : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 lip_color : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 detail_base : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 detail_color : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 gill_base : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 gill_color : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 front_base : source_color = vec3(0.39, 0.77, 0.76);
uniform vec3 front_color : source_color = vec3(0.39, 0.77, 0.76);
uniform float detail_on : hint_range(0.0, 1.0) = 1.0;
uniform float gill_mode : hint_range(0.0, 2.0) = 1.0;
uniform float normal_strength : hint_range(0.0, 2.0) = 1.0;
// AL6 (lively): the normal map's strength on the eye texels while gaze_on (lively.json controller.sclera_normal_map;
// 1 the merged look; 0 tried on the chameleon, eyes_pit_v6: its facets under the upper lids stayed)
uniform float sclera_normal_map : hint_range(0.0, 1.0) = 1.0;
uniform float specular_level : hint_range(0.0, 1.0) = 0.45;
uniform float sss : hint_range(0.0, 1.0) = 0.25;
uniform float sheen : hint_range(0.0, 1.0) = 0.2;
uniform float sheen_tint : hint_range(0.0, 1.0) = 0.6;
uniform float transmission : hint_range(0.0, 2.0) = 0.0;
uniform float scatter_from_skin : hint_range(0.0, 1.0) = 1.0;
uniform vec3 scatter_color : source_color = vec3(1.0, 0.5, 0.4);
uniform float micro_strength : hint_range(0.0, 1.0) = 0.0;
uniform float micro_scale = 140.0;
uniform float micro_fade = 2.5;
uniform float rough_breakup : hint_range(0.0, 0.3) = 0.0;
uniform float cavity : hint_range(0.0, 1.0) = 0.0;
uniform float cavity_warm : hint_range(-0.2, 0.2) = 0.0;
uniform float flush : hint_range(0.0, 1.0) = 0.0;
uniform float fuzz : hint_range(0.0, 1.0) = 0.0;
uniform float fuzz_power = 3.0;
uniform float eye_coat : hint_range(0.0, 1.0) = 0.0;
uniform float eye_coat_rough : hint_range(0.0, 1.0) = 0.03;
uniform float eye_under_rough : hint_range(0.0, 1.0) = 0.3;
uniform float limbal : hint_range(0.0, 1.0) = 0.0;
// art #450: the fold between the eyeball and the lids. The mesh's normals there point away from the surface (smoothed
// over from the ball) and the paint is the eye's, so it caught the light behind the head: brown and white crumbs at the
// eye's outer corner. Where the normal opposes the triangle's own, the triangle's is used and the fold is drawn as the
// skin in shadow, by this much (0, the default: off)
uniform float socket : hint_range(0.0, 1.0) = 0.0;
// how much of a light the skin and the eyes let through to its far side: the soft terminator of a studio's light
uniform float edge_dark : hint_range(0.0, 1.0) = 0.0;  // the skin and the eyes darker toward their outline
uniform float despeck : hint_range(0.0, 1.0) = 0.0;  // the paint's stray dark texels taken from its blur
uniform float eye_smooth : hint_range(0.0, 1.0) = 0.0;  // the eyes without the normal map, the skin without its notches
uniform float eye_warm : hint_range(0.0, 1.0) = 0.0;  // the eyes' paint toward a warm, greyer white and a deeper iris
uniform float skin_rough : hint_range(0.0, 2.0) = 1.0;  // the skin's roughness times this: under 1 a satin sheen
uniform float lids : hint_range(0.0, 1.0) = 0.0;  // the lids (the mask's B under its R) deeper and with a crisper sheen
uniform float under : hint_range(0.0, 1.0) = 0.0;  // the parts that face down in a warm shade: a studio's soft sky
uniform float eye_paint : hint_range(0.0, 1.0) = 0.0;  // the eyes drawn from the mask's B (the iris, 0.8 its middle, over it the glint)
uniform vec3 eye_white : source_color = vec3(0.82, 0.80, 0.77);
uniform vec3 eye_brown : source_color = vec3(0.22, 0.155, 0.13);
uniform float tint_sheen : hint_range(0.0, 1.0) = 0.0;  // the skin's highlights in its own colour, not the light's grey
uniform float soft : hint_range(0.0, 1.0) = 0.0;
uniform float socket_skin : hint_range(0.0, 1.0) = 0.15;  // on the skin: how far apart (cosine) the normals must be
uniform int debug_mode = 0;
uniform float gaze_on : hint_range(0.0, 1.0) = 0.0;
uniform sampler2D sclera_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 eye_centre_l = vec3(0.265, 0.266, 0.355);
uniform vec3 eye_centre_r = vec3(-0.265, 0.266, 0.355);
uniform vec3 gaze_l = vec3(0.0, 0.0, 1.0);
uniform vec3 gaze_r = vec3(0.0, 0.0, 1.0);
uniform float iris_angle = 0.27;
uniform float pupil_angle = 0.19;
uniform vec3 iris_profile[8];
uniform vec3 pupil_colour : source_color = vec3(0.05, 0.03, 0.02);
uniform float limbal_ring : hint_range(0.0, 1.0) = 0.0;
uniform float catch_light : hint_range(0.0, 1.0) = 0.0;
uniform vec2 catch_offset = vec2(-0.35, 0.45);  // the catch light's place in iris radii: (toward -X, up)
uniform float catch_size = 0.16;  // its radius in iris radii
// the bead (AL1, 2026-10-23: the axolotl's all-dark eyes, no iris to move): bead 1 draws sclera_tex (the albedo with
// the painted catch light painted out) and a catch light fixed in the mesh's own frame (to the light) at catch_dir_l/r,
// catch_angle wide, in catch_colour, times catch_light; the bead turns with the head under it
uniform float bead : hint_range(0.0, 1.0) = 0.0;
// AL2: one glint per bead, the drawn one: the bead's own reflections (specular, clear coat) times bead_reflect and
// its roughness at least bead_rough, so the key light leaves a soft sheen, not a second sharp point
uniform float bead_reflect : hint_range(0.0, 1.0) = 0.15;
uniform float bead_rough : hint_range(0.0, 1.0) = 0.55;
uniform vec3 catch_dir_l = vec3(0.0, 0.0, 1.0);
uniform vec3 catch_dir_r = vec3(0.0, 0.0, 1.0);
uniform float catch_angle = 0.1;
uniform vec3 catch_colour : source_color = vec3(1.0);
// AL3: the glint at a head turn. The catch light stays toward the light while the bead turns under it; past the
// bead's open cap (a turned-away eye) it would fall under the lid and the bead go flat and dead. catch_reach_l/r (radians,
// 0: off) is how far from the posed bead front (gaze_l/r, set each frame by the controller) the glint may sit: the
// rest angle between front and catch plus a margin, so at rest nothing changes and at a turn the glint slides to the
// cap's edge nearest the light, where the light would still catch the bead
uniform float catch_reach_l = 0.0;
uniform float catch_reach_r = 0.0;
// A3c: the rim rule (see the head comment)
uniform vec4 eye_sphere_l = vec4(0.0);
uniform vec4 eye_sphere_r = vec4(0.0);
uniform vec3 eye_axis_l = vec3(0.0, 0.0, 1.0);
uniform vec3 eye_axis_r = vec3(0.0, 0.0, 1.0);
// A3c: the painted limbal ring (detail A) under the gaze: 0 (the default) off, as the procedural iris has its own
// (limbal_ring) and the painted one, at the old iris's place, drew the faint rings on the sclera; 1 A3b's look
uniform float gaze_limbal : hint_range(0.0, 1.0) = 0.0;
uniform float rim_tol = 0.006;  // eye radii
uniform float rim_band = 0.08;  // eye radii
uniform float rim_pull = 3.0;  // texels at mip 0 (at least two pixels' footprint)

varying vec3 v_obj;

vec3 rgb2hsv(vec3 c) {
	vec4 k = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
	vec4 p = mix(vec4(c.bg, k.wz), vec4(c.gb, k.xy), step(c.b, c.g));
	vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
	float d = q.x - min(q.w, q.y);
	float e = 1.0e-10;
	return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

vec3 hsv2rgb(vec3 c) {
	vec3 p = abs(fract(c.xxx + vec3(1.0, 2.0 / 3.0, 1.0 / 3.0)) * 6.0 - 3.0);
	return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y);
}

// OKLab from linear sRGB (Ottosson's matrices; alien_colour_geom.py's _lab_lin)
vec3 oklab(vec3 c) {
	vec3 lms = vec3(dot(c, vec3(0.4122214708, 0.5363325363, 0.0514459929)),
		dot(c, vec3(0.2119034982, 0.6806995451, 0.1073969566)),
		dot(c, vec3(0.0883024619, 0.2817188376, 0.6299787005)));
	lms = sign(lms) * pow(abs(lms), vec3(1.0 / 3.0));
	return vec3(dot(lms, vec3(0.2104542553, 0.7936177850, -0.0040720468)),
		dot(lms, vec3(1.9779984951, -2.4285922050, 0.4505937099)),
		dot(lms, vec3(0.0259040371, 0.7827717662, -0.8086757660)));
}

// linear sRGB from OKLab (unclamped)
vec3 oklab_linear(vec3 lab) {
	vec3 lms = vec3(dot(lab, vec3(1.0, 0.3963377774, 0.2158037573)),
		dot(lab, vec3(1.0, -0.1055613458, -0.0638541728)),
		dot(lab, vec3(1.0, -0.0894841775, -1.2914855480)));
	lms = lms * lms * lms;
	return vec3(dot(lms, vec3(4.0767416621, -3.3077115913, 0.2309699292)),
		dot(lms, vec3(-1.2684380046, 2.6097574011, -0.3413193965)),
		dot(lms, vec3(-0.0041960863, -0.7034186147, 1.7076147010)));
}

// one texel x (OKLab) from its region's base b to the target t: its offset from b carried onto t; kr the lightness
// ratio on a darker t (CS6b: the mottling relative), the lightness offset scaled by kr (a lighter texel's also by
// the room toward white), the a/b offset turned by the hue turn and scaled by min(1, C_t / C_b) * kr
// (alien_colour_geom.py's shift)
vec3 shift(vec3 x, vec3 b, vec3 t) {
	float dl = x.x - b.x;
	float kr = min(1.0, t.x / max(b.x, 1.0e-4));
	float kl = dl > 0.0 ? min(kr, (1.0 - t.x) / max(1.0 - b.x, 1.0e-4)) : kr;
	float cb = length(b.yz);
	float ct = length(t.yz);
	vec2 r = vec2(1.0, 0.0);
	if (cb > 1.0e-4 && ct > 1.0e-4) {
		r = vec2(dot(b.yz, t.yz), b.y * t.z - b.z * t.y) / (cb * ct);
	}
	float kc = min(1.0, ct / max(cb, 1.0e-4)) * kr;
	vec2 d = x.yz - b.yz;
	return vec3(t.x + dl * kl, t.yz + vec2(d.x * r.x - d.y * r.y, d.x * r.y + d.y * r.x) * kc);
}

// the colour slots on one linear albedo texel: acc the accent (lips, details, front), gill the whole gills' weight;
// the regions mixed in OKLab (alien_colour_geom.py's texel)
vec3 recolour(vec3 c, vec3 acc, float gill) {
	vec3 x = oklab(c);
	vec3 t = shift(x, oklab(base_skin), oklab(skin_color));
	t = mix(t, shift(x, oklab(front_base), oklab(front_color)), acc.b);
	float dw = gill_mode < 0.5 ? max(acc.g - gill, 0.0) : (gill_mode < 1.5 ? acc.g : max(acc.g, gill));
	vec3 db = oklab(mix(detail_base, gill_base, gill));
	vec3 dt = oklab(mix(detail_color, gill_color, gill));
	t = mix(t, shift(x, db, dt), detail_on * dw);
	t = mix(t, shift(x, oklab(lip_base), oklab(lip_color)), acc.r);
	return clamp(oklab_linear(t), 0.0, 1.0);
}

// art #450: a recoloured texel lighter than the skin, its lightness offset times light_gain
vec3 lift(vec3 c) {
	vec3 x = oklab(c);
	float over = max(x.x - oklab(skin_color).x, 0.0);
	float up = over * light_gain / (1.0 + light_knee * over);
	x += vec3(up - over, up * light_mint * vec2(-0.6, 0.7));
	return clamp(oklab_linear(x), 0.0, 1.0);
}

// hue (turns), saturation gain, value gain
vec3 shade(vec3 c, float dh, float ks, float kv) {
	vec3 h = rgb2hsv(c);
	return hsv2rgb(vec3(fract(h.x + dh), clamp(h.y * ks, 0.0, 1.0), clamp(h.z * kv, 0.0, 1.0)));
}

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

float grain(vec3 p) {
	return vnoise(p) * 0.65 + vnoise(p * 2.31 + vec3(7.1, 3.3, 1.7)) * 0.35;
}

void vertex() {
	v_obj = VERTEX;
}

// The procedural iris over the clean sclera at one eye texel (lively).
vec3 lively_eye(vec3 sclera) {
	// the nearer eye centre (v_obj is the posed position: after a head turn a texel may cross x = 0)
	bool left = distance(v_obj, eye_centre_l) < distance(v_obj, eye_centre_r);
	vec3 dir = normalize(v_obj - (left ? eye_centre_l : eye_centre_r));
	if (bead > 0.5) {
		vec3 cd = left ? catch_dir_l : catch_dir_r;
		vec3 f = normalize(left ? gaze_l : gaze_r);
		float reach = left ? catch_reach_l : catch_reach_r;
		float fa = acos(clamp(dot(f, cd), -1.0, 1.0));
		if (reach > 0.0 && fa > reach) {
			cd = normalize(f * cos(reach) + normalize(cd - f * dot(cd, f)) * sin(reach));
		}
		float ca = acos(clamp(dot(dir, cd), -1.0, 1.0));
		float wa = max(fwidth(ca), 1.0e-4);
		return mix(sclera, catch_colour, catch_light * (1.0 - smoothstep(catch_angle * 0.75 - wa, catch_angle * 1.1 + wa, ca)));
	}
	vec3 g = left ? gaze_l : gaze_r;
	float th = acos(clamp(dot(dir, g), -1.0, 1.0));
	float w = max(fwidth(th), 1.0e-4);
	float t = clamp((th - pupil_angle) / (iris_angle - pupil_angle), 0.0, 1.0) * 7.0;
	int k = min(int(t), 6);
	vec3 iris = mix(iris_profile[k], iris_profile[k + 1], t - float(k));
	iris *= 1.0 - limbal_ring * smoothstep(iris_angle * 0.8, iris_angle, th);
	vec3 c = mix(sclera, iris, 1.0 - smoothstep(iris_angle - w, iris_angle + w, th));
	c = mix(c, pupil_colour, 1.0 - smoothstep(pupil_angle - w, pupil_angle + w, th));
	if (catch_light > 0.0) {
		// the catch light's place: the gaze turned by catch_offset iris radii in the eye's own frame
		vec3 side = normalize(vec3(g.z, 0.0, -g.x));
		vec3 up = cross(g, side);
		vec3 cd = normalize(g + (side * catch_offset.x + up * catch_offset.y) * tan(iris_angle));
		float cth = acos(clamp(dot(dir, cd), -1.0, 1.0));
		float cr = catch_size * iris_angle;
		c = mix(c, vec3(1.0), catch_light * (1.0 - smoothstep(cr - w, cr + w, cth)));
	}
	return c;
}

void fragment() {
	// A3c: the rim rule (an off trial: eye_sphere_l.w 0). A3d: the maps are read with texture() again (A3c's swap to
	// textureGrad reverted), so wherever uv = UV (the merged look, every gaze without the rim spheres) each read is
	// the one before A3c; only the rim band's mask read below takes UV's gradients (a non-uniform branch), the trial's
	// other reads take uv's own (a mip step at the band's edge while it is on)
	vec2 uv = UV;
	vec2 gx = dFdx(UV);
	vec2 gy = dFdy(UV);
	float ge = -1.0;  // the geometric eye share; -1: the mask decides
	float rim_d = 0.0;
	vec3 m = texture(mask_tex, UV).rgb;
	float open = texture(mask_tex, UV).a;  // 0 in the nostrils and on the eyes' contact line
	if (eye_paint > 0.0) {  // at a UV seam the derivatives jump: no mip past the fifth there, or the seam shows as dots
		float cap = 16.0 / float(textureSize(mask_tex, 0).x) / max(max(length(gx), length(gy)), 1.0e-9);
		gx *= min(cap, 1.0);
		gy *= min(cap, 1.0);
		vec4 near = textureGrad(mask_tex, UV, gx, gy);
		m = near.rgb;
		open = near.a;
	}
	float m_eye = 1.0 - m.r;
	if (gaze_on > 0.0 && eye_sphere_l.w > 0.0) {  // a uniform branch: the derivatives below stay defined
		bool lft = distance(v_obj, eye_sphere_l.xyz) < distance(v_obj, eye_sphere_r.xyz);
		vec4 s = lft ? eye_sphere_l : eye_sphere_r;
		vec3 rel = v_obj - s.xyz;
		rim_d = (length(rel) - s.w) / s.w;
		float ca = dot(normalize(rel), normalize(lft ? eye_axis_l : eye_axis_r));
		float wd = max(fwidth(rim_d), 1.0e-5);
		vec2 gs = vec2(dFdx(ca), dFdy(ca));
		// the UV direction toward the eye's axis: (dFdx(UV), dFdy(UV)) as rows, inverted, times the screen gradient
		float det = gx.x * gy.y - gx.y * gy.x;
		vec2 gu = vec2(gy.y * gs.x - gx.y * gs.y, gx.x * gs.y - gy.x * gs.x) * sign(det);
		gu = length(gu) > 0.0 ? normalize(gu) : vec2(0.0);
		if (abs(rim_d) < rim_band) {
			ge = 1.0 - smoothstep(rim_tol - wd, rim_tol + wd, abs(rim_d));
			float pull = max(rim_pull / float(textureSize(mask_tex, 0).x), 2.0 * max(length(gx), length(gy)));
			if (ge >= 0.5 && m.r > 0.02) {
				uv = UV + gu * pull;  // an eyeball fragment the mask calls skin: read the eye's texels
			} else if (ge < 0.5 && m.r < 0.98) {
				uv = UV - gu * pull;  // a lid fragment the mask calls eye: read the lid's texels
			}
			m = textureGrad(mask_tex, uv, gx, gy).rgb;
			m.r = 1.0 - ge;
		}
	}
	vec3 a = texture(albedo_tex, uv).rgb;
	if (eye_paint > 0.0) {
		a = textureGrad(albedo_tex, uv, gx, gy).rgb;
	}
	if (despeck > 0.0) {
		vec3 wide = textureLod(albedo_tex, uv, 2.0).rgb;
		float dark = dot(a, vec3(0.333)) / max(dot(wide, vec3(0.333)), 0.001);
		a = mix(a, wide, despeck * (1.0 - smoothstep(0.45, 0.6, dark)) * (m.r > 0.5 ? 1.0 : smoothstep(0.5, 0.6, dot(wide, vec3(0.333)))));
	}
	if (eye_paint > 0.0) {
		float ib = m.b;
		vec3 iris_c = eye_brown * mix(0.75, 1.1, smoothstep(0.02, 0.25, ib));
		iris_c = mix(iris_c, vec3(0.006, 0.004, 0.003), smoothstep(0.14, 0.46, ib));
		iris_c = mix(iris_c, vec3(0.75), smoothstep(0.86, 0.96, ib));
		a = mix(a, mix(eye_white, iris_c, smoothstep(0.0, 0.07, ib)), eye_paint * (1.0 - m.r));
	}
	if (alive_mix != 1.0) {
		a = clamp(mix(texture(plain_tex, uv).rgb, a, alive_mix), 0.0, 1.0);
	}
	if (gaze_on > 0.0) {
		a = mix(a, lively_eye(texture(sclera_tex, uv).rgb), gaze_on * (1.0 - m.r));
	}
	vec4 d = texture(detail_tex, uv);
	float eye = 1.0 - m.r;
	vec3 c = mix(a, recolour(a, texture(accent_tex, uv).rgb, texture(gill_tex, uv).r), m.r);
	if (light_gain != 1.0) {
		c = mix(c, lift(c), m.r);
	}
	float rough = m.g;
	// the creases deeper and more saturated, the lips and lids a little flushed (skin only)
	float crease = (1.0 - d.r) * cavity * m.r;
	c = mix(c, shade(c, cavity_warm, 1.35, 0.55), crease);
	c = mix(c, shade(c, -0.02, 1.25, 0.9), flush * d.b * m.r);
	c *= 1.0 - limbal * d.a * eye * mix(1.0, gaze_limbal, gaze_on);  // A3c: the painted ring sat at the old iris
	float by_eye = 1.0 - smoothstep(0.9, 1.0, textureLod(mask_tex, uv, 5.0).r);  // the eye and the lids round it
	// the normal map as Godot's own NORMAL_MAP does it, then the micro grain on top
	vec3 n = NORMAL;
	if (debug_mode != 2) {
		vec2 nxy = (eye_paint > 0.0 ? textureGrad(normal_tex, uv, gx, gy) : texture(normal_tex, uv)).xy * 2.0 - 1.0;
		vec3 nm = vec3(nxy, sqrt(max(0.0, 1.0 - dot(nxy, nxy))));
		float ns = normal_strength * mix(1.0, sclera_normal_map, gaze_on * eye) * (1.0 - eye_smooth * by_eye);
		ns *= 1.0 - eye_smooth * smoothstep(0.15, 0.4, length(nxy - (textureLod(normal_tex, uv, 5.0).xy * 2.0 - 1.0)));
		n = normalize(mix(NORMAL, TANGENT * nm.x + BINORMAL * nm.y + NORMAL * nm.z, ns));
	}
	if (micro_strength > 0.0 && debug_mode == 0) {
		vec3 p = v_obj * micro_scale;
		float fade = clamp(1.0 - (length(VERTEX) - 0.5) / micro_fade, 0.0, 1.0);
		fade *= clamp(1.6 - length(fwidth(p)), 0.0, 1.0) * m.r;
		float e = 0.3;
		float g0 = grain(p);
		vec3 g = vec3(grain(p + vec3(e, 0, 0)) - g0, grain(p + vec3(0, e, 0)) - g0, grain(p + vec3(0, 0, e)) - g0) / e;
		vec3 gv = mat3(VIEW_MATRIX) * (mat3(MODEL_MATRIX) * g);
		gv -= n * dot(gv, n);
		n = normalize(n - micro_strength * fade * gv);
		rough = clamp(rough + rough_breakup * fade * (g0 - 0.5) * 2.0, 0.05, 1.0);
	}
	float deep = 0.0;  // the folds, the eyes' contact line and the nostrils: no light glints in there
	if (socket > 0.0) {
		vec3 face = normalize(cross(dFdy(VERTEX), dFdx(VERTEX)));
		face *= sign(dot(face, VIEW));
		float fold = socket * by_eye * (1.0 - smoothstep(mix(socket_skin - 0.2, 0.5, eye), mix(socket_skin, 0.85, eye), dot(face, NORMAL)));
		// with the drawn eyes the contact line covers the fold: it stays inside it, or its triangles show as teeth
		fold *= mix(1.0, smoothstep(0.05, 0.6, 1.0 - open), eye_paint);
		n = normalize(mix(n, VIEW, fold));  // one normal for the fold: its triangles' own turned the line into teeth
		c = mix(c, skin_color * 0.42, fold);
		eye *= 1.0 - fold;
		rough = mix(rough, 0.6, fold);
		deep = fold;
	}
	// the nostrils' insides and the contact line round the eyes (a mask without alpha reads 1: none)
	float pit = 1.0 - open;
	float iris = 1.0 - smoothstep(0.1, 0.4, dot(c, vec3(0.333)));
	c = mix(c, c * mix(vec3(0.78, 0.75, 0.70), vec3(0.5, 0.55, 0.55), iris), eye_warm * eye);
	eye *= 1.0 - pit;
	float lid = lids * clamp((m.r - m.b) / 0.4, 0.0, 2.0);  // 1 on the lids, 2 on the neck under the jaw
	vec3 shade_in = 0.2 + 0.26 * (1.0 - skin_color / max(max(skin_color.r, max(skin_color.g, skin_color.b)), 0.001));
	c *= mix(1.0 - min(lid, 1.0) * shade_in, vec3(0.6, 0.6, 0.57), max(lid - 1.0, 0.0));
	rough *= mix(1.0, skin_rough, m.r) * (1.0 - 0.15 * min(lid, 1.0));
	c = mix(c, skin_color * mix(mix(0.55, 0.38, smoothstep(0.3, 0.75, pit)), 0.12, smoothstep(0.75, 1.0, pit)), smoothstep(0.0, 0.7, pit));
	rough = mix(rough, 0.8, pit);
	deep = max(deep, pit);
	n = normalize(mix(n, VIEW, smoothstep(0.0, 0.5, pit) * mix(m.r, 1.0, smoothstep(0.35, 0.6, pit))));
	NORMAL = n;
	float nv = clamp(dot(n, VIEW), 0.0, 1.0);
	c = mix(c, shade(c, 0.0, 1.15, 1.25), (1.0 - deep) * fuzz * pow(1.0 - nv, fuzz_power) * m.r);
	float down = under * smoothstep(0.1, -0.9, dot(n, (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz));
	c *= mix(vec3(1.0), mix(vec3(0.55, 0.34, 0.33), vec3(0.42, 0.42, 0.41), eye), down * (1.0 - deep));
	float edge = edge_dark * mix(smoothstep(0.1, 0.9, 1.0 - nv), 1.3 * (1.0 - nv), eye);  // rounder on the eyeball
	c = mix(c, vec3(dot(c, vec3(0.333))), 0.25 * edge * m.r) * (1.0 - edge);
	float tinted = tint_sheen * m.r * (1.0 - deep) * smoothstep(0.55, 0.95, nv) * (1.0 - 0.85 * smoothstep(0.15, 0.4, dot(c, vec3(0.333))));
	ALBEDO = min(c / (1.0 - tinted), vec3(1.0));
	METALLIC = tinted;
	float br = step(0.5, bead) * gaze_on * eye;  // the bead's own eye texels (0 on the chameleon)
	SPECULAR = specular_level * mix(1.0, bead_reflect, br) * (1.0 - deep) * mix(1.0, smoothstep(0.55, 0.95, nv), min(2.0 * edge_dark, 1.0) * m.r);
	ROUGHNESS = mix(mix(rough, max(rough, eye_under_rough), eye * step(0.001, eye_coat)), max(rough, bead_rough), br);
	CLEARCOAT = eye_coat * eye * mix(1.0, bead_reflect, br);
	CLEARCOAT_ROUGHNESS = eye_coat_rough;
	SSS_STRENGTH = sss * min(m.b, m.r) * (1.0 - deep);
	RIM = sheen * min(m.b, m.r);
	RIM_TINT = sheen_tint;
	vec3 scatter = mix(scatter_color, shade(c, 0.0, 1.3, 1.0), scatter_from_skin);
	BACKLIGHT = scatter * transmission * d.g * m.r + vec3(soft * (1.0 - deep));
	if (debug_mode == 1 || debug_mode == 2) {
		ALBEDO = vec3(0.5);
		ROUGHNESS = 0.35;
		SSS_STRENGTH = 0.0;
		RIM = 0.0;
		BACKLIGHT = vec3(0.0);
		CLEARCOAT = 0.0;
	} else if (debug_mode == 7) {  // A3: the eye mask's share (white: the gaze's sclera and iris drawn), emitted
		ALBEDO = vec3(0.0);
		SPECULAR = 0.0;
		ROUGHNESS = 1.0;
		SSS_STRENGTH = 0.0;
		RIM = 0.0;
		BACKLIGHT = vec3(0.0);
		CLEARCOAT = 0.0;
		EMISSION = vec3(eye) * 0.8;
	} else if (debug_mode == 3 || debug_mode == 6) {
		ALBEDO = vec3(0.0);
		SPECULAR = 0.0;
		ROUGHNESS = 1.0;
		SSS_STRENGTH = 0.0;
		RIM = 0.0;
		BACKLIGHT = vec3(0.0);
		CLEARCOAT = 0.0;
		EMISSION = (debug_mode == 6 ? c : a) * 0.8;  // 6 (B4): the recoloured albedo, picks and creases in
	} else if (debug_mode == 4 || debug_mode == 5) {
		// CS6's proof: the colour slots' regions as flat codes for the lit measurement (alien_colour_slots.py): the
		// lips red, the details (under gill_mode, with detail_on) green, the front blue, the rest of the skin yellow,
		// a texel between regions grey, the eyes black; 5 the same inverted (the background is equal in both)
		vec3 acc = texture(accent_tex, uv).rgb;
		float gl = texture(gill_tex, uv).r;
		float dw = detail_on * (gill_mode < 0.5 ? max(acc.g - gl, 0.0) : (gill_mode < 1.5 ? acc.g : max(acc.g, gl)));
		vec3 code = vec3(0.25);
		if (acc.r > 0.9) {
			code = vec3(1.0, 0.0, 0.0);
		} else if (acc.r < 0.1 && dw > 0.9) {
			code = vec3(0.0, 1.0, 0.0);
		} else if (acc.r < 0.1 && dw < 0.1 && acc.b > 0.9) {
			code = vec3(0.0, 0.0, 1.0);
		} else if (max(acc.r, max(dw, acc.b)) < 0.1) {
			code = vec3(1.0, 1.0, 0.0);
		}
		code *= step(0.9, m.r);
		ALBEDO = vec3(0.0);
		SPECULAR = 0.0;
		ROUGHNESS = 1.0;
		SSS_STRENGTH = 0.0;
		RIM = 0.0;
		BACKLIGHT = vec3(0.0);
		CLEARCOAT = 0.0;
		EMISSION = debug_mode == 4 ? code : vec3(1.0) - code;
	} else if (debug_mode >= 8 && debug_mode <= 11) {  // A3c: the rim rule and the ring isolation, emitted
		vec2 nt = texture(normal_tex, uv).xy * 2.0 - 1.0;
		vec3 dv = vec3(clamp(abs(rim_d) / rim_band, 0.0, 1.0), max(ge, 0.0), m_eye);
		if (debug_mode == 9) {
			dv = vec3(m.g);
		} else if (debug_mode == 10) {
			dv = vec3(d.a);
		} else if (debug_mode == 11) {
			dv = vec3(clamp(length(nt) * 4.0, 0.0, 1.0));
		}
		ALBEDO = vec3(0.0);
		SPECULAR = 0.0;
		ROUGHNESS = 1.0;
		SSS_STRENGTH = 0.0;
		RIM = 0.0;
		BACKLIGHT = vec3(0.0);
		CLEARCOAT = 0.0;
		EMISSION = dv * 0.8;
	}
}
