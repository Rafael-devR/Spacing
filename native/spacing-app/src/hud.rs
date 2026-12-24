//! O HUD (docs/design/INTERFACE_NATIVA.md): telemetria do traje e objetivo em cima à esquerda, a barra de itens embaixo, os botões
//! do polegar à direita e os avisos como legendas de filme. Tudo sobre véus em degradê, sem painel. No modo de teste entram o
//! medidor (FPS, chamadas, triângulos, chunks) e os botões de diagnóstico.
use egui::{Align2, Color32, Pos2, Rect, Stroke, Vec2};
use glam::Vec3;
use spacing_core::interaction::{AimState, Target};
use spacing_core::rules::data::Output;
use spacing_core::rules::{RecipeId, StationId};
use spacing_render::FrameStats;

use crate::controls::{Button, Controls};
use crate::estilo::{self, espacado, tinta, txt, veu, Glifo, Voz, ACENTO, AVISO, NEGRO, PERIGO, PRONTO, TINTA};
use crate::game::{Game, Screen};

/// o que o jogador apertou numa tela (o jogo aplica depois do quadro da interface)
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum UiAction {
    Start(RecipeId, u32),
    Take(StationId, Option<usize>),
    Pause(StationId, usize),
    Cancel(StationId, usize),
    Close,
    /// tela de itens: mover parte de uma pilha, mandar rápido (barra ↔ mochila), organizar a mochila
    Move { from: usize, to: usize, n: u32 },
    QuickMove(usize),
    Sort,
}

/// nome curto do que a receita entrega
pub fn output_name(o: Output) -> String {
    match o {
        Output::Item { item, .. } => item.data().name.clone(),
        Output::Equip { equip } => equip.data().name.clone(),
        Output::Station { station } => station.data().name.clone(),
    }
}

/// média de FPS e pior quadro a cada meio segundo
#[derive(Default)]
pub struct Meter {
    acc: f64,
    frames: u32,
    worst: f64,
    pub fps: f64,
    pub ms: f64,
    pub worst_ms: f64,
}

impl Meter {
    pub fn frame(&mut self, dt: f64) {
        self.acc += dt;
        self.frames += 1;
        self.worst = self.worst.max(dt);
        if self.acc >= 0.5 {
            self.fps = self.frames as f64 / self.acc;
            self.ms = self.acc * 1000.0 / self.frames as f64;
            self.worst_ms = self.worst * 1000.0;
            self.acc = 0.0;
            self.frames = 0;
            self.worst = 0.0;
        }
    }
}

pub struct HudInfo<'a> {
    pub meter: &'a Meter,
    pub stats: FrameStats,
    pub backend: &'a str,
    pub size: (u32, u32),
    /// onde a cena 3D é desenhada (a resolução dinâmica mexe)
    pub scene: (u32, u32),
    pub msaa: u32,
    pub present: &'a str,
    pub planet: &'a str,
    pub seed: u32,
    pub pos: [f64; 3],
    pub chunks: usize,
    pub show_stats: bool,
    /// modo de teste ligado: o medidor aparece
    pub teste: bool,
    /// teste de efeitos: o que está medindo agora, ou o resultado
    pub bench: Vec<String>,
    pub game: &'a Game,
}

/// o que as peças do HUD precisam para se desenhar
struct Quadro<'a> {
    p: &'a egui::Painter,
    c: &'a Controls,
    g: &'a Game,
    ppp: f32,
    tela: Rect,
    /// tempo da interface (s), para o que pisca
    t: f64,
}

/// margem da telemetria (pontos)
const MX: f32 = 28.0;
const MY: f32 = 20.0;

