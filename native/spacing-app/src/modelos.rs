//! `spacing --modelos <pasta> [lua|marte]`: fotografa a base, o módulo, a bandeira, a estufa e os canteiros de perto, no mundo e com
//! a luz do jogo. Com `SPACING_MODELOS=<pasta dos .glb>`, usa os modelos dela sem recompilar.
use glam::Vec3;
use spacing_core::planet::{planet, PlanetId};
use spacing_render::Renderer;

use crate::controls::Controls;
use crate::game::{Game, Models};

/// nome, o que olhar, alvo e olho (blocos, em relação à origem do modelo), lente (graus)
type Foto = (&'static str, Onde, [f32; 3], [f32; 3], f32);

#[derive(Clone, Copy, PartialEq)]
enum Onde {
    /// o canto noroeste do piso da base (11×9)
    Base,
    /// o centro do módulo, no chão
    Modulo,
    /// o canto noroeste da estufa (7×7)
    Estufa,
    /// a mesma estufa, ainda em obra (peças cruas)
    Obra,
}

const FOTOS: [Foto; 15] = [
    ("base-frente", Onde::Base, [5.5, 2.4, 6.0], [11.5, 5.5, 23.0], 38.0),
    ("base-porta", Onde::Base, [5.5, 2.2, 9.0], [7.6, 2.9, 14.6], 42.0),
    ("base-lado", Onde::Base, [11.0, 2.4, 4.5], [21.0, 4.6, 11.0], 38.0),
    ("base-fundos", Onde::Base, [5.5, 2.6, 2.0], [-4.0, 6.5, -13.0], 38.0),
    ("base-telhado", Onde::Base, [5.5, 5.0, 4.5], [13.0, 13.0, 15.0], 38.0),
    ("modulo-frente", Onde::Modulo, [0.2, 1.9, 0.0], [5.0, 2.6, 6.0], 36.0),
    ("modulo-perto", Onde::Modulo, [0.2, 2.4, 0.2], [2.4, 3.2, 3.0], 40.0),
    ("modulo-fundos", Onde::Modulo, [0.0, 1.9, 0.0], [-5.5, 3.4, -5.0], 36.0),
    ("bandeira", Onde::Modulo, [2.75, 1.2, 1.2], [3.7, 1.5, 4.2], 40.0),
    ("estufa-obra", Onde::Obra, [3.5, 2.8, 3.5], [11.0, 6.0, 18.0], 38.0),
    ("estufa-frente", Onde::Estufa, [3.5, 2.8, 3.5], [11.0, 6.0, 18.0], 38.0),
    ("estufa-porta", Onde::Estufa, [3.5, 2.3, 6.0], [4.6, 2.7, 13.0], 42.0),
    ("estufa-cima", Onde::Estufa, [3.5, 2.0, 3.0], [9.0, 12.0, 12.0], 38.0),
    ("canteiros", Onde::Estufa, [3.4, 1.5, 1.5], [3.6, 2.9, 5.2], 48.0),
    ("canteiro-perto", Onde::Estufa, [2.0, 1.5, 1.5], [2.7, 2.35, 3.4], 40.0),
];

pub fn run(dir: &str, onde: PlanetId) {
    let _ = std::fs::create_dir_all(dir);
    let (w, h) = (1280, 800);
    let mut r = match pollster::block_on(Renderer::new_headless(w, h, planet(onde))) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("sem desenho: {e}");
            std::process::exit(1);
        }
    };
    let models = Models::load(&mut r);
    let egui = egui::Context::default();
    let so = std::env::var("SPACING_FOTOS").unwrap_or_default();
    let mut g = Game::new(onde, crate::DEFAULT_SEED, 3);
    g.meteors.auto_spawn = false;
    g.test_place_site();
    let mut pronta = false;
    // o mundo inteiro na tela antes de fotografar
    let espera = |g: &mut Game, r: &mut Renderer| {
        for i in 0..2000 {
            g.update(1.0 / 60.0, &mut Controls::default());
            g.sync(r);
            if g.chunks_left == 0 && i > 20 {
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(2));
        }
    };
    g.test_deliver();
    espera(&mut g, &mut r);
    for (nome, lugar, alvo, olho, lente) in FOTOS {
        if lugar == Onde::Estufa && !pronta {
            g.test_build_and_farm(1.0);
            espera(&mut g, &mut r);
            pronta = true;
        }
        if !nome.contains(so.as_str()) {
            continue;
        }
        // o astronauta fica fora do quadro
        g.draw_pos = [0.0, -50.0, 0.0];
        let b = g.base.layout.structure.bx;
        let origem = match lugar {
            Onde::Base => Vec3::new(b.x0 as f32, g.base.layout.floor_y as f32, b.z0 as f32),
            Onde::Modulo => Vec3::new(spacing_core::terrain::LANDER.0 as f32 + 0.5, g.lander_ground() as f32, spacing_core::terrain::LANDER.1 as f32 + 0.5),
            _ => {
                let Some(s) = &g.greenhouse.site else { continue };
                Vec3::new(s.x as f32, s.floor_y as f32, s.z as f32)
            }
        };
        let camera = crate::capture::camera(|g, m, a| {
            let mut f = g.frame(m, a);
            (f.eye, f.target, f.fov_deg) = (origem + Vec3::from(olho), origem + Vec3::from(alvo), lente);
            (f.roll, f.dark, f.lamp.w) = (0.0, 0.0, 0.0);
            f
        });
        let path = format!("{dir}/{nome}.png");
        crate::capture::shoot_with(&mut r, &models, &egui, &mut g, &path, None, Some(&camera), &|_, _| {});
        println!("{path}");
    }
}

#[cfg(test)]
mod tests {
    use spacing_render::load_glb;

    /// (arquivo, bytes, teto de triângulos, nomes que o jogo procura)
    #[test]
    fn modelos_tem_os_pontos_do_jogo_e_cabem_no_celular() {
        let casos: [(&str, &[u8], usize, &[&str]); 4] = [
            ("habitat", include_bytes!("../../assets/models/habitat.glb"), 24_000, &["leg_0", "leg_5", "door_lamp", "antenna_lamp", "beacon_0", "beacon_3", "door_l", "door_r", "lit_windows"]),
            ("lander", include_bytes!("../../assets/models/lander.glb"), 22_000, &["lamp_0", "lamp_1", "lamp_2", "beam", "lander", "glow_windows"]),
            (
                "greenhouse",
                include_bytes!("../../assets/models/greenhouse.glb"),
                38_000,
                &["floor_low", "floor_high", "wallS_low", "wallS_high", "wallN_low", "wallN_high", "wallW_low", "wallW_high", "wallE_low", "wallE_high", "frame_low", "frame_high", "glass_low", "glass_high"],
            ),
            ("farm", include_bytes!("../../assets/models/farm.glb"), 12_000, &["planter", "fx_led", "soil_dry", "soil_wet", "potato_0", "potato_1", "potato_2", "potato_3", "potato_4", "potato_dry"]),
        ];
        for (nome, bytes, teto, pontos) in casos {
            let m = load_glb(bytes).unwrap_or_else(|e| panic!("{nome}: {e}"));
            for p in pontos {
                assert!(m.find(p).is_some(), "{nome}: falta {p}");
            }
            let tris: usize = m.meshes.iter().map(|x| x.indices.len() / 3).sum();
            assert!(tris <= teto, "{nome}: {tris} triângulos");
            for v in m.meshes.iter().flat_map(|x| &x.verts) {
                assert!(v.pos.iter().chain(&v.color).chain(&v.normal).all(|x| x.is_finite()), "{nome}: número inválido");
            }
        }
    }
}
