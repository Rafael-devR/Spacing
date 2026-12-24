//! A linguagem visual do jogo (docs/design/INTERFACE_NATIVA.md): tinta branca sobre o mundo, um só acento (o laranja internacional
//! dos trajes), nenhuma caixa arredondada. O texto que fica sobre o mundo ganha um véu escuro em degradê, como a borda de um quadro
//! de filme. Toda tela usa as cores, as letras, os ícones e as peças daqui; nenhuma inventa as suas.
use egui::{text::LayoutJob, Align2, Color32, FontFamily, FontId, Pos2, Rect, Shape, Stroke, TextFormat, Vec2};

use crate::fontes;

// cores

/// branco quente do texto principal
pub const TINTA: Color32 = Color32::from_rgb(0xF6, 0xF3, 0xEC);
/// preto do espaço
pub const NEGRO: Color32 = Color32::from_rgb(0x07, 0x07, 0x09);
/// laranja internacional: o escolhido e o objetivo, nada mais
pub const ACENTO: Color32 = Color32::from_rgb(0xFF, 0x5B, 0x1F);
/// atenção
pub const AVISO: Color32 = Color32::from_rgb(0xFF, 0xC2, 0x3D);
/// perigo: sempre como bloco cheio, com a tinta por cima
pub const PERIGO: Color32 = Color32::from_rgb(0xD9, 0x1E, 0x18);
/// pronto, pode fazer
pub const PRONTO: Color32 = Color32::from_rgb(0xA6, 0xE3, 0x8F);

/// a tinta com menos força: 0,72 no texto de apoio, 0,45 no apagado, 0,2 nos fios
pub fn tinta(a: f32) -> Color32 {
    TINTA.gamma_multiply(a)
}

/// Véu preto que escurece `a` (0..1) como o olho vê. A tela mistura em espaço linear, onde um preto a 50% quase não aparece sobre
/// o chão claro da Lua; aqui a conta é compensada.
pub fn veu(a: f32) -> Color32 {
    let a = 1.0 - (1.0 - a.clamp(0.0, 1.0)).powf(2.2);
    Color32::from_black_alpha((a * 255.0).round() as u8)
}

// letras

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Voz {
    /// títulos grandes
    Leve,
    /// linhas de menu e nomes
    Linha,
    /// o que precisa saltar
    Forte,
    /// texto corrido e de apoio
    Corpo,
    /// números
    Dado,
}

impl Voz {
    pub fn fonte(self, tam: f32) -> FontId {
        let nome = |n: &str| FontId::new(tam, FontFamily::Name(n.into()));
        match self {
            Voz::Leve => nome(fontes::LEVE),
            Voz::Linha => nome(fontes::LINHA),
            Voz::Forte => nome(fontes::FORTE),
            Voz::Corpo => FontId::proportional(tam),
            Voz::Dado => FontId::monospace(tam),
        }
    }
}

/// escreve e devolve onde ficou
pub fn txt(p: &egui::Painter, pos: Pos2, al: Align2, s: impl Into<String>, voz: Voz, tam: f32, cor: Color32) -> Rect {
    espacado(p, pos, al, s, voz, tam, 0.0, cor)
}

/// o mesmo, com espaço entre as letras (em frações do tamanho)
#[allow(clippy::too_many_arguments)]
pub fn espacado(p: &egui::Painter, pos: Pos2, al: Align2, s: impl Into<String>, voz: Voz, tam: f32, esp: f32, cor: Color32) -> Rect {
    let f = TextFormat { font_id: voz.fonte(tam), extra_letter_spacing: esp * tam, color: cor, ..Default::default() };
    let g = p.layout_job(LayoutJob::single_section(s.into(), f));
    let r = al.anchor_size(pos, g.size());
    p.galley(r.min, g, cor);
    r
}