impl Quadro<'_> {
    fn pt(&self, x: f32, y: f32) -> Pos2 {
        Pos2::new(x / self.ppp, y / self.ppp)
    }

    fn projeta(&self, p: Vec3) -> Option<Pos2> {
        let q = self.g.view_proj * p.extend(1.0);
        (q.w > 0.0).then(|| Pos2::new((q.x / q.w * 0.5 + 0.5) * self.tela.width(), (0.5 - q.y / q.w * 0.5) * self.tela.height()))
    }

    /// as bordas do quadro escurecem para a tinta branca ler sobre o chão claro
    fn veus(&self) {
        use egui::Direction as D;
        let (r, w, h) = (self.tela, self.tela.width(), self.tela.height());
        estilo::sombra(self.p, Rect::from_min_size(r.min, Vec2::new(w, h * 0.3)), 0.45, D::TopDown);
        estilo::sombra_de_canto(self.p, Rect::from_min_size(r.min, Vec2::new(w * 0.62, h * 0.72)), 0.86);
        estilo::sombra(self.p, Rect::from_min_max(Pos2::new(0.0, h * 0.72), r.max), 0.5, D::BottomUp);
    }

    /// contorno do alvo e do bloco a colocar, e a mira acima do dedo com o anel de progresso
    fn mira(&self) {
        let p = self.p;
        let cubo = |ctr: [f64; 3], size: f32, cor: Color32| {
            let h = size * 0.5;
            let c = Vec3::new(ctr[0] as f32, ctr[1] as f32, ctr[2] as f32);
            let canto = |i: usize| c + Vec3::new(if i & 1 == 0 { -h } else { h }, if i & 2 == 0 { -h } else { h }, if i & 4 == 0 { -h } else { h });
            for (a, b) in [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)] {
                if let (Some(a), Some(b)) = (self.projeta(canto(a)), self.projeta(canto(b))) {
                    p.line_segment([a, b], Stroke::new(3.0, veu(0.35)));
                    p.line_segment([a, b], Stroke::new(1.4, cor));
                }
            }
        };
        let it = &self.g.interaction;
        if let Some(t) = &it.target {
            let alcanca = spacing_core::interaction::in_reach(&self.g.player, t);
            let duro = it.aim == Some(AimState::Hard);
            let cor = if !alcanca {
                tinta(0.5)
            } else if duro && !it.build_mode {
                PERIGO
            } else {
                TINTA
            };
            cubo(t.center(), t.size() as f32, cor);
            if let (Target::Block(h), true, true) = (t, alcanca, it.build_mode) {
                if self.g.inv.selected_block_item().is_some() {
                    let q = [(h.x + h.normal[0]) as f64 + 0.5, (h.y + h.normal[1]) as f64 + 0.5, (h.z + h.normal[2]) as f64 + 0.5];
                    cubo(q, 1.0, ACENTO);
                }
            }
        }
        let Some((m, segurando)) = self.g.pointer else { return };
        let ctr = self.pt(m.x, m.y);
        if m.touch && segurando && !it.build_mode {
            let cor = match it.aim {
                Some(AimState::Ok) => TINTA,
                Some(AimState::Far) => AVISO,
                Some(AimState::Hard) => PERIGO,
                _ => tinta(0.55),
            };
            p.circle_filled(ctr, 20.0, veu(0.3));
            for k in 0..4 {
                let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_2).sin_cos();
                p.line_segment([ctr + Vec2::new(c, s) * 5.0, ctr + Vec2::new(c, s) * 11.0], Stroke::new(1.6, cor));
            }
        }
        if let Some(f) = it.progress {
            let n = 48;
            let pts: Vec<Pos2> = (0..=((n as f64 * f) as usize))
                .map(|i| {
                    let a = -std::f32::consts::FRAC_PI_2 + i as f32 / n as f32 * std::f32::consts::TAU;
                    ctr + Vec2::new(a.cos(), a.sin()) * 17.0
                })
                .collect();
            p.circle_stroke(ctr, 17.0, Stroke::new(3.0, veu(0.45)));
            p.add(egui::Shape::line(pts, Stroke::new(3.0, TINTA)));
        }
    }

    /// O₂ grande e, ao lado, bateria, traje e energia: número, nome e uma régua fina
    fn telemetria(&self) {
        let s = &self.g.survival;
        let base = MY + 40.0;
        let mede = |x: f32, larg: f32, nome: &str, v: f64, aviso: f64, critico: f64, tam: f32| {
            let num = format!("{:.0}", v.max(0.0).ceil());
            let pisca = (self.t * 2.5).fract() < 0.6;
            let voz = if tam > 20.0 { Voz::Leve } else { Voz::Dado };
            let cor = if v <= critico {
                let w = estilo::largura(self.p, num.as_str(), voz, tam);
                if pisca {
                    // justo nos algarismos, com a mesma folga dos lados
                    let (cima, baixo) = if tam > 20.0 { (42.0, 3.0) } else { (tam + 7.0, 5.0) };
                    self.p.rect_filled(Rect::from_min_max(Pos2::new(x - 6.0, base - cima), Pos2::new(x + w + 6.0, base - baixo)), 0.0, PERIGO);
                }
                TINTA
            } else if v <= aviso {
                AVISO
            } else {
                TINTA
            };
            // o nome fica acima dos números pequenos e à direita do grande
            let n = txt(self.p, Pos2::new(x, base - if tam > 20.0 { -4.0 } else { 5.0 }), Align2::LEFT_BOTTOM, num, voz, tam, cor);
            if tam > 20.0 {
                txt(self.p, Pos2::new(n.max.x + 10.0, base - 9.0), Align2::LEFT_BOTTOM, nome, Voz::Corpo, 13.0, tinta(0.85));
            } else {
                txt(self.p, Pos2::new(x, base - 26.0), Align2::LEFT_BOTTOM, nome, Voz::Corpo, 10.5, tinta(0.85));
            }
            estilo::regua(self.p, Pos2::new(x, base), larg, (v / 100.0) as f32, if v <= critico { PERIGO } else { cor });
        };
        mede(MX, 84.0, "O₂", s.o2, 30.0, 15.0, 38.0);
        mede(MX + 104.0, 56.0, "Bateria", s.battery, 20.0, 10.0, 15.0);
        mede(MX + 174.0, 56.0, "Traje", s.integrity, 35.0, 15.0, 15.0);
        mede(MX + 244.0, 56.0, "Energia", s.energy, 30.0, 10.0, 15.0);
        let cheio = s.o2 >= 99.5 && s.battery >= 99.5;
        if s.in_pressure && !cheio {
            txt(self.p, Pos2::new(MX + 316.0, base - 14.0), Align2::LEFT_CENTER, "Recarregando", Voz::Corpo, 11.0, TINTA);
        }
    }

    /// o objetivo, embaixo da telemetria: nome, o que fazer e quanto falta
    fn objetivo(&self) {
        let v = self.g.missions.view(&self.g.inv);
        let (x, mut y) = (MX, MY + 62.0);
        let larg = 232.0;
        let nome = txt(self.p, Pos2::new(x, y), Align2::LEFT_TOP, v.step.title.clone(), Voz::Linha, 19.0, TINTA);
        if v.done {
            estilo::glifo(self.p, Pos2::new(nome.max.x + 14.0, nome.center().y), 5.5, Glifo::Certo, PRONTO, 1.8);
        }
        y = nome.max.y + 1.0;
        y += estilo::paragrafo(self.p, Pos2::new(x, y), v.step.text.clone(), Voz::Corpo, 12.0, tinta(0.92), larg) + 6.0;
        if let Some(n) = &v.needs {
            for (item, have, need) in n {
                let ok = have >= need;
                txt(self.p, Pos2::new(x, y), Align2::LEFT_TOP, item.data().name.clone(), Voz::Corpo, 11.5, tinta(if ok { 0.6 } else { 1.0 }));
                if ok {
                    estilo::glifo(self.p, Pos2::new(x + 152.0, y + 7.0), 4.5, Glifo::Certo, PRONTO, 1.6);
                } else {
                    txt(self.p, Pos2::new(x + 158.0, y), Align2::RIGHT_TOP, format!("{have}/{need}"), Voz::Dado, 11.5, TINTA);
                }
                y += 18.0;
            }
        } else if let Some(f) = v.progress {
            let total = match v.step.kind {
                spacing_core::rules::data::StepKind::Collect { n, .. } => n,
                _ => 0,
            };
            let at = Pos2::new(x, y + 5.0);
            let num = match v.collected {
                Some(c) => {
                    estilo::contagem(self.p, at, 150.0, c, total, ACENTO);
                    format!("{c}/{total}")
                }
                None => {
                    estilo::regua(self.p, at, 150.0, f as f32, ACENTO);
                    format!("{:.0}%", f * 100.0)
                }
            };
            txt(self.p, Pos2::new(x + 160.0, y + 6.0), Align2::LEFT_CENTER, num, Voz::Dado, 11.5, TINTA);
        }
    }

    /// o ponto do objetivo no mundo: um pino com a distância, ou uma seta na borda quando está fora da tela
    fn pino(&self) {
        let Some(t) = self.g.mission_target() else { return };
        if self.g.base.indoor_view {
            return;
        }
        let pl = self.g.player.pos;
        let dist = spacing_core::js::hypot(t[0] - pl[0], t[2] - pl[2]);
        let topo = Vec3::new(t[0] as f32, t[1] as f32 + 1.6, t[2] as f32);
        // longe da telemetria, da barra e dos botões
        let area = Rect::from_min_max(Pos2::new(48.0, 56.0), Pos2::new(self.tela.width() - 110.0, self.tela.height() - 96.0));
        let rotulo = |at: Pos2, al: Align2| {
            let s = format!("{dist:.0} m");
            let w = estilo::largura(self.p, s.as_str(), Voz::Dado, 12.0);
            let r = al.anchor_size(at, Vec2::new(w + 10.0, 18.0));
            self.p.rect_filled(r, 0.0, veu(0.66));
            txt(self.p, r.center(), Align2::CENTER_CENTER, s, Voz::Dado, 12.0, TINTA);
        };
        match self.projeta(topo).filter(|q| area.contains(*q)) {
            Some(q) => {
                let q = q + Vec2::new(0.0, (self.t * 2.0).sin() as f32 * 2.0);
                self.p.add(egui::Shape::convex_polygon(vec![q, q + Vec2::new(-7.0, -11.0), q + Vec2::new(7.0, -11.0)], ACENTO, Stroke::NONE));
                if dist > 4.0 {
                    rotulo(q - Vec2::new(0.0, 15.0), Align2::CENTER_BOTTOM);
                }
            }
            None => {
                // direção na tela: do centro para o ponto projetado (atrás da câmera, invertido)
                let q = self.g.view_proj * topo.extend(1.0);
                let mut d = Vec2::new(q.x / q.w.abs().max(1e-4) * self.tela.width(), -q.y / q.w.abs().max(1e-4) * self.tela.height());
                if q.w < 0.0 {
                    d = -d;
                }
                let d = if d.length() < 1e-4 { Vec2::new(0.0, -1.0) } else { d.normalized() };
                let ctr = area.center();
                let k = (area.width() * 0.5 / d.x.abs().max(1e-4)).min(area.height() * 0.5 / d.y.abs().max(1e-4));
                let at = ctr + d * k;
                let l = Vec2::new(-d.y, d.x);
                self.p.add(egui::Shape::convex_polygon(vec![at + d * 9.0, at - d * 5.0 + l * 8.0, at - d * 5.0 - l * 8.0], ACENTO, Stroke::NONE));
                rotulo(at - d * 26.0, Align2::CENTER_CENTER);
            }
        }
    }

    /// a barra de itens: uma tira escura com fios entre os espaços; o escolhido tem o traço laranja embaixo
    fn barra(&self) {
        let inv = &self.g.inv;
        let sel = inv.selected();
        let mut topo = self.tela.max.y;
        for b in &self.c.buttons {
            let Button::Slot(i) = b.b else { continue };
            let i = i as usize;
            let r = Rect::from_center_size(self.pt(b.x, b.y), Vec2::splat(b.r * 2.0 / self.ppp));
            topo = r.min.y;
            let on = sel == i;
            self.p.rect_filled(r, 0.0, veu(if on { 0.72 } else { 0.5 }));
            if let Some(st) = inv.slot(i) {
                crate::icons::paint_item(self.p, r.shrink(r.width() * 0.09).translate(Vec2::new(0.0, -2.0)), st.item, Color32::WHITE);
                if st.n > 1 {
                    conta(self.p, r, st.n, TINTA);
                }
            }
            let base = Rect::from_min_max(Pos2::new(r.min.x, r.max.y), Pos2::new(r.max.x, r.max.y + if on { 3.0 } else { 1.0 }));
            self.p.rect_filled(base, 0.0, if on { ACENTO } else { tinta(0.35) });
        }
        // o nome aparece quando a escolha muda e some sozinho
        let Some(item) = inv.selected_item() else { return };
        let id = egui::Id::unique("hud-escolhido");
        let desde = self.p.ctx().data_mut(|d| {
            let v = d.get_temp_mut_or_insert_with(id, || (item, self.t));
            if v.0 != item {
                *v = (item, self.t);
            }
            v.1
        });
        let a = (2.4 - (self.t - desde)).clamp(0.0, 0.4) as f32 / 0.4;
        if a > 0.0 && !self.c.use_visible {
            estilo::legenda(self.p, Pos2::new(self.tela.center().x, topo - 17.0), &item.data().name, 12.5, a);
        }
    }

    /// a ação ao alcance ("Entrar na base"): o único botão branco da tela
    fn acao(&self) {
        let (Some(s), Some(b)) = (&self.g.base.use_label, self.c.buttons.iter().find(|b| b.b == Button::Use)) else { return };
        if !self.c.use_visible || self.c.modal {
            return;
        }
        let w = (estilo::largura(self.p, s.as_str(), Voz::Forte, 15.0) + 44.0).max(132.0);
        // a área de toque acompanha a largura desenhada (lib.rs passa para os controles)
        self.p.ctx().data_mut(|d| d.insert_temp(meia_da_acao(), w * 0.5 * self.ppp));
        let r = Rect::from_center_size(self.pt(b.x, b.y), Vec2::new(w, b.r * 2.0 / self.ppp));
        let on = self.c.pressed(Button::Use);
        self.p.rect_filled(r, 0.0, if on { ACENTO } else { TINTA });
        txt(self.p, r.center(), Align2::CENTER_CENTER, s.as_str(), Voz::Forte, 15.0, NEGRO);
    }

    /// etiqueta da obra da estufa: presa a ela por um fio
    fn obra(&self) {
        let Some((at, pips, next, foot)) = self.g.site_label() else { return };
        let Some(q) = self.projeta(Vec3::new(at[0] as f32, at[1] as f32, at[2] as f32)) else { return };
        let tam = Vec2::new(248.0, 106.0);
        // em cima da obra; se não cabe, embaixo do ponto. Nunca sobre a telemetria, os botões ou as legendas
        let acima = q.y - 24.0 - tam.y > 8.0;
        let x = (q.x - 20.0).clamp(MX + 330.0, (self.tela.width() - 196.0 - tam.x).max(MX + 330.0));
        let r = Rect::from_min_size(Pos2::new(x, if acima { q.y - 24.0 - tam.y } else { (q.y + 24.0).max(12.0) }.min(self.tela.height() - 228.0 - tam.y).max(8.0)), tam);
        let ponta = Pos2::new(q.x.clamp(r.min.x, r.max.x), if q.y > r.center().y { r.max.y } else { r.min.y });
        self.p.line_segment([q, ponta], Stroke::new(1.0, TINTA));
        self.p.circle_filled(q, 2.5, TINTA);
        self.p.rect_filled(r, 0.0, veu(0.74));
        let x = r.min.x + 12.0;
        txt(self.p, Pos2::new(x, r.min.y + 7.0), Align2::LEFT_TOP, "Estufa", Voz::Linha, 17.0, TINTA);
        let feitas = pips.iter().filter(|p| **p).count() as u32;
        txt(self.p, Pos2::new(r.max.x - 12.0, r.min.y + 11.0), Align2::RIGHT_TOP, format!("{feitas}/{}", pips.len()), Voz::Dado, 12.0, TINTA);
        estilo::contagem(self.p, Pos2::new(x, r.min.y + 32.0), r.width() - 24.0, feitas, pips.len() as u32, ACENTO);
        if let Some((nome, custo)) = next {
            txt(self.p, Pos2::new(x, r.min.y + 39.0), Align2::LEFT_TOP, nome, Voz::Corpo, 12.0, TINTA);
            txt(self.p, Pos2::new(x, r.min.y + 56.0), Align2::LEFT_TOP, custo, Voz::Corpo, 11.0, tinta(0.9));
        }
        txt(self.p, Pos2::new(x, r.max.y - 8.0), Align2::LEFT_BOTTOM, foot, Voz::Corpo, 11.0, tinta(0.75));
    }

    /// legendas, embaixo, como no cinema
    fn legendas(&self) {
        let mut y = self.tela.max.y - 142.0;
        for (msg, t) in self.g.toasts.iter().rev() {
            estilo::legenda(self.p, Pos2::new(self.tela.center().x, y), msg, 13.0, t.min(0.4) as f32 / 0.4);
            y -= 29.0;
        }
    }

    /// cartões que atravessam a tela: objetivo cumprido, câmara de ar, a passagem escura do beliche e a morte
    fn cartoes(&self) {
        let (p, cx) = (self.p, self.tela.center().x);
        let h = self.tela.height();
        if let Some((titulo, t)) = &self.g.banner {
            let a = (t.min(0.5) / 0.5) as f32;
            let y = h * 0.4;
            estilo::faixa(p, self.tela, y, 150.0, 0.8 * a);
            espacado(p, Pos2::new(cx, y - 22.0), Align2::CENTER_CENTER, "Objetivo cumprido", Voz::Corpo, 12.0, 0.08, PRONTO.gamma_multiply(a));
            txt(p, Pos2::new(cx, y + 8.0), Align2::CENTER_CENTER, titulo.as_str(), Voz::Leve, 32.0, tinta(a));
        }
        if let Some((titulo, sub, f)) = self.g.base.airlock {
            let y = h * 0.42;
            estilo::faixa(p, self.tela, y, 190.0, 0.86);
            txt(p, Pos2::new(cx, y - 30.0), Align2::CENTER_CENTER, titulo, Voz::Leve, 26.0, TINTA);
            txt(p, Pos2::new(cx, y - 2.0), Align2::CENTER_CENTER, sub, Voz::Corpo, 12.5, tinta(0.8));
            estilo::regua(p, Pos2::new(cx - 130.0, y + 22.0), 260.0, f as f32, TINTA);
            txt(p, Pos2::new(cx, y + 40.0), Align2::CENTER_CENTER, format!("{:.0}%", f * 100.0), Voz::Dado, 13.0, TINTA);
        }
        if let Some(msg) = self.g.base.fade {
            p.rect_filled(self.tela, 0.0, veu(0.94));
            txt(p, self.tela.center(), Align2::CENTER_CENTER, msg, Voz::Leve, 26.0, TINTA);
        }
        if let Some(d) = self.g.death.filter(|d| d.t >= 1.6) {
            let a = ((d.t - 1.6) / 0.8).min(1.0) as f32;
            p.rect_filled(self.tela, 0.0, veu(0.84 * a));
            let y = h * 0.4;
            espacado(p, Pos2::new(cx, y), Align2::CENTER_CENTER, "Sinal perdido", Voz::Leve, 44.0, 0.02, tinta(a));
            txt(p, Pos2::new(cx, y + 40.0), Align2::CENTER_CENTER, Game::death_text(d.cause), Voz::Corpo, 14.0, tinta(0.85 * a));
            if d.lost {
                txt(p, Pos2::new(cx, y + 62.0), Align2::CENTER_CENTER, "Seus itens ficaram onde você caiu.", Voz::Corpo, 12.5, tinta(0.65 * a));
            }
            txt(p, Pos2::new(cx, h - 64.0), Align2::CENTER_CENTER, "Toque para voltar", Voz::Linha, 17.0, ACENTO.gamma_multiply(a));
        }
    }

    /// os botões de toque e o joystick
    fn toque(&self) {
        for b in &self.c.buttons {
            let g = match b.b {
                Button::Slot(_) | Button::Use => continue,
                Button::Map if !self.c.map_visible => continue,
                x if x.de_teste() && !self.c.teste => continue,
                Button::Jump => Glifo::Pular,
                Button::RotL => Glifo::GirarEsq,
                Button::RotR => Glifo::GirarDir,
                Button::ZoomIn => Glifo::Mais,
                Button::ZoomOut => Glifo::Menos,
                Button::Build => Glifo::Construir,
                Button::Close => Glifo::Fechar,
                Button::Menu => Glifo::Pausa,
                Button::Map => Glifo::Mapa,
                Button::Bag => Glifo::Mochila,
                Button::Stats => Glifo::Teste('i'),
                Button::Planet => Glifo::Teste('M'),
                Button::Vsync => Glifo::Teste('V'),
                Button::Meteor => Glifo::Teste('*'),
                Button::Bench => Glifo::Teste('B'),
            };
            if (b.b == Button::Close) != self.c.modal {
                continue;
            }
            let on = self.c.pressed(b.b) || (b.b == Button::Build && self.g.interaction.build_mode);
            estilo::disco(self.p, self.pt(b.x, b.y), b.r / self.ppp, g, on);
        }
        if let Some((ox, oy, x, y)) = self.c.stick() {
            let r = self.c.stick_r / self.ppp;
            self.p.circle(self.pt(ox, oy), r, veu(0.3), Stroke::new(1.0, tinta(0.5)));
            self.p.circle_filled(self.pt(x, y), r * 0.36, TINTA);
        }
    }
}

