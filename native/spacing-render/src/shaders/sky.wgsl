// Fundo (porte de src/render/sky.ts): gradiente do céu e estrelas que cintilam (Lua) ou as duas luas pálidas (Marte).
struct VOut {
  @builtin(position) clip: vec4<f32>,
};

@vertex
fn vs(@builtin(vertex_index) i: u32) -> VOut {
  var o: VOut;
  let x = f32((i << 1u) & 2u) * 2.0 - 1.0;
  let y = f32(i & 2u) * 2.0 - 1.0;
  o.clip = vec4<f32>(x, y, 1.0, 1.0);
  return o;
}

fn h(p: vec2<f32>) -> f32 {
  return fract(sin(dot(p, vec2<f32>(41.3, 289.1))) * 43758.5453);
}

// ruído de valor, para os continentes e as nuvens
fn vn(p: vec2<f32>) -> f32 {
  let i = floor(p);
  var f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(h(i), h(i + vec2<f32>(1.0, 0.0)), f.x), mix(h(i + vec2<f32>(0.0, 1.0)), h(i + vec2<f32>(1.0, 1.0)), f.x), f.y);
}

// a Terra: uma esfera iluminada pelo mesmo sol do chão (a fase bate com as sombras), com a borda azul do ar
fn terra(c: vec3<f32>, frag: vec2<f32>) -> vec3<f32> {
  let q = (frag - G.earth.xy) / G.earth.z * vec2<f32>(1.0, -1.0);
  let r = length(q);
  if (r > 1.6) { return c; }
  let f = G.cam_fwd.xyz;
  let right = normalize(cross(f, vec3<f32>(0.0, 1.0, 0.0)));
  let up = cross(right, f);
  let z = sqrt(max(1.0 - r * r, 0.0));
  let n = normalize(right * q.x + up * q.y - f * z);
  let day = smoothstep(-0.10, 0.30, dot(n, G.sun_dir.xyz));
  let s = vec2<f32>(q.x * 0.9 + q.y * 0.35, q.y) / (0.55 + 0.45 * z);
  let land = smoothstep(0.52, 0.60, vn(s * 2.6 + 11.0) * 0.65 + vn(s * 6.0 + 3.0) * 0.35);
  let cloud = smoothstep(0.50, 0.74, vn(vec2<f32>(s.x * 2.2 + 5.0, s.y * 5.5)) * 0.6 + vn(s * 9.0 + 20.0) * 0.4);
  var alb = mix(vec3<f32>(0.03, 0.12, 0.38), vec3<f32>(0.20, 0.22, 0.10), land);
  alb = mix(alb, vec3<f32>(0.85, 0.90, 0.95), cloud * 0.85);
  let rim = pow(1.0 - z, 3.0);
  let body = (alb + vec3<f32>(0.25, 0.5, 1.0) * rim * 0.6) * (day * 1.1 + 0.004);
  let halo = exp(-max(r - 1.0, 0.0) * 14.0) * day * 0.22;
  return mix(c + vec3<f32>(0.25, 0.5, 1.0) * halo, body, 1.0 - smoothstep(1.0 - 1.5 / G.earth.z, 1.0, r));
}

@fragment
fn fs(i: VOut) -> @location(0) vec4<f32> {
  let frag = i.clip;
  let uvy = 1.0 - frag.y / G.fog.w;
  let t = G.cam_pos.w;
  var c = mix(G.bg_bot.rgb, G.bg_top.rgb, smoothstep(0.0, 1.0, uvy));
  if (G.bg_bot.w > 0.5) {
    let cell = floor(vec2<f32>(frag.x, G.fog.w - frag.y) / 3.0);
    let s = h(cell);
    if (s > 0.9965) {
      let tw = 0.55 + 0.45 * sin(t * (1.5 + h(cell + 7.0) * 3.0) + s * 60.0);
      c += vec3<f32>(0.9, 0.85, 1.0) * tw * smoothstep(0.25, select(1.0, 0.5, G.earth.w > 0.5), uvy) * 0.9;
    }
  } else {
    let asp = G.fog.z / G.fog.w;
    let q = vec2<f32>(frag.x / G.fog.z * asp, uvy);
    let phobos = vec2<f32>(fract(0.15 + t * 0.004) * (asp + 0.2) - 0.1, 0.86 + 0.05 * sin(t * 0.02));
    let deimos = vec2<f32>(asp * 0.72 + 0.02 * sin(t * 0.003), 0.93);
    let mp = 1.0 - smoothstep(0.010, 0.014, length((q - phobos) * vec2<f32>(0.8, 1.0)));
    let md = 1.0 - smoothstep(0.004, 0.0065, length(q - deimos));
    c = mix(c, vec3<f32>(0.93, 0.86, 0.80), (mp * 0.55 + md * 0.45) * smoothstep(0.55, 0.9, uvy));
    c = mix(c, vec3<f32>(0.62, 0.74, 0.86), smoothstep(0.75, 0.0, length(q - vec2<f32>(0.0, 1.05))) * 0.28);
  }
  if (G.earth.w > 0.5) { c = terra(c, frag.xy); }
  return vec4<f32>(c, 1.0);
}