/// texto com quebra de linha em `larg`; devolve a altura
pub fn paragrafo(p: &egui::Painter, pos: Pos2, s: impl Into<String>, voz: Voz, tam: f32, cor: Color32, larg: f32) -> f32 {
    let f = TextFormat { font_id: voz.fonte(tam), color: cor, line_height: Some(tam * 1.4), ..Default::default() };
    let mut job = LayoutJob::single_section(s.into(), f);
    job.wrap.max_width = larg;
    let g = p.layout_job(job);
    let h = g.size().y;
    p.galley(pos, g, cor);
    h
}

/// quanto um texto ocupa
pub fn largura(p: &egui::Painter, s: impl Into<String>, voz: Voz, tam: f32) -> f32 {
    p.layout_no_wrap(s.into(), voz.fonte(tam), TINTA).size().x
}

// peças

/// degradê entre as quatro pontas (cima-esquerda, cima-direita, baixo-direita, baixo-esquerda)
pub fn degrade(p: &egui::Painter, r: Rect, cores: [Color32; 4]) {
    let mut m = egui::Mesh::default();
    for (q, c) in [r.left_top(), r.right_top(), r.right_bottom(), r.left_bottom()].into_iter().zip(cores) {
        m.colored_vertex(q, c);
    }
    m.add_triangle(0, 1, 2);
    m.add_triangle(0, 2, 3);
    p.add(Shape::mesh(m));
}

/// véu que nasce com força `a` numa borda e some na outra, em curva suave. `lado`: de onde ele vem.
pub fn sombra(p: &egui::Painter, r: Rect, a: f32, lado: egui::Direction) {
    use egui::Direction as D;
    const N: usize = 10;
    let cor = |k: usize| {
        let t = 1.0 - k as f32 / N as f32;
        veu(a * t * t * (3.0 - 2.0 * t))
    };
    for k in 0..N {
        let (a0, a1) = (k as f32 / N as f32, (k + 1) as f32 / N as f32);
        let (c0, c1) = (cor(k), cor(k + 1));
        let (w, h) = (r.width(), r.height());
        let (q, cs) = match lado {
            D::TopDown => (Rect::from_min_max(r.min + Vec2::new(0.0, a0 * h), Pos2::new(r.max.x, r.min.y + a1 * h)), [c0, c0, c1, c1]),
            D::BottomUp => (Rect::from_min_max(Pos2::new(r.min.x, r.max.y - a1 * h), r.max - Vec2::new(0.0, a0 * h)), [c1, c1, c0, c0]),
            D::LeftToRight => (Rect::from_min_max(r.min + Vec2::new(a0 * w, 0.0), Pos2::new(r.min.x + a1 * w, r.max.y)), [c0, c1, c1, c0]),
            D::RightToLeft => (Rect::from_min_max(Pos2::new(r.max.x - a1 * w, r.min.y), r.max - Vec2::new(a0 * w, 0.0)), [c1, c0, c0, c1]),
        };
        degrade(p, q, cs);
    }
}

/// véu de canto: mais forte em cima à esquerda, some para a direita e para baixo (sem borda visível)
pub fn sombra_de_canto(p: &egui::Painter, r: Rect, a: f32) {
    const N: usize = 12;
    let suave = |t: f32| t * t * (3.0 - 2.0 * t);
    let mut m = egui::Mesh::default();
    for j in 0..=N {
        for i in 0..=N {
            let (x, y) = (i as f32 / N as f32, j as f32 / N as f32);
            m.colored_vertex(r.min + Vec2::new(x * r.width(), y * r.height()), veu(a * suave(1.0 - x) * suave(1.0 - y * y)));
        }
    }
    let k = N as u32 + 1;
    for j in 0..N as u32 {
        for i in 0..N as u32 {
            let q = j * k + i;
            m.add_triangle(q, q + 1, q + k + 1);
            m.add_triangle(q, q + k + 1, q + k);
        }
    }
    p.add(Shape::mesh(m));
}

