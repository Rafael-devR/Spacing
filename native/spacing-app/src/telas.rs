//! As telas de menu (docs/design/INTERFACE_NATIVA.md): título, configurações, pausa, controles e carregamento. O fundo é sempre o
//! mundo de verdade (no título, uma tomada de cinema em `vitrine.rs`; na pausa, o jogo parado): aqui entram só o véu, as linhas de
//! texto e o traço laranja da linha escolhida. As telas desenham e devolvem o que o jogador escolheu; quem aplica é o `App` (lib.rs).
use egui::{Align2, Id, Pos2, Rect, Sense, Shape, Stroke, Vec2};
use spacing_core::planet::{planet, PlanetId};

use crate::estilo::{self, espacado, tinta, txt, veu, Glifo, Voz, ACENTO, NEGRO, TINTA};
use crate::prefs::Prefs;

/// teclas de navegação de um quadro (computador; no celular só há toque)
#[derive(Clone, Copy, Debug, Default)]
pub struct Nav {
    pub up: bool,
    pub down: bool,
    pub left: bool,
    pub right: bool,
    pub ok: bool,
    pub back: bool,
}

impl Nav {
    /// uma tecla apertada (o mesmo nome que `Controls::key` recebe)
    pub fn key(&mut self, name: &str) {
        match name.to_lowercase().as_str() {
            "arrowup" | "w" => self.up = true,
            "arrowdown" | "s" => self.down = true,
            "arrowleft" | "a" => self.left = true,
            "arrowright" | "d" => self.right = true,
            "enter" | " " => self.ok = true,
            "escape" | "p" => self.back = true,
            _ => {}
        }
    }
}

/// em que página do menu o jogador está (o título e a pausa abrem as mesmas configurações; a pausa abre os controles)
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Pagina {
    #[default]
    Principal,
    Config,
    Controles,
}

/// o estado das telas de menu entre um quadro e outro
#[derive(Clone, Copy, Debug, Default)]
pub struct Menus {
    pub pagina: Pagina,
    /// a linha escolhida na página principal e nas configurações
    pub sel: usize,
    pub sel_cfg: usize,
    /// "Novo jogo" com salvamento pede um segundo toque dentro deste tempo (s)
    pub confirmar: f64,
    /// a pausa mostra "salvo" (ou que não deu) na linha Salvar por este tempo (s)
    pub salvo: f64,
    pub salvo_ok: bool,
}

/// a tela em pontos do egui e a escala da referência de 844×390
#[derive(Clone, Copy)]
struct Tela {
    r: Rect,
    u: f32,
}

impl Tela {
    fn de(ctx: &egui::Context) -> Self {
        let r = ctx.content_rect();
        Self { r, u: (r.width() / 844.0).min(r.height() / 390.0).max(0.1) }
    }
    fn x(&self, x: f32) -> f32 {
        self.r.left() + x * self.u
    }
    fn y(&self, y: f32) -> f32 {
        self.r.top() + y * self.u
    }
    fn d(&self, v: f32) -> f32 {
        v * self.u
    }
}

/// a tela inteira, por cima do HUD e do mundo
fn tela_cheia(ctx: &egui::Context, nome: &'static str, f: impl FnOnce(&mut egui::Ui, &Tela)) {
    let t = Tela::de(ctx);
    egui::Area::new(Id::unique(nome)).order(egui::Order::Foreground).fixed_pos(t.r.min).movable(false).fade_in(false).show(ctx, |ui| {
        ui.set_min_size(t.r.size());
        f(ui, &t);
    });
}

/// véu dos menus: o mundo todo um pouco mais escuro e a esquerda, onde fica o texto, quase preta
fn fundo(p: &egui::Painter, r: Rect, geral: f32) {
    p.rect_filled(r, 0.0, veu(geral));
    estilo::sombra(p, Rect::from_min_size(r.min, Vec2::new(r.width() * 0.72, r.height())), 0.9, egui::Direction::LeftToRight);
}

