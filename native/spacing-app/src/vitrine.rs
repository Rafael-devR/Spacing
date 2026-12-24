//! A tomada 3D atrás do título: o mundo de verdade, com a câmera baixa como num filme. Na Lua, o módulo e o astronauta diante da
//! montanha, com a Terra no céu preto; em Marte, o posto avançado ao fundo da planície. O jogo da vitrine é só cenário: não toca
//! som, não simula nem grava, e a semente é fixa (o enquadramento foi escolhido para ela).
use glam::Vec3;
use spacing_core::planet::PlanetId;
use spacing_render::{Cine, Frame};

use crate::controls::Controls;
use crate::game::{Game, Models};

/// proporção da tela em que a tomada foi composta; mais estreita que isso, a lente abre
const COMPOSTA: f64 = 2.16;

struct Tomada {
    /// olho e alvo em relação ao chão do pouso
    olho: Vec3,
    alvo: Vec3,
    lente: f64,
    astronauta: [f64; 2],
    olhar: f64,
    neblina: (f32, f32),
}

fn tomada(p: PlanetId) -> Tomada {
    match p {
        PlanetId::Lua => Tomada {
            olho: Vec3::new(8.0, 1.7, 13.5),
            alvo: Vec3::new(-5.0, 4.0, -2.4),
            lente: 30.0,
            astronauta: [3.0, 0.6],
            // de costas, olhando para a Terra
            olhar: -2.73,
            neblina: (500.0, 1000.0),
        },
        PlanetId::Marte => Tomada {
            olho: Vec3::new(-11.0, 2.2, 13.0),
            alvo: Vec3::new(-2.0, 4.1, -3.5),
            lente: 30.0,
            astronauta: [-0.4, 1.4],
            olhar: -0.7,
            neblina: (45.0, 130.0),
        },
    }
}

/// o mundo da vitrine, com o astronauta no lugar da tomada
pub fn monta(p: PlanetId, threads: usize) -> Game {
    let mut g = Game::new(p, crate::DEFAULT_SEED, threads);
    let t = tomada(p);
    // a câmera baixa vê longe: carrega o raio máximo de chunks
    g.rig.dist_target = 60.0;
    let [x, z] = t.astronauta;
    let y = g.world.top_y(x.floor() as i32, z.floor() as i32) as f64 + 1.0;
    g.player.pos = [x, y, z];
    g.player.prev_pos = g.player.pos;
    g.player.facing = t.olhar;
    g.player.on_ground = true;
    g
}

/// Anda um quadro: os chunks chegam, as luzes piscam e o astronauta respira; o resto fica parado.
pub fn anda(g: &mut Game, dt: f64) {
    g.update(0.0, &mut Controls::default());
    g.time += dt;
    g.player.on_ground = true;
    g.player.animate(dt, 1.0);
    // nenhuma pedra colada na lente nem entre ela e o módulo
    let t = tomada(g.planet);
    let (olho, meio) = (t.olho, t.olho.lerp(t.alvo, 0.45));
    for c in g.world.chunks.values_mut() {
        c.props.retain(|p| {
            let q = Vec3::new(p.wx as f32 + 0.5, 0.0, p.wz as f32 + 0.5);
            [olho, meio].iter().all(|o| (Vec3::new(o.x, 0.0, o.z) - q).length() > 8.5)
        });
    }
}

/// O quadro do jogo com a câmera da tomada. Ela desliza de lado, sem girar: as estrelas e a Terra ficam no lugar e só o que está
/// perto se move.
pub fn quadro<'a>(g: &'a mut Game, m: &Models, t_s: f64, aspecto: f64) -> Frame<'a> {
    let t = tomada(g.planet);
    let lua = g.planet == PlanetId::Lua;
    let chao = Vec3::new(0.0, g.lander_ground() as f32, 0.0);
    let lado = (t.alvo - t.olho).cross(Vec3::Y).normalize() * (0.6 * (t_s * 0.07).sin()) as f32;
    let abre = (COMPOSTA / aspecto).max(1.0);
    let mut f = g.frame(m, aspecto);
    f.eye = t.olho + chao + lado;
    f.target = t.alvo + chao + lado;
    f.roll = 0.0;
    f.fov_deg = (2.0 * ((t.lente.to_radians() / 2.0).tan() * abre).atan()).to_degrees().min(55.0) as f32;
    f.fog = t.neblina;
    f.dark = 0.0;
    f.lamp.w = 0.0;
    f.cine = lua.then_some(Cine { ceu: [0.0004, 0.0004, 0.0007], preenche: 0.42, terra: Some((Vec3::new(-0.44, 0.34, -1.0), 0.045)) });
    f
}