/// faixa escura que atravessa a tela e some em cima e embaixo (cartões de título)
pub fn faixa(p: &egui::Painter, larg: Rect, cy: f32, h: f32, a: f32) {
    let r = Rect::from_min_max(Pos2::new(larg.min.x, cy - h * 0.5), Pos2::new(larg.max.x, cy));
    sombra(p, r, a, egui::Direction::BottomUp);
    sombra(p, r.translate(Vec2::new(0.0, h * 0.5)), a, egui::Direction::TopDown);
}

/// fio horizontal
pub fn fio(p: &egui::Painter, x0: f32, x1: f32, y: f32, a: f32) {
    p.line_segment([Pos2::new(x0, y), Pos2::new(x1, y)], Stroke::new(1.0, tinta(a)));
}

/// régua de medida: um fio apagado e, por cima, a parte cheia (0..1)
pub fn regua(p: &egui::Painter, pos: Pos2, larg: f32, v: f32, cor: Color32) {
    let r = Rect::from_min_size(pos, Vec2::new(larg, 2.0));
    p.rect_filled(r, 0.0, tinta(0.34));
    p.rect_filled(Rect::from_min_size(r.min, Vec2::new(larg * v.clamp(0.0, 1.0), 2.0)), 0.0, cor);
}

/// Contagem: um traço por unidade (até 12); acima disso, uma régua
pub fn contagem(p: &egui::Painter, pos: Pos2, larg: f32, feito: u32, total: u32, cor: Color32) {
    if total == 0 || total > 12 {
        regua(p, pos, larg, feito as f32 / total.max(1) as f32, cor);
        return;
    }
    let vao = 3.0;
    let w = (larg - vao * (total - 1) as f32) / total as f32;
    for i in 0..total {
        let r = Rect::from_min_size(pos + Vec2::new(i as f32 * (w + vao), 0.0), Vec2::new(w, 2.0));
        p.rect_filled(r, 0.0, if i < feito { cor } else { tinta(0.4) });
    }
}

/// legenda de filme: texto sobre uma tarja justa
pub fn legenda(p: &egui::Painter, centro: Pos2, s: &str, tam: f32, alfa: f32) -> Rect {
    let g = p.layout_no_wrap(s.to_owned(), Voz::Corpo.fonte(tam), tinta(alfa));
    let r = Rect::from_center_size(centro, g.size());
    p.rect_filled(r.expand2(Vec2::new(10.0, 5.0)), 0.0, veu(0.74 * alfa));
    p.galley(r.min, g, TINTA);
    r
}

/// Botão de toque: disco escuro com o ícone. Apertado ou ligado, inverte (branco com ícone preto).
pub fn disco(p: &egui::Painter, c: Pos2, r: f32, g: Glifo, invertido: bool) {
    if invertido {
        p.circle_filled(c, r, TINTA);
        glifo(p, c, r * 0.42, g, NEGRO, 2.0);
    } else {
        p.circle(c, r, veu(0.5), Stroke::new(1.0, tinta(0.3)));
        glifo(p, c, r * 0.42, g, TINTA, 1.8);
    }
}

/// Botão com texto: retângulo reto. `cheio` = a ação principal (branco com texto preto).
pub fn botao(ui: &mut egui::Ui, id: egui::Id, r: Rect, s: &str, ligado: bool, cheio: bool) -> bool {
    let resp = ui.interact(r, id, if ligado { egui::Sense::click() } else { egui::Sense::hover() });
    let p = ui.painter();
    let baixo = ligado && resp.is_pointer_button_down_on();
    let (fundo, cor) = match (ligado, cheio) {
        (true, true) => (if baixo { ACENTO } else { TINTA }, NEGRO),
        (true, false) => (tinta(if baixo { 0.35 } else { 0.12 }), TINTA),
        (false, _) => (tinta(0.05), tinta(0.42)),
    };
    p.rect_filled(r, 0.0, fundo);
    txt(p, r.center(), Align2::CENTER_CENTER, s, if cheio { Voz::Forte } else { Voz::Linha }, 14.0, cor);
    resp.clicked()
}