/// margem esquerda dos menus e recuo do texto depois do traço (na referência de 844×390)
const X: f32 = 44.0;
const RECUO: f32 = 26.0;

/// seta fina de escolha; `x` é o meio dela
fn seta(p: &egui::Painter, x: f32, cy: f32, u: f32, direita: bool) {
    let s = if direita { 1.0 } else { -1.0 };
    let pts = vec![Pos2::new(x - 2.5 * u * s, cy - 5.0 * u), Pos2::new(x + 2.5 * u * s, cy), Pos2::new(x - 2.5 * u * s, cy + 5.0 * u)];
    p.add(Shape::line(pts, Stroke::new(1.5 * u, tinta(0.7))));
}

/// o que aparece à direita de uma linha
enum Valor<'a> {
    Nada,
    /// informação de apoio ("Lua, há 2 min")
    Meta(&'a str),
    /// um pedido de confirmação, em destaque
    Aviso(&'a str),
    /// uma escolha entre opções: ‹ valor ›
    Escolha(&'a str),
    /// ligado ou desligado
    Chave(bool),
}

/// Uma linha de menu: o traço da escolhida, o nome e o valor à direita. Devolve a resposta do toque.
#[allow(clippy::too_many_arguments)]
fn linha(ui: &mut egui::Ui, t: &Tela, id: Id, y: f32, w: f32, h: f32, fonte: f32, rotulo: &str, valor: Valor, sel: bool) -> egui::Response {
    let u = t.u;
    let rect = Rect::from_min_size(Pos2::new(t.x(X), t.y(y)), Vec2::new(t.d(w), t.d(h)));
    let resp = ui.interact(rect, id, Sense::click());
    let baixo = resp.is_pointer_button_down_on();
    let p = ui.painter();
    let cy = rect.center().y;
    if sel {
        p.rect_filled(Rect::from_center_size(Pos2::new(rect.left() + 8.0 * u, cy + 1.0 * u), Vec2::new(16.0 * u, 2.0 * u)), 0.0, ACENTO);
    }
    let cor = if baixo { ACENTO } else if sel { TINTA } else { tinta(0.74) };
    let nome = txt(p, Pos2::new(rect.left() + RECUO * u, cy), Align2::LEFT_CENTER, rotulo, Voz::Linha, fonte * u, cor);
    let dir = rect.right();
    match valor {
        Valor::Nada => {}
        Valor::Meta(s) => {
            txt(p, Pos2::new(nome.right() + 14.0 * u, cy + 1.5 * u), Align2::LEFT_CENTER, s, Voz::Corpo, 12.0 * u, tinta(0.62));
        }
        Valor::Aviso(s) => {
            txt(p, Pos2::new(nome.right() + 14.0 * u, cy + 1.5 * u), Align2::LEFT_CENTER, s, Voz::Corpo, 12.0 * u, ACENTO);
        }
        Valor::Escolha(s) => {
            // as setas ficam paradas; o valor troca entre elas
            let (a, b) = (dir - 132.0 * u, dir - 4.0 * u);
            seta(p, a, cy, u, false);
            seta(p, b, cy, u, true);
            txt(p, Pos2::new((a + b) * 0.5, cy), Align2::CENTER_CENTER, s, Voz::Linha, 16.0 * u, TINTA);
        }
        Valor::Chave(on) => {
            // um trilho com o ponto na ponta: à direita e cheio = ligado
            let r = Rect::from_center_size(Pos2::new(dir - 14.0 * u, cy), Vec2::new(28.0 * u, 2.0 * u));
            p.rect_filled(r, 0.0, tinta(if on { 0.9 } else { 0.35 }));
            let c = Pos2::new(if on { r.right() - 5.0 * u } else { r.left() + 5.0 * u }, cy);
            p.circle(c, 5.5 * u, if on { TINTA } else { NEGRO }, Stroke::new(1.5 * u, tinta(if on { 1.0 } else { 0.6 })));
            txt(p, Pos2::new(r.left() - 12.0 * u, cy), Align2::RIGHT_CENTER, if on { "Ligado" } else { "Desligado" }, Voz::Linha, 16.0 * u, tinta(if on { 1.0 } else { 0.62 }));
        }
    }
    resp
}

fn titulo_da_tela(p: &egui::Painter, t: &Tela, s: &str) {
    txt(p, Pos2::new(t.x(X), t.y(26.0)), Align2::LEFT_TOP, s, Voz::Leve, t.d(34.0), TINTA);
}

/// cima/baixo andam pela lista (dando a volta)
fn navegar(sel: &mut usize, n: usize, nav: &Nav) {
    if n == 0 {
        return;
    }
    *sel = (*sel).min(n - 1);
    if nav.up {
        *sel = (*sel + n - 1) % n;
    }
    if nav.down {
        *sel = (*sel + 1) % n;
    }
}

/// há quanto tempo foi o salvamento, curto ("agora", "2 min", "3 h", "5 d")
pub fn idade(segundos: f64) -> String {
    let s = segundos.max(0.0);
    if s < 60.0 {
        "agora".into()
    } else if s < 3600.0 {
        format!("{:.0} min", (s / 60.0).floor())
    } else if s < 86400.0 {
        format!("{:.0} h", (s / 3600.0).floor())
    } else {
        format!("{:.0} d", (s / 86400.0).floor())
    }
}

// título

pub struct TituloInfo {
    pub planeta: PlanetId,
    /// há quantos segundos o salvamento deste planeta foi gravado (None = não há salvamento)
    pub salvo: Option<f64>,
    /// modo de teste: a linha que troca de planeta aparece
    pub teste: bool,
    /// a tomada 3D do fundo entra do preto (0..1)
    pub entrada: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TituloAcao {
    Continuar,
    NovoJogo,
    TrocarPlaneta,
    Config,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum LinhaTitulo {
    Continuar,
    Novo,
    Planeta,
    Config,
}

pub fn titulo(ctx: &egui::Context, info: &TituloInfo, m: &mut Menus, nav: &Nav, dt: f64) -> Option<TituloAcao> {
    m.confirmar = (m.confirmar - dt).max(0.0);
    let mut linhas = Vec::new();
    if info.salvo.is_some() {
        linhas.push(LinhaTitulo::Continuar);
    }
    linhas.push(LinhaTitulo::Novo);
    if info.teste {
        linhas.push(LinhaTitulo::Planeta);
    }
    linhas.push(LinhaTitulo::Config);
    navegar(&mut m.sel, linhas.len(), nav);
    let nome = planet(info.planeta).name;
    let meta = info.salvo.map(|s| match idade(s) {
        a if a == "agora" => format!("{nome}, agora"),
        a => format!("{nome}, há {a}"),
    }).unwrap_or_default();
    let mut acao = None;
    tela_cheia(ctx, "tela-titulo", |ui, t| {
        let p = ui.painter().clone();
        p.rect_filled(t.r, 0.0, NEGRO.gamma_multiply(1.0 - info.entrada));
        // só o canto do texto escurece: o resto do quadro é do mundo
        estilo::sombra(&p, Rect::from_min_size(t.r.min, Vec2::new(t.r.width() * 0.6, t.r.height())), 0.72, egui::Direction::LeftToRight);
        estilo::logotipo(&p, Pos2::new(t.x(X), t.y(48.0)), t.d(46.0), TINTA);
        // o lugar da tomada, como a legenda de uma foto de missão, e a versão
        let lugar = planet(info.planeta).region.split_once(" · ").map_or(planet(info.planeta).region, |x| x.1);
        let versao = format!("v{}", env!("CARGO_PKG_VERSION"));
        estilo::sombra(&p, Rect::from_min_max(Pos2::new(t.r.left(), t.r.bottom() - t.d(70.0)), t.r.max), 0.6, egui::Direction::BottomUp);
        txt(&p, Pos2::new(t.x(X), t.y(108.0)), Align2::LEFT_TOP, format!("{lugar}, {nome}"), Voz::Corpo, t.d(13.0), tinta(0.8));
        txt(&p, Pos2::new(t.r.right() - t.d(28.0), t.r.bottom() - t.d(18.0)), Align2::RIGHT_BOTTOM, versao, Voz::Corpo, t.d(11.0), tinta(0.7));
        let y0 = 352.0 - 40.0 * linhas.len() as f32;
        for (i, l) in linhas.iter().enumerate() {
            let sel = m.sel == i;
            let (rotulo, valor) = match l {
                LinhaTitulo::Continuar => ("Continuar missão", Valor::Meta(&meta)),
                LinhaTitulo::Novo if m.confirmar > 0.0 => ("Novo jogo", Valor::Aviso("Apaga o progresso. Toque de novo")),
                LinhaTitulo::Novo => ("Novo jogo", Valor::Nada),
                LinhaTitulo::Planeta => ("Planeta", Valor::Escolha(nome)),
                LinhaTitulo::Config => ("Configurações", Valor::Nada),
            };
            let resp = linha(ui, t, Id::unique(("titulo", i)), y0 + 40.0 * i as f32, 300.0, 40.0, 23.0, rotulo, valor, sel);
            if resp.hovered() {
                m.sel = i;
            }
            let lado = sel && *l == LinhaTitulo::Planeta && (nav.left || nav.right);
            if !(resp.clicked() || (sel && nav.ok) || lado) {
                continue;
            }
            acao = match l {
                LinhaTitulo::Continuar => Some(TituloAcao::Continuar),
                // com salvamento, o jogo novo apaga o progresso deste planeta: pede um segundo toque
                LinhaTitulo::Novo if info.salvo.is_some() && m.confirmar <= 0.0 => {
                    m.confirmar = 4.0;
                    None
                }
                LinhaTitulo::Novo => Some(TituloAcao::NovoJogo),
                LinhaTitulo::Planeta => Some(TituloAcao::TrocarPlaneta),
                LinhaTitulo::Config => Some(TituloAcao::Config),
            };
        }
    });
    acao
}

// configurações

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CfgAcao {
    /// uma preferência mudou: gravar e aplicar
    Mudou,
    Voltar,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum LinhaCfg {
    Graficos,
    Som,
    Vibracao,
    Tremor,
    Mira,
    TelaCheia,
    Teste,
    Voltar,
}

pub fn config(ctx: &egui::Context, prefs: &mut Prefs, m: &mut Menus, nav: &Nav, entrada: f32) -> Option<CfgAcao> {
    let mut linhas = vec![LinhaCfg::Graficos, LinhaCfg::Som, LinhaCfg::Vibracao, LinhaCfg::Tremor, LinhaCfg::Mira];
    // no celular o jogo já ocupa a tela toda
    if !cfg!(target_os = "android") {
        linhas.push(LinhaCfg::TelaCheia);
    }
    linhas.push(LinhaCfg::Teste);
    linhas.push(LinhaCfg::Voltar);
    navegar(&mut m.sel_cfg, linhas.len(), nav);
    if nav.back {
        return Some(CfgAcao::Voltar);
    }
    let mut acao = None;
    tela_cheia(ctx, "tela-config", |ui, t| {
        let p = ui.painter().clone();
        // aberta no título antes de o mundo aparecer: ele clareia por trás, como na página principal
        if entrada < 1.0 {
            p.rect_filled(t.r, 0.0, estilo::veu(1.0 - entrada));
        }
        fundo(&p, t.r, 0.6);
        titulo_da_tela(&p, t, "Configurações");
        // todas as linhas cabem até a margem de baixo, com ou sem a da tela cheia
        let passo_y = (270.0 / linhas.len() as f32).min(36.0);
        let mut y = 88.0;
        for (i, l) in linhas.iter().enumerate() {
            if *l == LinhaCfg::Voltar {
                y += 10.0;
            }
            let sel = m.sel_cfg == i;
            let mira = if prefs.mira_acima { "Acima do dedo" } else { "No dedo" };
            let (rotulo, valor) = match l {
                LinhaCfg::Graficos => ("Gráficos", Valor::Escolha(prefs.qualidade.nome())),
                LinhaCfg::Som => ("Som", Valor::Chave(prefs.som)),
                LinhaCfg::Vibracao => ("Vibração", Valor::Chave(prefs.vibracao)),
                LinhaCfg::Tremor => ("Tremor de tela", Valor::Escolha(prefs.tremor.nome())),
                LinhaCfg::Mira => ("Mira ao segurar", Valor::Escolha(mira)),
                LinhaCfg::TelaCheia => ("Tela cheia", Valor::Chave(prefs.tela_cheia)),
                LinhaCfg::Teste => ("Modo de teste", Valor::Chave(prefs.teste)),
                LinhaCfg::Voltar => ("Voltar", Valor::Nada),
            };
            let resp = linha(ui, t, Id::unique(("config", i)), y, 430.0, passo_y, 18.0, rotulo, valor, sel);
            y += passo_y;
            if resp.hovered() {
                m.sel_cfg = i;
            }
            // tocar avança a escolha; no teclado, esquerda e direita andam para os dois lados
            let passo = if resp.clicked() || (sel && nav.ok) || (sel && nav.right) {
                1
            } else if sel && nav.left {
                -1
            } else {
                continue;
            };
            match l {
                LinhaCfg::Graficos => prefs.qualidade = prefs.qualidade.passo(passo),
                LinhaCfg::Som => prefs.som = !prefs.som,
                LinhaCfg::Vibracao => prefs.vibracao = !prefs.vibracao,
                LinhaCfg::Tremor => prefs.tremor = prefs.tremor.passo(passo),
                LinhaCfg::Mira => prefs.mira_acima = !prefs.mira_acima,
                LinhaCfg::TelaCheia => prefs.tela_cheia = !prefs.tela_cheia,
                LinhaCfg::Teste => prefs.teste = !prefs.teste,
                LinhaCfg::Voltar => {
                    if passo == 1 && !nav.right {
                        acao = Some(CfgAcao::Voltar);
                    }
                    continue;
                }
            }
            acao = Some(CfgAcao::Mudou);
        }
    });
    acao
}

// pausa

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PausaAcao {
    Continuar,
    Salvar,
    Config,
    Controles,
    Teste,
    Sair,
}

pub fn pausa(ctx: &egui::Context, onde: PlanetId, m: &mut Menus, nav: &Nav, dt: f64) -> Option<PausaAcao> {
    m.salvo = (m.salvo - dt).max(0.0);
    const LINHAS: [(&str, PausaAcao); 6] = [
        ("Continuar", PausaAcao::Continuar),
        ("Salvar", PausaAcao::Salvar),
        ("Configurações", PausaAcao::Config),
        ("Controles", PausaAcao::Controles),
        ("Teste de desempenho", PausaAcao::Teste),
        ("Sair para o título", PausaAcao::Sair),
    ];
    navegar(&mut m.sel, LINHAS.len(), nav);
    if nav.back {
        return Some(PausaAcao::Continuar);
    }
    let mut acao = None;
    tela_cheia(ctx, "tela-pausa", |ui, t| {
        let p = ui.painter().clone();
        fundo(&p, t.r, 0.4);
        titulo_da_tela(&p, t, "Pausa");
        let lugar = planet(onde).region.split_once(" · ").map_or(planet(onde).region, |x| x.1);
        txt(&p, Pos2::new(t.r.right() - t.d(28.0), t.y(46.0)), Align2::RIGHT_CENTER, format!("{lugar}, {}", planet(onde).name), Voz::Corpo, t.d(12.0), TINTA);
        let mut y = 94.0;
        for (i, (rotulo, a)) in LINHAS.iter().enumerate() {
            // sair fica separado das ações do dia a dia
            if *a == PausaAcao::Sair {
                y += 12.0;
            }
            let sel = m.sel == i;
            let valor = match a {
                PausaAcao::Salvar if m.salvo > 0.0 && m.salvo_ok => Valor::Meta("Salvo"),
                PausaAcao::Salvar if m.salvo > 0.0 => Valor::Aviso("Não deu para salvar agora"),
                _ => Valor::Nada,
            };
            let resp = linha(ui, t, Id::unique(("pausa", i)), y, 340.0, 42.0, 22.0, rotulo, valor, sel);
            y += 42.0;
            if resp.hovered() {
                m.sel = i;
            }
            if resp.clicked() || (sel && nav.ok) {
                acao = Some(*a);
            }
        }
    });
    acao
}

// controles

/// uma linha da tela de controles: o ícone do botão, a ação e como fazer
type Lista<'a> = &'a [(Glifo, &'a str, &'a str)];

/// a lista de controles; `toque` = celular (senão, teclado e mouse). Devolve true para voltar.
pub fn controles(ctx: &egui::Context, nav: &Nav, toque: bool) -> bool {
    let (esq, dir): (Lista, Lista) = if toque {
        (
            &[
                (Glifo::Andar, "Andar", "Arraste o dedo no lado esquerdo"),
                (Glifo::Pular, "Pular", "Botão grande, embaixo à direita"),
                (Glifo::Minerar, "Minerar", "Segure o dedo no bloco, no lado direito"),
                (Glifo::Construir, "Construir", "Ligue o botão e toque onde quer o bloco"),
            ],
            &[
                (Glifo::GirarDir, "Girar a câmera", "Setas em arco, em volta do pulo"),
                (Glifo::Mais, "Aproximar", "Segure mais ou menos"),
                (Glifo::Mochila, "Mochila", "Em cima, à direita"),
                (Glifo::Mapa, "Mapa", "Aparece depois de fabricar o Mapa"),
            ],
        )
    } else {
        (
            &[
                (Glifo::Andar, "Andar", "WASD ou setas"),
                (Glifo::Pular, "Pular", "Espaço"),
                (Glifo::Minerar, "Minerar", "Segure o botão esquerdo"),
                (Glifo::Construir, "Construir", "C ou botão direito"),
            ],
            &[
                (Glifo::GirarDir, "Girar a câmera", "Q e E"),
                (Glifo::Mais, "Aproximar", "Roda do mouse"),
                (Glifo::Mochila, "Mochila", "I ou Tab"),
                (Glifo::Mapa, "Mapa", "N"),
            ],
        )
    };
    let mut voltar = nav.back || nav.ok;
    tela_cheia(ctx, "tela-controles", |ui, t| {
        let p = ui.painter().clone();
        fundo(&p, t.r, 0.72);
        titulo_da_tela(&p, t, "Controles");
        for (x, coluna) in [(X, esq), (436.0, dir)] {
            for (i, (g, acao, como)) in coluna.iter().enumerate() {
                let cy = t.y(112.0 + 52.0 * i as f32);
                estilo::glifo(&p, Pos2::new(t.x(x + 10.0), cy), t.d(10.0), *g, TINTA, t.d(1.6));
                txt(&p, Pos2::new(t.x(x + 40.0), cy - t.d(9.0)), Align2::LEFT_CENTER, *acao, Voz::Linha, t.d(18.0), TINTA);
                txt(&p, Pos2::new(t.x(x + 40.0), cy + t.d(11.0)), Align2::LEFT_CENTER, *como, Voz::Corpo, t.d(12.0), tinta(0.74));
            }
        }
        voltar |= linha(ui, t, Id::unique("controles-voltar"), 318.0, 200.0, 42.0, 20.0, "Voltar", Valor::Nada, true).clicked();
    });
    voltar
}

// carregamento

/// Preto, o nome do lugar como o letreiro de abertura de um filme, e um ponto em órbita. `alfa` < 1 no fade de saída.
pub fn carregando(ctx: &egui::Context, onde: PlanetId, t_s: f64, alfa: f32) {
    let t = Tela::de(ctx);
    let p = ctx.layer_painter(egui::LayerId::new(egui::Order::Foreground, Id::unique("tela-carregando")));
    p.rect_filled(t.r, 0.0, NEGRO.gamma_multiply(alfa));
    // o letreiro entra devagar
    let a = alfa * ((t_s - 0.15) / 0.5).clamp(0.0, 1.0) as f32;
    let (missao, lugar) = planet(onde).region.split_once(" · ").unwrap_or(("", planet(onde).region));
    let c = t.r.center();
    txt(&p, Pos2::new(c.x, c.y - t.d(30.0)), Align2::CENTER_CENTER, missao, Voz::Corpo, t.d(13.0), tinta(0.7 * a));
    espacado(&p, Pos2::new(c.x, c.y), Align2::CENTER_CENTER, lugar, Voz::Leve, t.d(38.0), 0.03, tinta(a));
    let o = Pos2::new(c.x, t.r.bottom() - t.d(56.0));
    p.circle_stroke(o, t.d(13.0), Stroke::new(1.0, tinta(0.35 * a)));
    p.circle_filled(o, t.d(3.0), tinta(a));
    let g = (t_s / 2.4 * std::f64::consts::TAU) as f32;
    p.circle_filled(o + Vec2::new(g.cos(), g.sin()) * t.d(13.0), t.d(2.6), ACENTO.gamma_multiply(a));
}

/// `spacing --telas <pasta>`: uma captura de cada tela, no tamanho de um celular deitado (844×390 pontos, densidade 2), para conferir
/// o desenho sem abrir o jogo.
#[cfg(not(target_os = "android"))]
pub fn capturas(dir: &str) {
    use crate::game::{Game, Models, Screen};
    use spacing_render::Renderer;
    let _ = std::fs::create_dir_all(dir);
    let (w, h) = crate::capture::TELA;
    let mut r = match pollster::block_on(Renderer::new_headless(w, h, planet(PlanetId::Lua))) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("sem desenho: {e}");
            std::process::exit(1);
        }
    };
    let models = Models::load(&mut r);
    let egui = egui::Context::default();
    crate::fontes::install(&egui);
    egui.set_pixels_per_point(crate::capture::PPP);
    let _ = crate::icons::Icons::ensure(&r, &egui);
    // a densidade só passa a valer no quadro seguinte
    let pendente = std::cell::RefCell::new(egui.run_ui(Default::default(), |_| {}).textures_delta);
    let nav = Nav::default();
    let prefs = Prefs::default();
    // o mundo inteiro na tela antes de fotografar
    let espera = |g: &mut Game, r: &mut Renderer, vitrine: bool| {
        for _ in 0..2000 {
            if vitrine {
                crate::vitrine::anda(g, 1.0 / 60.0);
            } else {
                g.update(1.0 / 60.0, &mut crate::controls::Controls::default());
            }
            g.sync(r);
            if g.chunks_left == 0 {
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(2));
        }
        g.sync(r);
    };
    type Desenho<'a> = Box<dyn Fn(&egui::Context, &Game) + 'a>;
    let foto = |r: &mut Renderer, g: &mut Game, nome: &str, vitrine: Option<f64>, draw: Desenho| {
        let path = format!("{dir}/{nome}.png");
        let tomada = crate::capture::camera(|g, m, a| crate::vitrine::quadro(g, m, vitrine.unwrap_or(0.0), a));
        let camera: Option<&crate::capture::Camera> = if vitrine.is_some() { Some(&tomada) } else { None };
        crate::capture::shoot_with(r, &models, &egui, g, &path, Some(&mut pendente.borrow_mut()), camera, draw.as_ref());
        println!("{path}");
    };

    // as telas que ficam sobre a tomada do título
    for onde in [PlanetId::Lua, PlanetId::Marte] {
        r.set_planet(planet(onde));
        let mut g = crate::vitrine::monta(onde, 3);
        espera(&mut g, &mut r, true);
        let lua = onde == PlanetId::Lua;
        let info = TituloInfo { planeta: onde, salvo: lua.then_some(150.0), teste: !lua, entrada: 1.0 };
        let nav = &nav;
        foto(&mut r, &mut g, if lua { "titulo" } else { "titulo-marte" }, Some(0.0), Box::new(move |ctx, _| {
            titulo(ctx, &info, &mut Menus::default(), nav, 0.0);
        }));
        if lua {
            foto(&mut r, &mut g, "config", Some(0.0), Box::new(|ctx, _| {
                config(ctx, &mut prefs.clone(), &mut Menus::default(), nav, 1.0);
            }));
            foto(&mut r, &mut g, "carregando", Some(0.0), Box::new(|ctx, _| carregando(ctx, PlanetId::Lua, 1.6, 1.0)));
        }
    }

    // as que ficam sobre o jogo
    r.set_planet(planet(PlanetId::Lua));
    let mut g = Game::new(PlanetId::Lua, crate::DEFAULT_SEED, 2);
    espera(&mut g, &mut r, false);
    foto(&mut r, &mut g, "pausa", None, Box::new(|ctx, _| {
        let mut m = Menus { salvo: 1.0, salvo_ok: true, sel: 1, ..Default::default() };
        pausa(ctx, PlanetId::Lua, &mut m, &nav, 0.0);
    }));
    foto(&mut r, &mut g, "controles", None, Box::new(|ctx, _| {
        controles(ctx, &nav, true);
    }));
    let mut c = crate::controls::Controls::default();
    c.layout(w as f32, h as f32, crate::capture::PPP);
    c.touched = true;
    c.map_visible = true;
    let meter = crate::hud::Meter::default();
    g.screen_open = Some(Screen::Power);
    crate::capture::shoot(&mut r, &models, &egui, &c, &mut g, &meter, Default::default(), &format!("{dir}/energia.png"), None);
    g.screen_open = Some(Screen::Map);
    crate::capture::shoot(&mut r, &models, &egui, &c, &mut g, &meter, Default::default(), &format!("{dir}/mapa.png"), None);
    // o traje em perigo, com o joystick e a mira em uso
    g.screen_open = None;
    (g.survival.o2, g.survival.battery) = (12.0, 18.0);
    g.toast("Oxigênio acabando. Volte ao módulo");
    c.touch_start(1, w as f32 * 0.14, h as f32 * 0.72, w as f32);
    c.touch_move(1, w as f32 * 0.17, h as f32 * 0.66);
    crate::capture::shoot(&mut r, &models, &egui, &c, &mut g, &meter, Default::default(), &format!("{dir}/perigo.png"), None);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn idade_curta() {
        assert_eq!(idade(5.0), "agora");
        assert_eq!(idade(150.0), "2 min");
        assert_eq!(idade(3.0 * 3600.0 + 10.0), "3 h");
        assert_eq!(idade(2.0 * 86400.0), "2 d");
    }

    #[test]
    fn navegar_da_a_volta() {
        let mut s = 0;
        navegar(&mut s, 4, &Nav { up: true, ..Default::default() });
        assert_eq!(s, 3);
        navegar(&mut s, 4, &Nav { down: true, ..Default::default() });
        assert_eq!(s, 0);
        // a lista encolheu: a escolha fica dentro dela
        let mut s = 9;
        navegar(&mut s, 3, &Nav::default());
        assert_eq!(s, 2);
    }
}