/// quantidade no canto de um espaço, com a sombra que a separa do ícone
pub fn conta(p: &egui::Painter, r: Rect, n: u32, cor: Color32) {
    let at = r.right_bottom() - Vec2::new(4.0, 2.0);
    for d in [Vec2::new(1.0, 1.0), Vec2::new(-1.0, 0.0), Vec2::new(0.0, -1.0)] {
        txt(p, at + d, Align2::RIGHT_BOTTOM, n.to_string(), Voz::Dado, 11.0, veu(0.8));
    }
    txt(p, at, Align2::RIGHT_BOTTOM, n.to_string(), Voz::Dado, 11.0, cor);
}

/// o medidor do modo de teste e as linhas dos testes
fn medidor(p: &egui::Painter, tela: Rect, info: &HudInfo) {
    let (m, s) = (info.meter, info.stats);
    let mut linhas = Vec::new();
    if info.teste {
        linhas.push(format!("{:.0} FPS  {:.1} ms (pior {:.1})", m.fps, m.ms, m.worst_ms).replace('.', ","));
    }
    if info.teste && info.show_stats {
        let tris = if s.triangles >= 1_000_000 { format!("{:.2} mi", s.triangles as f64 / 1e6) } else { format!("{} mil", s.triangles / 1000) };
        linhas.push(format!("{} chamadas (+{} na sombra) · {} triângulos · {} passadas de pós", s.draws, s.shadow_draws, tris, s.post_passes).replace('.', ","));
        linhas.push(format!("chunks: {} na tela de {} ({} no mundo)", s.chunks_drawn, s.chunks_total, info.chunks));
        linhas.push(format!("{} · cena {}×{} de {}×{} · MSAA {}x · {}", info.backend, info.scene.0, info.scene.1, info.size.0, info.size.1, info.msaa, info.present));
        linhas.push(format!("{} · semente {} · x {:.1} y {:.1} z {:.1}", info.planet, info.seed, info.pos[0], info.pos[1], info.pos[2]));
    }
    linhas.extend(info.bench.iter().cloned());
    if linhas.is_empty() {
        return;
    }
    let larg = linhas.iter().map(|l| estilo::largura(p, l.as_str(), Voz::Dado, 11.0)).fold(0.0, f32::max);
    let r = Rect::from_min_size(Pos2::new(tela.center().x - larg * 0.5, 120.0), Vec2::new(larg, linhas.len() as f32 * 15.0));
    p.rect_filled(r.expand2(Vec2::new(10.0, 6.0)), 0.0, veu(0.7));
    for (i, l) in linhas.iter().enumerate() {
        txt(p, r.min + Vec2::new(0.0, i as f32 * 15.0), Align2::LEFT_TOP, l.as_str(), Voz::Dado, 11.0, TINTA);
    }
}