/// ícone que se toca (área de pelo menos 44 pontos)
pub fn botao_glifo(ui: &mut egui::Ui, id: egui::Id, c: Pos2, g: Glifo) -> bool {
    let resp = ui.interact(Rect::from_center_size(c, Vec2::splat(44.0)), id, egui::Sense::click());
    let cor = if resp.is_pointer_button_down_on() { ACENTO } else { TINTA };
    glifo(ui.painter(), c, 8.0, g, cor, 1.8);
    resp.clicked()
}

/// Tela que cobre o jogo (mochila, estação, energia, mapa): o fundo quase preto, o nome e o ícone de fechar onde o toque o espera
/// (`Button::Close` em controls.rs).
pub fn folha(p: &egui::Painter, tela: Rect, nome: &str, a: f32) {
    p.rect_filled(tela, 0.0, veu(a));
    txt(p, tela.min + Vec2::new(28.0, 14.0), Align2::LEFT_TOP, nome, Voz::Leve, 30.0, TINTA);
    glifo(p, Pos2::new(tela.max.x - 48.0, tela.min.y + 40.0), 8.0, Glifo::Fechar, TINTA, 1.8);
}

// ícones

/// os ícones de traço da interface (desenhados aqui: nenhuma letra faz papel de ícone)
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Glifo {
    Pular,
    GirarEsq,
    GirarDir,
    Mais,
    Menos,
    Construir,
    Pausa,
    Mapa,
    Mochila,
    Fechar,
    Voltar,
    Andar,
    Minerar,
    Item,
    Certo,
    Info,
    Teste(char),
}

