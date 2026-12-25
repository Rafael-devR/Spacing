// Modelos do Blender (astronauta, base, módulo, estufa): cor e normal por vértice, sem texturas. O alfa da cor diz o acabamento:
// 1 = fosco (Lambert, como no jogo web); 0,55 a 1 = pintura, plástico e vidro (menor = mais liso); 0 a 0,45 = metal (menor = mais
// polido). O liso e o metal refletem um ambiente simples (chão iluminado embaixo, céu em cima) e o brilho do sol.
struct Part {
  model: mat4x4<f32>,
  tint: vec4<f32>,     // multiplica a cor
  emissive: vec4<f32>, // soma à luz; w = 1 usa a cor do vértice como brilho
};
@group(1) @binding(0) var<uniform> P: Part;

struct VIn {
  @location(0) pos: vec3<f32>,
  @location(1) color: vec4<f32>,
  @location(2) normal: vec3<f32>, // zero = facetado
};
struct VOut {
  @builtin(position) clip: vec4<f32>,
  @location(0) wp: vec3<f32>,
  @location(1) color: vec4<f32>,
  @location(2) normal: vec3<f32>,
};

@vertex
fn vs(v: VIn) -> VOut {
  var o: VOut;
  let w = P.model * vec4<f32>(v.pos, 1.0);
  o.clip = G.view_proj * w;
  o.wp = w.xyz;
  o.color = v.color;
  o.normal = (P.model * vec4<f32>(v.normal, 0.0)).xyz;
  return o;
}

// o que uma superfície lisa vê em volta: o chão ao sol, uma faixa escura no horizonte e o céu
fn ambiente(r: vec3<f32>, gloss: f32) -> vec3<f32> {
  let g0 = G.hemi_ground.rgb / max(max(G.hemi_ground.r, max(G.hemi_ground.g, G.hemi_ground.b)), 0.001);
  let solo = mix(vec3<f32>(dot(g0, vec3<f32>(0.3333))), g0, 0.6) * 0.5;
  let chao = solo * (G.sun_col.rgb * max(G.sun_dir.y, 0.0) + G.hemi_sky.rgb) * RECIPROCAL_PI;
  let ceu = mix(G.bg_bot.rgb, G.bg_top.rgb, smoothstep(0.0, 0.7, r.y)) + G.hemi_sky.rgb * 0.06;
  let borda = mix(0.7, 0.08, gloss);
  let faixa = 1.0 - 0.55 * gloss * exp(-r.y * r.y * 60.0);
  return mix(chao, ceu, smoothstep(-borda, borda, r.y)) * faixa;
}

struct Acabamento {
  gloss: f32,
  metal: f32,
};
fn acabamento(a: f32) -> Acabamento {
  if (a < 0.5) {
    return Acabamento(clamp(1.0 - a / 0.45, 0.0, 1.0), 1.0);
  }
  return Acabamento(clamp((1.0 - a) / 0.45, 0.0, 1.0), 0.0);
}

// brilho do sol e reflexo do ambiente. `f0` = quanto reflete de frente
fn reflexo(n: vec3<f32>, wp: vec3<f32>, f0: vec3<f32>, gloss: f32) -> vec3<f32> {
  let v = normalize(G.cam_pos.xyz - wp);
  let nv = max(dot(n, v), 0.0);
  let f = f0 + (max(vec3<f32>(gloss), f0) - f0) * pow(1.0 - nv, 5.0);
  var c = ambiente(reflect(-v, n), gloss) * f;
  let nl = dot(n, G.sun_dir.xyz);
  if (nl > 0.0) {
    let h = normalize(v + G.sun_dir.xyz);
    let p = exp2(2.0 + gloss * 7.0);
    let b = (p + 8.0) * 0.125 * pow(max(dot(n, h), 0.0), p) * nl * RECIPROCAL_PI;
    c += min(G.sun_col.rgb * f * b, vec3<f32>(5.0)) * sun_shadow(wp, n);
  }
  return c;
}

@fragment
fn fs(i: VOut) -> @location(0) vec4<f32> {
  let frag = i.clip;
  // a face vista: a derivada em y da tela aponta para baixo no wgpu, então a normal sai ao contrário
  var nn = -normalize(cross(dpdx(i.wp), dpdy(i.wp)));
  if (dot(i.normal, i.normal) > 0.01) {
    let s = normalize(i.normal);
    nn = select(-s, s, dot(s, nn) >= 0.0);
  }
  let dark = G.sun_dir.w;
  let sky_k = mix(1.0, CAVE_AMBIENT * 3.0, dark);
  if (P.tint.w > 1.5) {
    // vidro (cor do vértice) ou holograma (cor lisa, com brilho próprio): opacidade em emissive.w
    var a = i.color.rgb;
    var glow = vec3<f32>(0.0);
    if (P.tint.w > 2.5) {
      a = P.tint.rgb;
      glow = P.tint.rgb * 0.35;
    }
    var g = lambert(a, nn, i.wp) * sky_k + glow;
    var op = P.emissive.w;
    let m = acabamento(i.color.a);
    if (m.gloss > 0.0) {
      // vidro liso: reflete mais de lado, e o reflexo tapa o que está atrás
      let r = reflexo(nn, i.wp, vec3<f32>(0.05), m.gloss) * sky_k;
      let k = clamp(max(r.r, max(r.g, r.b)), 0.0, 1.0);
      let total = op + (1.0 - op) * k;
      g = (g * op + r) / max(total, 0.001);
      op = total;
    }
    g = fog(g, i.wp, frag, 1.0);
    return vec4<f32>(g, op);
  }
  var albedo = i.color.rgb * P.tint.rgb;
  var fim = acabamento(i.color.a);
  if (P.tint.w > 0.5) {
    albedo = P.tint.rgb;
    fim = Acabamento(0.0, 0.0);
  }
  if (P.emissive.w > 0.5) {
    // lâmpada: cor própria, sem luz nem neblina
    return vec4<f32>(albedo, 1.0);
  }
  var c = lambert(albedo, nn, i.wp) * mix(1.0, 0.35, fim.metal);
  if (fim.gloss > 0.0 || fim.metal > 0.5) {
    c += reflexo(nn, i.wp, mix(vec3<f32>(0.045), albedo, fim.metal), fim.gloss);
  }
  c = c * sky_k + P.emissive.rgb + lamp_light(albedo, i.wp, nn);
  let gm = max(i.color.r, max(i.color.g, i.color.b));
  if (gm > 1.1) {
    c += i.color.rgb * 0.26;
  }
  c = fog(c, i.wp, frag, 1.0);
  return vec4<f32>(c, 1.0);
}