/// onde fica guardada a meia largura (pixels) do botão de ação
pub fn meia_da_acao() -> egui::Id {
    egui::Id::unique("hud-acao-meia")
}

pub fn draw(ctx: &egui::Context, c: &Controls, info: &HudInfo) -> Vec<UiAction> {
    let mut actions = Vec::new();
    // telas abrem na hora (sem o esmaecer do egui)
    ctx.all_styles_mut(|s| s.animation_time = 0.0);
    let g = info.game;
    match g.screen_open {
        Some(s @ (Screen::Bag | Screen::Station(_))) => crate::items_screen::draw(ctx, g, s, &mut actions),
        Some(Screen::Power) => crate::energia::draw(ctx, g, &mut actions),
        Some(Screen::Map) => crate::map::draw(ctx, g, &mut actions),
        // a pausa é de telas.rs, desenhada pelo App por cima do HUD
        Some(Screen::Menu) | None => {}
    }
    // com uma tela aberta (ou a pausa) o HUD sai de cena
    if g.screen_open.is_some() {
        return actions;
    }
    let ppp = ctx.pixels_per_point();
    let p = ctx.layer_painter(egui::LayerId::background());
    let q = Quadro { p: &p, c, g, ppp, tela: ctx.content_rect(), t: ctx.input(|i| i.time) };
    q.mira();
    if g.death.is_none() {
        q.pino();
        q.obra();
        q.veus();
        q.telemetria();
        q.objetivo();
        q.barra();
        q.acao();
        if c.touched {
            q.toque();
        }
        q.legendas();
    }
    q.cartoes();
    medidor(&p, q.tela, info);
    actions
}