/// desenha o ícone numa caixa de lado 2·`r` centrada em `c`
pub fn glifo(p: &egui::Painter, c: Pos2, r: f32, g: Glifo, cor: Color32, esp: f32) {
    let st = Stroke::new(esp, cor);
    let q = |x: f32, y: f32| c + Vec2::new(x * r, y * r);
    let linha = |pts: &[(f32, f32)]| {
        p.add(Shape::line(pts.iter().map(|&(x, y)| q(x, y)).collect(), st));
    };
    let arco = |cx: f32, cy: f32, raio: f32, a0: f32, a1: f32| -> Vec<(f32, f32)> {
        (0..=20).map(|i| (a0 + (a1 - a0) * i as f32 / 20.0).to_radians()).map(|a| (cx + a.cos() * raio, cy + a.sin() * raio)).collect()
    };
    match g {
        Glifo::Pular => {
            linha(&[(-0.85, 0.1), (0.0, -0.75), (0.85, 0.1)]);
            linha(&[(-0.85, 0.8), (0.0, -0.05), (0.85, 0.8)]);
        }
        Glifo::GirarEsq | Glifo::GirarDir => {
            // um arco em volta de um ponto, com a ponta de seta no fim
            let s = if g == Glifo::GirarDir { 1.0 } else { -1.0 };
            let pts: Vec<_> = arco(0.0, 0.1, 0.9, -200.0, 20.0).into_iter().map(|(x, y)| (x * s, y)).collect();
            linha(&pts);
            let (x, y) = pts[pts.len() - 1];
            linha(&[(x - 0.5 * s, y - 0.32), (x, y + 0.12), (x + 0.36 * s, y - 0.44)]);
            p.circle_filled(q(0.0, 0.1), esp * 0.9, cor);
        }
        Glifo::Mais => {
            linha(&[(-0.8, 0.0), (0.8, 0.0)]);
            linha(&[(0.0, -0.8), (0.0, 0.8)]);
        }
        Glifo::Menos => linha(&[(-0.8, 0.0), (0.8, 0.0)]),
        Glifo::Construir | Glifo::Item => {
            // um bloco visto de quina, como no mundo
            linha(&[(0.0, -1.0), (0.9, -0.5), (0.9, 0.5), (0.0, 1.0), (-0.9, 0.5), (-0.9, -0.5), (0.0, -1.0), (0.9, -0.5)]);
            linha(&[(-0.9, -0.5), (0.0, 0.0), (0.9, -0.5)]);
            linha(&[(0.0, 0.0), (0.0, 1.0)]);
        }
        Glifo::Pausa => {
            for x in [-0.38, 0.38] {
                linha(&[(x, -0.75), (x, 0.75)]);
            }
        }
        Glifo::Mapa => {
            // curvas de nível e o ponto de quem olha
            linha(&[(-1.0, -0.7), (-0.33, -0.95), (0.33, -0.7), (1.0, -0.95), (1.0, 0.7), (0.33, 0.95), (-0.33, 0.7), (-1.0, 0.95), (-1.0, -0.7), (-0.33, -0.95)]);
            linha(&[(-0.33, -0.95), (-0.33, 0.7)]);
            linha(&[(0.33, -0.7), (0.33, 0.95)]);
        }
        Glifo::Mochila => {
            // a mochila de suporte de vida do traje
            linha(&[(-0.4, -1.0), (0.4, -1.0), (0.75, -0.65), (0.75, 1.0), (-0.75, 1.0), (-0.75, -0.65), (-0.4, -1.0), (0.4, -1.0)]);
            linha(&[(-0.75, 0.15), (0.75, 0.15)]);
            linha(&[(-0.25, -0.45), (0.25, -0.45)]);
        }
        Glifo::Fechar => {
            linha(&[(-0.75, -0.75), (0.75, 0.75)]);
            linha(&[(-0.75, 0.75), (0.75, -0.75)]);
        }
        Glifo::Voltar => linha(&[(0.4, -0.9), (-0.5, 0.0), (0.4, 0.9)]),
        Glifo::Andar => {
            p.circle_stroke(c, r, st);
            p.circle_filled(q(0.3, -0.3), r * 0.36, cor);
        }
        Glifo::Minerar => {
            for a in [0.0f32, 90.0, 180.0, 270.0] {
                let (s, k) = a.to_radians().sin_cos();
                linha(&[(k * 0.55, s * 0.55), (k, s)]);
            }
            p.circle_stroke(c, r * 0.72, st);
            p.circle_filled(c, esp * 0.9, cor);
        }
        Glifo::Certo => linha(&[(-0.8, 0.05), (-0.2, 0.65), (0.85, -0.6)]),
        Glifo::Info => {
            linha(&[(0.0, -0.1), (0.0, 0.9)]);
            p.circle_filled(q(0.0, -0.7), esp * 0.8, cor);
        }
        Glifo::Teste(ch) => {
            txt(p, c, Align2::CENTER_CENTER, ch, Voz::Dado, r * 1.5, cor);
        }
    }
}

// logotipo

/// O nome do jogo num traço só, fino e de espessura igual, com os cantos em curva. `pos` é o canto de cima à esquerda, `h`
/// a altura das letras; devolve a largura.
pub fn logotipo(p: &egui::Painter, pos: Pos2, h: f32, cor: Color32) -> f32 {
    /// raio dos cantos e meia espessura, em frações da altura
    const R: f32 = 0.25;
    const E: f32 = 0.115;
    // cada letra: largura da linha do meio e os pontos do traço, com x em 0..largura e y em 0..1
    let canto = |v: &mut Vec<(f32, f32)>, cx: f32, cy: f32, a0: f32, a1: f32| {
        for i in 0..=14 {
            let a = (a0 + (a1 - a0) * i as f32 / 14.0).to_radians();
            v.push((cx + a.cos() * R, cy + a.sin() * R));
        }
    };
    let curva = |v: &mut Vec<(f32, f32)>, a: (f32, f32), m: (f32, f32), b: (f32, f32)| {
        for i in 0..=14 {
            let t = i as f32 / 14.0;
            let k = 1.0 - t;
            v.push((k * k * a.0 + 2.0 * k * t * m.0 + t * t * b.0, k * k * a.1 + 2.0 * k * t * m.1 + t * t * b.1));
        }
    };
    let letra = |ch: char| -> (f32, Vec<(f32, f32)>) {
        let mut v = Vec::new();
        let w = 0.68;
        match ch {
            'S' => {
                v.push((w, 0.0));
                canto(&mut v, R, R, -90.0, -270.0);
                canto(&mut v, w - R, 1.0 - R, -90.0, 90.0);
                v.push((0.0, 1.0));
            }
            'P' => {
                v.push((0.0, 1.0));
                canto(&mut v, R, R, 180.0, 270.0);
                let r2 = 0.29;
                for i in 0..=18 {
                    let a = (-90.0 + 180.0 * i as f32 / 18.0f32).to_radians();
                    v.push((w - r2 + a.cos() * r2, r2 + a.sin() * r2));
                }
                v.push((0.26, 0.58));
            }
            'A' => {
                let w = 0.86;
                // as pernas passam da base e o recorte as corta retas
                v.push((-0.08, 1.2));
                curva(&mut v, (w * 0.5 - 0.09, 0.13), (w * 0.5, -0.1), (w * 0.5 + 0.09, 0.13));
                v.push((w + 0.08, 1.2));
                return (w, v);
            }
            'C' | 'G' => {
                v.push((w, 0.0));
                canto(&mut v, R, R, -90.0, -180.0);
                canto(&mut v, R, 1.0 - R, 180.0, 90.0);
                if ch == 'G' {
                    canto(&mut v, w - R, 1.0 - R, 90.0, 0.0);
                    v.push((w, 0.52));
                    v.push((w * 0.52, 0.52));
                } else {
                    v.push((w, 1.0));
                }
            }
            'N' => {
                let w = 0.76;
                v.push((0.0, 1.0));
                curva(&mut v, (0.0, 0.2), (0.0, -0.1), (0.2, 0.13));
                curva(&mut v, (w - 0.2, 0.87), (w, 1.1), (w, 0.8));
                v.push((w, 0.0));
                return (w, v);
            }
            _ => return (0.0, vec![(0.0, -E * 0.5), (0.0, 1.0 + E * 0.5)]),
        }
        (w, v)
    };
    // a linha do meio fica recuada meia espessura, para o contorno caber em `h`
    let (e, u) = (E * h, h * (1.0 - E));
    let mut x = pos.x + e * 0.5;
    let y0 = pos.y + e * 0.5;
    let vao = 0.4 * h;
    let p = &p.with_clip_rect(p.clip_rect().intersect(Rect::from_min_max(Pos2::new(p.clip_rect().min.x, pos.y - 1.0), Pos2::new(p.clip_rect().max.x, pos.y + h))));
    for ch in "SPACING".chars() {
        let (w, pts) = letra(ch);
        let pts: Vec<Pos2> = pts.into_iter().map(|(a, b)| Pos2::new(x + a * u, y0 + b * u)).collect();
        p.add(Shape::line(sem_repetidos(pts), Stroke::new(e, cor)));
        x += w * u + vao;
    }
    x - vao + e * 0.5 - pos.x
}

/// pontos repetidos (o fim de uma curva é o começo da outra) estragam as juntas do traço
fn sem_repetidos(mut v: Vec<Pos2>) -> Vec<Pos2> {
    v.dedup_by(|a, b| a.distance(*b) < 0.05);
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn veu_escurece_como_o_olho_ve() {
        assert_eq!(veu(0.0).a(), 0);
        assert_eq!(veu(1.0).a(), 255);
        // meio escuro para o olho pede bem mais que metade em espaço linear
        assert!(veu(0.5).a() > 190);
    }
}
