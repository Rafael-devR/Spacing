//! A tela de itens (porte de `src/ui/inventory/screen.ts`, `grid.ts`, `Bag.ts` e `station/StationScreen.ts`; docs/design/INVENTARIO.md
//! e ESTACOES.md, ADR 0019): **mochila e estações são a mesma tela**. O inventário fica sempre à direita (em pé, embaixo): três
//! fileiras da mochila e, separada, a barra de itens. O lado esquerdo muda: na mochila, o item escolhido e o traje (equipamentos); numa estação, a máquina (receitas, entrada, câmara, saída, lote, vagas).
//!
//! Os gestos são da mão (`hand.rs`). Esta tela só desenha, diz à mão o que está embaixo do dedo e transforma o que a mão pede em
//! `UiAction`s, que o jogo aplica. O estado da tela (receita escolhida, lote, calor do forno…) fica no contexto do egui.
use egui::{Align2, Color32, Pos2, Rect, Stroke, Vec2};
use spacing_core::rules::crafting::JobView;
use spacing_core::rules::data::{batchable, recipe_seconds, unit_seconds, Output};
use spacing_core::rules::{rules, EquipId, ItemId, RecipeId, StationId};

use crate::estilo::{self, tinta, txt, Glifo, Voz, ACENTO, AVISO, NEGRO, PERIGO, PRONTO, TINTA};
use crate::game::{Game, Screen};
use crate::hand::{Hand, HandOut, Spot};
use crate::hud::{conta, output_name, UiAction};
use crate::icons::{paint_item, Icon, Icons};

/// o estado da tela entre um quadro e outro
#[derive(Clone, Default)]
struct State {
    hand: Hand,
    /// a tela aberta (trocou: tudo volta ao começo)
    screen: Option<Screen>,
    focused: Option<ItemId>,
    selected: Option<RecipeId>,
    batch: u32,
    slot_sel: Option<usize>,
    info: bool,
    confirm_cancel: f64,
    flash: Option<(String, f64)>,
    /// temperatura do forno (°C), na tela
    temp: f64,
    last_pos: (f32, f32),
}

fn key() -> egui::Id {
    egui::Id::unique("tela-de-itens")
}

/// onde ficam as coisas nesta tela
struct Layout {
    left: Rect,
    inv: Rect,
    slots: Vec<Rect>,
    sort_btn: Rect,
}

const GAP: f32 = 3.0;
/// margem da tela e altura do cabeçalho (o nome e o fechar)
const MARGEM: f32 = 28.0;
const TOPO: f32 = 74.0;

fn layout(full: Rect) -> Layout {
    let sep = 16.0;
    // quatro fileiras de oito; embaixo sobra lugar para a dica dos gestos
    let alt = ((full.height() - TOPO - sep - 2.0 * GAP - 40.0) / 4.0).min((full.width() * 0.52 - 7.0 * GAP) / 8.0);
    let s = alt.clamp(34.0, 60.0);
    let w = 8.0 * s + 7.0 * GAP;
    let (x0, y0) = (full.max.x - MARGEM - w, full.min.y + TOPO);
    let hb = rules().hotbar;
    let mut slots = vec![Rect::NOTHING; rules().slot_count()];
    for (k, r) in slots.iter_mut().enumerate().skip(hb) {
        let k = k - hb;
        *r = Rect::from_min_size(Pos2::new(x0 + (k % 8) as f32 * (s + GAP), y0 + (k / 8) as f32 * (s + GAP)), Vec2::splat(s));
    }
    let yb = y0 + 3.0 * (s + GAP) - GAP + sep;
    for (i, r) in slots.iter_mut().enumerate().take(hb) {
        *r = Rect::from_min_size(Pos2::new(x0 + i as f32 * (s + GAP), yb), Vec2::splat(s));
    }
    let inv = Rect::from_min_max(Pos2::new(x0, y0), Pos2::new(x0 + w, yb + s));
    let left = Rect::from_min_max(Pos2::new(full.min.x + MARGEM, y0), Pos2::new(x0 - MARGEM, full.max.y - 20.0));
    let sort_btn = Rect::from_min_size(Pos2::new(full.max.x - 48.0 - 40.0 - 96.0, full.min.y + 24.0), Vec2::new(96.0, 32.0));
    Layout { left, inv, slots, sort_btn }
}

/// os retângulos da estação (para a mão saber onde é a entrada e a saída)
struct StationRects {
    input: Rect,
    output: Rect,
}

/// receitas em duas fileiras no máximo; a altura delas não muda com a estação, para nada pular de lugar
const RECEITA: f32 = 40.0;

fn station_rects(left: Rect) -> StationRects {
    // no meio do espaço entre as receitas e a linha da receita (que fica embaixo), com lugar para a conta de cada material
    let topo = left.min.y + 2.0 * (RECEITA + GAP);
    let base = left.max.y - 138.0 - 16.0;
    let s = (left.width() * 0.17).min(base - topo).clamp(40.0, 60.0);
    let y = (topo + base - s) * 0.5;
    let input = Rect::from_min_size(Pos2::new(left.min.x, y), Vec2::new(3.0 * s * 0.8 + 2.0 * GAP, s));
    let output = Rect::from_min_size(Pos2::new(left.max.x - s, y), Vec2::splat(s));
    StationRects { input, output }
}

fn spot_at(p: Pos2, l: &Layout, st: Option<&StationRects>, buttons: &[Rect]) -> Spot {
    if buttons.iter().any(|b| b.contains(p)) {
        return Spot::Other;
    }
    if let Some(i) = l.slots.iter().position(|r| r.contains(p)) {
        return Spot::Slot(i);
    }
    if let Some(s) = st {
        if s.output.contains(p) {
            return Spot::Out(true);
        }
        if s.input.contains(p) {
            return Spot::Input;
        }
    }
    if l.inv.contains(p) {
        return Spot::Pane;
    }
    Spot::Other
}

/// um espaço: uma lâmina clara sobre o preto, sem borda; `traco` = a linha de baixo (o escolhido, o que falta, o destino)
fn espaco(p: &egui::Painter, r: Rect, traco: Option<Color32>) {
    p.rect_filled(r, 0.0, tinta(0.09));
    if let Some(c) = traco {
        p.rect_filled(Rect::from_min_max(Pos2::new(r.min.x, r.max.y - 2.5), r.max), 0.0, c);
    }
}

fn count(p: &egui::Painter, r: Rect, n: u32, col: Color32) {
    if n > 1 {
        conta(p, r, n, col);
    }
}

fn icon_of(o: Output) -> Icon {
    match o {
        Output::Item { item, .. } => Icon::Item(item),
        Output::Equip { equip } => Icon::Equip(equip),
        Output::Station { station } => Icon::Station(station),
    }
}

fn paint_icon(p: &egui::Painter, r: Rect, icon: Icon, tint: Color32) {
    match (Icons::of(p.ctx()), icon) {
        (Some(ic), _) => ic.paint(p, r, icon, tint),
        (None, Icon::Item(i)) => paint_item(p, r, i, tint),
        _ => {}
    }
}

fn human_time(s: f64) -> String {
    if !s.is_finite() {
        return "parado (sem energia)".into();
    }
    let s = s.ceil() as u64;
    if s >= 60 {
        format!("{} min {} s", s / 60, s % 60)
    } else {
        format!("{s} s")
    }
}

fn clock(s: f64) -> String {
    if !s.is_finite() {
        return "--:--".into();
    }
    let s = s.ceil() as u64;
    format!("{}:{:02}", s / 60, s % 60)
}

// ---------- receitas (as escolhas da tela, como no StationScreen.ts) ----------

impl State {
    fn shown(&self, g: &Game, st: StationId) -> Option<RecipeId> {
        if let Some(r) = self.selected.filter(|r| r.data().station == st) {
            return Some(r);
        }
        let list: Vec<RecipeId> = spacing_core::rules::crafting::Crafting::recipes(st).collect();
        let check = |r: RecipeId| g.crafting.check(r, 1, &g.inv, &g.equip);
        list.iter().copied().find(|&r| check(r).ok).or_else(|| list.iter().copied().find(|&r| !check(r).owned)).or(list.first().copied())
    }

    fn top_batch(&self, g: &Game, r: Option<RecipeId>) -> u32 {
        match r {
            Some(r) if batchable(r.data()) => g.crafting.max_batch(r.data(), &g.inv).clamp(1, rules().max_batch),
            _ => 1,
        }
    }

    /// um item chegou na entrada: escolhe a receita desta estação que usa esse item e o lote que ele paga
    fn feed(&mut self, g: &Game, st: StationId, item: ItemId, n: u32, now: f64) -> bool {
        if !g.crafting.is_built(st) {
            return false;
        }
        let using: Vec<RecipeId> = spacing_core::rules::crafting::Crafting::recipes(st).filter(|r| r.data().inputs.iter().any(|&(i, _)| i == item)).collect();
        if using.is_empty() {
            self.flash = Some((format!("Esta estação não usa {}", item.data().name), now + 2.5));
            return false;
        }
        let check = |r: RecipeId| g.crafting.check(r, 1, &g.inv, &g.equip);
        let cur = self.shown(g, st);
        let r = match cur {
            Some(c) if using.contains(&c) => c,
            _ => using.iter().copied().find(|&r| check(r).ok).or_else(|| using.iter().copied().find(|&r| !check(r).owned)).unwrap_or(using[0]),
        };
        if self.selected != Some(r) {
            self.batch = 1;
        }
        self.selected = Some(r);
        self.slot_sel = None;
        self.info = false;
        if batchable(r.data()) {
            let need = r.data().inputs.iter().find(|&&(i, _)| i == item).map_or(1, |x| x.1);
            self.batch = (n / need).max(1).min(self.top_batch(g, Some(r)));
        }
        self.flash = None;
        true
    }
}

/// A tela inteira (mochila ou estação). Devolve as ações para o jogo.
pub fn draw(ctx: &egui::Context, g: &Game, screen: Screen, actions: &mut Vec<UiAction>) {
    let mut s: State = ctx.data(|d| d.get_temp(key())).unwrap_or_default();
    if s.screen != Some(screen) {
        s = State { screen: Some(screen), focused: g.inv.selected_item(), batch: 1, temp: 22.0, ..Default::default() };
    }
    let station = match screen {
        Screen::Station(st) => Some(st),
        _ => None,
    };
    let full = ctx.content_rect();
    let l = layout(full);
    let srects = station.filter(|&st| g.crafting.is_built(st)).map(|_| station_rects(l.left));
    let (now, dt, pos, pressed, released, sec_pressed, sec_released, shift) = ctx.input(|i| {
        (
            i.time,
            i.stable_dt.min(0.1) as f64,
            i.pointer.latest_pos(),
            i.pointer.primary_pressed(),
            i.pointer.primary_released(),
            i.pointer.secondary_pressed(),
            i.pointer.secondary_released(),
            i.modifiers.shift,
        )
    });
    let p = pos.unwrap_or(Pos2::new(s.last_pos.0, s.last_pos.1));
    s.last_pos = (p.x, p.y);
    // botões desta tela: a mão não pega o que cai neles
    let mut buttons = vec![l.sort_btn];
    if station.is_some() {
        buttons.push(Rect::from_min_max(Pos2::new(l.left.min.x, l.left.max.y - 138.0), l.left.max));
        buttons.push(Rect::from_min_size(l.left.min, Vec2::new(l.left.width(), 2.0 * (RECEITA + GAP))));
        if s.info {
            buttons.push(l.left);
        }
    }
    let spot = spot_at(p, &l, srects.as_ref(), &buttons);
    // ---- gestos ----
    let mut outs = Vec::new();
    if pressed || sec_pressed {
        s.hand.down(p.x, p.y, spot, sec_pressed, now, &g.inv);
    }
    s.hand.update(now, &g.inv);
    if pos.is_some() {
        outs.extend(s.hand.moved(p.x, p.y, spot, &g.inv));
    }
    if released || sec_released {
        outs.extend(s.hand.up(p.x, p.y, spot, now, shift, &g.inv));
    }
    for o in outs {
        match o {
            HandOut::Move { from, to, n } => actions.push(UiAction::Move { from, to, n }),
            HandOut::Quick(from) => match station {
                Some(st) => {
                    if let Some(sl) = g.inv.slot(from) {
                        s.feed(g, st, sl.item, sl.n, now);
                    }
                }
                None => actions.push(UiAction::QuickMove(from)),
            },
            HandOut::Feed { from, n } => {
                if let (Some(st), Some(sl)) = (station, g.inv.slot(from)) {
                    s.feed(g, st, sl.item, n, now);
                }
            }
            HandOut::TakeOut => {
                if let Some(st) = station {
                    if g.crafting.has_ready(st) {
                        actions.push(UiAction::Take(st, None));
                    }
                }
            }
            HandOut::Focus(item) => s.focused = Some(item),
        }
    }

    egui::Area::new(egui::Id::unique("tela-de-itens-area"))
        .fixed_pos(Pos2::ZERO)
        .order(egui::Order::Middle)
        .show(ctx, |ui| {
            ui.set_min_size(full.size());
            let painter = ui.painter().clone();
            estilo::folha(&painter, full, &station.map_or("Mochila".to_string(), |st| st.data().name.clone()), 0.93);
            draw_inventory(ui, &painter, g, &l, &s, srects.is_some(), actions);
            match station {
                Some(st) => draw_station(ui, &painter, g, st, &l, srects.as_ref(), &mut s, now, dt, actions),
                None => draw_bag(&painter, g, &l, &s),
            }
            // o item na mão segue o dedo
            let ghost = match (s.hand.drag, s.hand.half_shown) {
                (Some(d), _) => match d.src {
                    crate::hand::Src::Inv(i) => g.inv.slot(i).map(|sl| (Icon::Item(sl.item), d.n)),
                    crate::hand::Src::Out => station.and_then(|st| ready_icon(g, st)).map(|ic| (ic, 0)),
                },
                (None, Some((item, n))) => Some((Icon::Item(item), n)),
                _ => None,
            };
            if let Some((icon, n)) = ghost {
                let at = Pos2::new(s.hand.at.0, s.hand.at.1);
                let r = Rect::from_center_size(at - Vec2::new(0.0, 26.0), Vec2::splat(54.0));
                let fg = ui.ctx().layer_painter(egui::LayerId::new(egui::Order::Tooltip, egui::Id::unique("mao")));
                paint_icon(&fg, r, icon, Color32::WHITE);
                count(&fg, r, n, TINTA);
            }
            // os avisos do jogo ("Mochila cheia") aparecem por cima da tela
            let fg = ui.ctx().layer_painter(egui::LayerId::new(egui::Order::Foreground, egui::Id::unique("avisos-itens")));
            if let Some((msg, t)) = g.toasts.last() {
                estilo::legenda(&fg, Pos2::new(l.inv.center().x, (l.inv.max.y + 26.0).min(full.max.y - 16.0)), msg, 13.0, t.min(0.4) as f32 / 0.4);
            }
        });
    ctx.data_mut(|d| d.insert_temp(key(), s));
}

fn ready_icon(g: &Game, st: StationId) -> Option<Icon> {
    for j in g.crafting.slots(st, &|x| g.station_speed(x)).into_iter().flatten() {
        if let Some((i, _)) = j.waiting.iter().next() {
            return Some(Icon::Item(i));
        }
        if j.ready {
            return j.recipe.data().outputs.iter().find(|o| !matches!(o, Output::Item { .. })).map(|&o| icon_of(o));
        }
    }
    None
}

fn draw_inventory(ui: &mut egui::Ui, p: &egui::Painter, g: &Game, l: &Layout, s: &State, estacao: bool, actions: &mut Vec<UiAction>) {
    if estilo::botao(ui, egui::Id::unique("itens-organizar"), l.sort_btn, "Organizar", true, false) {
        actions.push(UiAction::Sort);
    }
    let hb = rules().hotbar;
    let dica = match (s.hand.held.is_some(), estacao) {
        (true, _) => "Toque no destino",
        (_, true) => "Arraste para mover. Segure: metade. Dois toques: máquina.",
        _ => "Arraste para mover. Segure: metade. Dois toques: barra.",
    };
    let cor = if s.hand.held.is_some() { ACENTO } else { tinta(0.6) };
    let y = l.inv.max.y + 9.0;
    if y + 14.0 < ui.ctx().content_rect().max.y && g.toasts.is_empty() {
        estilo::paragrafo(p, Pos2::new(l.inv.min.x, y), dica, Voz::Corpo, 11.0, cor, l.inv.width());
    }
    let dragging = s.hand.drag;
    let src = s.hand.source();
    for (i, r) in l.slots.iter().enumerate() {
        let hover = dragging.is_some() && s.hand.hover == Some(Spot::Slot(i));
        let mesmo = dragging.is_some_and(|d| matches!(d.src, crate::hand::Src::Inv(f) if f == i));
        let preso = s.hand.held.is_some_and(|h| h.index == i);
        let traco = if hover {
            Some(if mesmo { PERIGO } else { PRONTO })
        } else if preso {
            Some(TINTA)
        } else if i < hb {
            Some(if g.inv.selected() == i { ACENTO } else { tinta(0.35) })
        } else {
            None
        };
        espaco(p, *r, traco);
        if hover {
            p.rect_filled(*r, 0.0, tinta(0.12));
        }
        if let Some(sl) = g.inv.slot(i) {
            let dim = src == Some(i);
            paint_item(p, r.shrink(r.width() * 0.08).translate(Vec2::new(0.0, -1.5)), sl.item, if dim { Color32::from_white_alpha(70) } else { Color32::WHITE });
            count(p, *r, sl.n, if dim { tinta(0.5) } else { TINTA });
        }
    }
    if dragging.is_some_and(|d| d.src == crate::hand::Src::Out) && s.hand.hover.is_some_and(|h| matches!(h, Spot::Pane | Spot::Slot(_))) {
        p.rect_stroke(l.inv.expand(5.0), 0.0, Stroke::new(1.5, PRONTO), egui::StrokeKind::Inside);
    }
}

/// o lado esquerdo da mochila: o item escolhido, grande como numa ficha de catálogo, e o que está no traje
fn draw_bag(p: &egui::Painter, g: &Game, l: &Layout, s: &State) {
    let (x, w) = (l.left.min.x, l.left.width());
    let y = l.left.min.y;
    // tela baixa: figura menor, e o tipo e a quantidade numa linha só, para a descrição não chegar ao traje
    let baixa = l.left.height() < 290.0;
    let grande = if baixa { 72.0 } else { 104.0 };
    let tx = x + grande + 18.0;
    match s.focused.filter(|&i| g.inv.count(i) > 0) {
        Some(item) => {
            paint_item(p, Rect::from_min_size(Pos2::new(x - 4.0, y - 4.0), Vec2::splat(grande)), item, Color32::WHITE);
            let d = item.data();
            let tipo = if d.block.is_some() {
                "Bloco"
            } else if d.place.is_some() || d.site.is_some() {
                "Para colocar"
            } else if d.food.is_some() {
                "Comida"
            } else {
                "Recurso"
            };
            let h = estilo::paragrafo(p, Pos2::new(tx, y), d.name.clone(), Voz::Linha, 21.0, TINTA, w - grande - 18.0);
            let n = g.inv.count(item);
            if baixa {
                txt(p, Pos2::new(tx, y + h + 2.0), Align2::LEFT_TOP, format!("{tipo}, {n}"), Voz::Corpo, 12.0, tinta(0.8));
            } else {
                txt(p, Pos2::new(tx, y + h + 4.0), Align2::LEFT_TOP, tipo, Voz::Corpo, 12.0, tinta(0.7));
                txt(p, Pos2::new(tx, y + h + 22.0), Align2::LEFT_TOP, n.to_string(), Voz::Leve, 30.0, TINTA);
            }
            estilo::paragrafo(p, Pos2::new(x, y + grande + 8.0), d.about.clone(), Voz::Corpo, if baixa && w < 260.0 { 11.0 } else { 12.5 }, tinta(0.85), w);
        }
        None => {
            txt(p, Pos2::new(x, y), Align2::LEFT_TOP, "Nada escolhido", Voz::Linha, 21.0, TINTA);
            estilo::paragrafo(p, Pos2::new(x, y + 32.0), "Toque num item para ver o que ele é e para que serve.", Voz::Corpo, 12.5, tinta(0.8), w);
        }
    }
    // o traje: uma linha por encaixe, na base da coluna
    let vagas = &rules().equip_slots;
    let y0 = l.left.max.y - vagas.len() as f32 * 48.0 - 22.0;
    txt(p, Pos2::new(x, y0), Align2::LEFT_TOP, "No traje", Voz::Linha, 16.0, TINTA);
    for (i, slot) in vagas.iter().enumerate() {
        let y = y0 + 26.0 + 48.0 * i as f32;
        let r = Rect::from_min_size(Pos2::new(x, y), Vec2::splat(42.0));
        let id: Option<EquipId> = g.equip.in_slot(slot);
        espaco(p, r, None);
        let mapa = slot == "map";
        let (nome, sub) = match id {
            Some(e) => {
                paint_icon(p, r.shrink(3.0), Icon::Equip(e), Color32::WHITE);
                (e.data().name.clone(), "Equipado".to_string())
            }
            None if mapa => ("Mapa".to_string(), "Fabrique na bancada da base".to_string()),
            None => ("Broca de regolito".to_string(), "A que veio com o traje".to_string()),
        };
        if id.is_none() {
            estilo::glifo(p, r.center(), 9.0, if mapa { Glifo::Mapa } else { Glifo::Minerar }, tinta(0.5), 1.5);
        }
        txt(p, Pos2::new(x + 54.0, y + 12.0), Align2::LEFT_CENTER, nome, Voz::Linha, 15.0, tinta(if id.is_some() || !mapa { 1.0 } else { 0.7 }));
        txt(p, Pos2::new(x + 54.0, y + 30.0), Align2::LEFT_CENTER, sub, Voz::Corpo, 11.0, tinta(0.66));
    }
}

#[allow(clippy::too_many_arguments)]
fn draw_station(ui: &mut egui::Ui, p: &egui::Painter, g: &Game, st: StationId, l: &Layout, sr: Option<&StationRects>, s: &mut State, now: f64, dt: f64, actions: &mut Vec<UiAction>) {
    let d = st.data();
    let left = l.left;
    // energia que chega à máquina, ao lado do nome
    let speed = g.station_speed(st);
    let nx = left.min.x + estilo::largura(p, d.name.as_str(), Voz::Leve, 30.0) + 22.0;
    if nx + 80.0 < l.sort_btn.min.x {
        let cor = if speed < 0.5 { AVISO } else { TINTA };
        let nome = if d.energy == "sun" { "Sol" } else { "Rede" };
        txt(p, Pos2::new(nx, 40.0), Align2::LEFT_CENTER, format!("{nome} {:.0}%", speed * 100.0), Voz::Dado, 12.0, cor);
        estilo::regua(p, Pos2::new(nx, 50.0), 72.0, speed as f32, cor);
    }
    let Some(sr) = sr else {
        let texto = format!("{} ainda não existe. Fabrique as peças na bancada; a máquina aparece aqui quando você pegar.", d.name);
        estilo::paragrafo(p, left.min, texto, Voz::Corpo, 14.0, tinta(0.85), left.width());
        return;
    };
    let jobs: Vec<Option<JobView>> = g.crafting.slots(st, &|x| g.station_speed(x));
    if s.slot_sel.is_some_and(|i| jobs.get(i).is_none_or(|j| j.is_none())) {
        s.slot_sel = None;
    }
    let shown = s.shown(g, st);
    let top = s.top_batch(g, shown);
    s.batch = s.batch.clamp(1, top);

    // receitas: o que sai de cada uma. Ponto verde = dá para fazer; ✓ = já tem; apagado = falta material
    let (mut x, mut y) = (left.min.x, left.min.y);
    for r in spacing_core::rules::crafting::Crafting::recipes(st) {
        if x + RECEITA > left.max.x + 0.5 {
            x = left.min.x;
            y += RECEITA + GAP;
        }
        let rect = Rect::from_min_size(Pos2::new(x, y), Vec2::splat(RECEITA));
        let ch = g.crafting.check(r, 1, &g.inv, &g.equip);
        let resp = ui.interact(rect, egui::Id::unique(("receita", r.0)), egui::Sense::click());
        espaco(p, rect, (shown == Some(r) && s.slot_sel.is_none()).then_some(ACENTO));
        let tint = if ch.ok || ch.owned { Color32::WHITE } else { Color32::from_white_alpha(80) };
        paint_icon(p, rect.shrink(3.0).translate(Vec2::new(0.0, -1.0)), icon_of(r.data().outputs[0]), tint);
        if ch.owned {
            estilo::glifo(p, rect.right_top() + Vec2::new(-8.0, 8.0), 4.5, Glifo::Certo, PRONTO, 1.8);
        } else if ch.ok {
            p.circle_filled(rect.right_top() + Vec2::new(-6.0, 6.0), 2.8, PRONTO);
        }
        if resp.clicked() {
            if s.selected != Some(r) {
                s.batch = 1;
            }
            s.selected = Some(r);
            s.slot_sel = None;
            s.info = false;
            s.flash = None;
        }
        x += RECEITA + GAP;
    }

    // entrada → câmara → saída, num fio só
    let job = s.slot_sel.and_then(|i| jobs[i].clone());
    let (rid, batch, used) = match &job {
        Some(j) => (Some(j.recipe), j.batch, true),
        None => (shown, s.batch, false),
    };
    let io = sr.input;
    let dragging_ok = s.hand.drag.is_some_and(|dd| match dd.src {
        crate::hand::Src::Inv(i) => g.inv.slot(i).is_some_and(|sl| spacing_core::rules::crafting::Crafting::recipes(st).any(|r| r.data().inputs.iter().any(|&(it, _)| it == sl.item))),
        _ => false,
    });
    let ss = sr.output.width();
    let mut ok_all = true;
    let mut fim = io.min.x;
    if let Some(r) = rid {
        let ins = &r.data().inputs;
        // um material usa o espaço inteiro; dois ou três dividem a largura
        let w = ((io.width() - GAP * (ins.len() as f32 - 1.0)) / ins.len().max(1) as f32).min(ss);
        for (k, &(item, n)) in ins.iter().enumerate() {
            let rect = Rect::from_min_size(Pos2::new(io.min.x + k as f32 * (w + GAP), io.max.y - w), Vec2::splat(w));
            let need = n * batch;
            let have = g.inv.count(item);
            let short = !used && have < need;
            ok_all &= !short;
            espaco(p, rect, if short { Some(AVISO) } else { None });
            paint_item(p, rect.shrink(w * 0.1).translate(Vec2::new(0.0, -3.0)), item, if used { Color32::from_white_alpha(120) } else { Color32::WHITE });
            let conta = if used { need.to_string() } else { format!("{have}/{need}") };
            txt(p, Pos2::new(rect.center().x, rect.max.y + 3.0), Align2::CENTER_TOP, conta, Voz::Dado, 11.0, if short { AVISO } else { TINTA });
            fim = rect.max.x;
        }
    }
    if s.hand.drag.is_some() && s.hand.hover == Some(Spot::Input) {
        p.rect_stroke(io.expand(4.0), 0.0, Stroke::new(1.5, if dragging_ok { PRONTO } else { PERIGO }), egui::StrokeKind::Inside);
    }
    let ch_rect = Rect::from_min_max(Pos2::new(io.max.x + 14.0, io.min.y), Pos2::new(sr.output.min.x - 14.0, io.max.y + 14.0));
    let working = jobs.iter().flatten().any(|j| !j.ready && !j.paused && !j.leftover);
    let ready = g.crafting.has_ready(st);
    // o fio corre enquanto trabalha
    let cy = sr.output.center().y;
    for (a, b) in [(fim + 4.0, ch_rect.min.x), (ch_rect.max.x, sr.output.min.x - 4.0)] {
        p.line_segment([Pos2::new(a, cy), Pos2::new(b, cy)], Stroke::new(1.0, tinta(0.35)));
        if working && b > a {
            let t = (now * (0.5 + speed)).fract() as f32;
            p.circle_filled(Pos2::new(a + (b - a) * t, cy), 2.0, ACENTO);
        }
    }
    draw_chamber(p, ch_rect, st, &jobs, speed, working, now, dt, s);
    // saída: pronta, é só tocar
    espaco(p, sr.output, if ready { Some(PRONTO) } else { None });
    if ready {
        let total: u32 = jobs.iter().flatten().map(|j| j.waiting_count).sum();
        if let Some(ic) = ready_icon(g, st) {
            paint_icon(p, sr.output.shrink(4.0), ic, Color32::WHITE);
        }
        count(p, sr.output, total, TINTA);
        txt(p, sr.output.center_bottom() + Vec2::new(0.0, 3.0), Align2::CENTER_TOP, "Pegar", Voz::Corpo, 11.0, PRONTO);
    } else if let Some(r) = rid {
        let o = r.data().outputs[0];
        paint_icon(p, sr.output.shrink(4.0), icon_of(o), Color32::from_white_alpha(90));
        if let Output::Item { n, .. } = o {
            count(p, sr.output, n * batch, tinta(0.7));
        }
    }

    // de baixo para cima: vagas, controles, linha da receita
    let jobs_y = left.max.y - 40.0;
    let ctrl_y = jobs_y - 46.0;
    let line_y = ctrl_y - 46.0;
    let lx = left.min.x;
    let nome_de = |r: RecipeId| r.data().outputs.iter().map(|&o| output_name(o)).collect::<Vec<_>>().join(" e ");
    match (&job, rid) {
        (Some(j), _) => {
            txt(p, Pos2::new(lx, line_y), Align2::LEFT_TOP, nome_de(j.recipe), Voz::Linha, 18.0, TINTA);
            let estado = if j.leftover {
                "sobra esperando".to_string()
            } else if j.ready {
                "pronto".to_string()
            } else if j.paused {
                "pausado".to_string()
            } else {
                format!("falta {}", clock(j.remaining))
            };
            txt(p, Pos2::new(lx, line_y + 25.0), Align2::LEFT_TOP, format!("{} de {} prontos, {estado}", j.units, j.batch), Voz::Corpo, 11.5, tinta(0.74));
        }
        (None, Some(r)) => {
            let rd = r.data();
            txt(p, Pos2::new(lx, line_y), Align2::LEFT_TOP, nome_de(r), Voz::Linha, 18.0, TINTA);
            let others = if g.crafting.free_slot(st).is_some() { jobs.iter().flatten().filter(|j| !j.ready && !j.paused).count() } else { 0 };
            let est = recipe_seconds(rd, s.batch) * (others + 1) as f64 / speed.max(1e-4);
            let mut hint = format!("Leva {}", human_time(if speed > 0.001 { est } else { f64::INFINITY }));
            if speed <= 0.001 {
                hint = "Parado: falta energia".into();
            } else if others > 0 {
                hint += &format!(", dividindo a energia com mais {others}");
            } else if batchable(rd) && s.batch > 1 {
                hint += &format!(", {} cada", human_time(unit_seconds(rd) / speed.max(1e-4)));
            }
            let (texto, cor) = match &s.flash {
                Some((f, until)) if now < *until => (f.clone(), AVISO),
                _ => (hint, tinta(0.74)),
            };
            txt(p, Pos2::new(lx, line_y + 25.0), Align2::LEFT_TOP, texto, Voz::Corpo, 11.5, cor);
        }
        _ => {}
    }
    // controles
    let put = |ui: &mut egui::Ui, id: &str, x: f32, w: f32, label: &str, ligado: bool, cheio: bool| -> bool {
        estilo::botao(ui, egui::Id::unique(("estacao", id)), Rect::from_min_size(Pos2::new(x, ctrl_y), Vec2::new(w, 36.0)), label, ligado, cheio)
    };
    match &job {
        Some(j) => {
            let take = if j.waiting_count > 0 { format!("Pegar {}", j.waiting_count) } else { "Pegar".into() };
            let mut x = lx;
            if put(ui, "pegar", x, 88.0, &take, j.waiting_count > 0, true) {
                actions.push(UiAction::Take(st, Some(j.slot)));
            }
            x += 92.0;
            if !j.ready && !j.leftover {
                if put(ui, "pausar", x, 84.0, if j.paused { "Retomar" } else { "Pausar" }, true, false) {
                    actions.push(UiAction::Pause(st, j.slot));
                }
                x += 88.0;
                let sure = now - s.confirm_cancel < 3.0;
                if put(ui, "cancelar", x, 92.0, if sure { "Confirmar?" } else { "Cancelar" }, true, sure) {
                    if sure {
                        actions.push(UiAction::Cancel(st, j.slot));
                        s.slot_sel = None;
                        s.confirm_cancel = -10.0;
                    } else {
                        s.confirm_cancel = now;
                    }
                }
            }
            if estilo::botao_glifo(ui, egui::Id::unique("estacao-largar"), Pos2::new(left.max.x - 14.0, line_y + 12.0), Glifo::Fechar) {
                s.slot_sel = None;
            }
        }
        None => {
            if let Some(r) = rid {
                let rd = r.data();
                let check = g.crafting.check(r, s.batch, &g.inv, &g.equip);
                let mut x = lx;
                if batchable(rd) {
                    if put(ui, "menos", x, 40.0, "−", s.batch > 1, false) {
                        s.batch -= 1;
                    }
                    txt(p, Pos2::new(x + 60.0, ctrl_y + 18.0), Align2::CENTER_CENTER, s.batch.to_string(), Voz::Dado, 17.0, TINTA);
                    x += 80.0;
                    if put(ui, "mais", x, 40.0, "+", s.batch < top, false) {
                        s.batch += 1;
                    }
                    x += 44.0;
                    if put(ui, "tudo", x, 56.0, "Máx.", top > 1 && s.batch < top, false) {
                        s.batch = top;
                    }
                    x += 64.0;
                }
                let label = if check.owned {
                    if matches!(rd.outputs[0], Output::Station { .. }) { "Já instalada" } else { "Já equipado" }
                } else if check.pending {
                    "Trabalhando"
                } else if check.full {
                    "Vagas cheias"
                } else if !check.missing.is_empty() {
                    "Falta material"
                } else {
                    "Fabricar"
                };
                let w = 140.0f32.min(left.max.x - x);
                if put(ui, "fabricar", left.max.x - w, w, label, check.ok && ok_all, true) {
                    actions.push(UiAction::Start(r, s.batch));
                }
                // a ciência da receita, por cima da câmara
                if estilo::botao_glifo(ui, egui::Id::unique("estacao-ciencia"), Pos2::new(left.max.x - 10.0, line_y + 14.0), Glifo::Info) {
                    s.info = !s.info;
                }
                if s.info {
                    let quadro = Rect::from_min_max(left.min, Pos2::new(left.max.x, line_y - 8.0));
                    p.rect_filled(quadro.expand(2.0), 0.0, NEGRO);
                    // fica por cima das receitas: tocar no texto só fecha
                    if ui.interact(quadro, egui::Id::unique("estacao-info"), egui::Sense::click()).clicked() {
                        s.info = false;
                    }
                    let passos = rd.process.steps.iter().enumerate().map(|(i, s)| format!("{}. {s}", i + 1)).collect::<Vec<_>>().join("   ");
                    let mut y = quadro.min.y;
                    for (t, voz, tam, cor) in [(&rd.process.reaction, Voz::Linha, 15.0, TINTA), (&passos, Voz::Corpo, 11.5, tinta(0.74)), (&rd.process.note, Voz::Corpo, 11.5, tinta(0.9))] {
                        y += estilo::paragrafo(p, Pos2::new(lx, y), t.as_str(), voz, tam, cor, quadro.width()) + 5.0;
                    }
                }
            }
        }
    }
    // vagas: o que cada uma faz, com um traço por unidade; tocar troca os controles pelos daquela vaga
    let n = jobs.len().max(1);
    let cw = (left.width() - 6.0 * (n as f32 - 1.0)) / n as f32;
    for (i, j) in jobs.iter().enumerate() {
        let r = Rect::from_min_size(Pos2::new(lx + i as f32 * (cw + 6.0), jobs_y), Vec2::new(cw, 40.0));
        let resp = ui.interact(r, egui::Id::unique(("vaga", st.0, i)), egui::Sense::click());
        let on = s.slot_sel == Some(i);
        p.rect_filled(r, 0.0, tinta(if on { 0.18 } else { 0.07 }));
        let Some(j) = j else {
            txt(p, r.center(), Align2::CENTER_CENTER, format!("Vaga {} livre", i + 1), Voz::Corpo, 11.0, tinta(0.5));
            continue;
        };
        let ic = Rect::from_min_size(r.min + Vec2::new(4.0, 3.0), Vec2::splat(32.0));
        paint_icon(p, ic, icon_of(j.recipe.data().outputs[0]), Color32::WHITE);
        let pronto = j.ready || j.waiting_count > 0;
        let t = if j.leftover {
            "Sobra".into()
        } else if j.ready {
            "Pronto".into()
        } else if j.paused {
            "Pausa".into()
        } else {
            clock(j.remaining)
        };
        txt(p, Pos2::new(ic.max.x + 7.0, r.min.y + 14.0), Align2::LEFT_CENTER, t, Voz::Dado, 12.0, if pronto { PRONTO } else { TINTA });
        // até 10 traços; o da vez enche aos poucos
        let cells = j.batch.min(10) as usize;
        let per = j.batch as f64 / cells as f64;
        let bx0 = ic.max.x + 7.0;
        let cwid = ((r.max.x - 8.0 - bx0) - 2.0 * (cells as f32 - 1.0)) / cells as f32;
        for k in 0..cells {
            let done = j.units as f64 / per;
            let atual = (done + 1e-6).floor() as usize;
            let fill = if k < atual || j.ready { 1.0 } else if k == atual { j.unit_progress } else { 0.0 };
            estilo::regua(p, Pos2::new(bx0 + k as f32 * (cwid + 2.0), r.max.y - 11.0), cwid, fill as f32, if j.ready { PRONTO } else { ACENTO });
        }
        if resp.clicked() {
            s.slot_sel = if on { None } else { Some(i) };
            s.confirm_cancel = -10.0;
            s.info = false;
        }
    }
}

/// a câmara animada (core.ts): forno = cadinho que esquenta; bancada = mesa com dois lasers e a peça crescendo; eletrolisador =
/// célula com eletrodos e bolhas. A leitura principal fica embaixo.
#[allow(clippy::too_many_arguments)]
fn draw_chamber(p: &egui::Painter, r: Rect, st: StationId, jobs: &[Option<JobView>], speed: f64, working: bool, now: f64, dt: f64, s: &mut State) {
    p.rect_filled(r, 0.0, NEGRO);
    p.rect_stroke(r, 0.0, Stroke::new(1.0, tinta(0.35)), egui::StrokeKind::Inside);
    let run = jobs.iter().flatten().find(|j| !j.ready && !j.paused && !j.leftover);
    let t = now as f32;
    let inner = Rect::from_min_max(r.min + Vec2::new(8.0, 6.0), r.max - Vec2::new(8.0, 20.0));
    let reading: String = match st.data().chamber.as_str() {
        "heat" => {
            // calor (thermal.ts): sobe rápido com trabalho, esfria devagar sem ele
            let target = jobs
                .iter()
                .flatten()
                .filter(|j| !j.ready && !j.paused && !j.leftover)
                .map(|j| j.recipe.data().process.temp.unwrap_or(1200.0))
                .fold(0.0, f64::max);
            let target = if target > 0.0 { 22.0 + (target - 22.0) * speed.clamp(0.0, 1.0) } else { 22.0 };
            let tau = if target > s.temp { 1.4 } else { 3.2 };
            s.temp += (target - s.temp) * (1.0 - (-dt / tau).exp());
            let k = ((s.temp - 22.0) / 1500.0).clamp(0.0, 1.0) as f32;
            let glow = if k < 0.5 {
                Color32::from_rgb((60.0 + 380.0 * k) as u8, (30.0 + 60.0 * k) as u8, 20)
            } else {
                Color32::from_rgb(250, (60.0 + 330.0 * (k - 0.5)).min(235.0) as u8, (20.0 + 300.0 * (k - 0.5)) as u8)
            };
            let cru = Rect::from_center_size(inner.center() + Vec2::new(0.0, 6.0), Vec2::new(inner.width() * 0.6, inner.height() * 0.52));
            p.rect_filled(cru, 0.0, glow);
            p.line_segment([cru.left_top(), cru.left_bottom()], Stroke::new(2.0, tinta(0.7)));
            p.line_segment([cru.left_bottom(), cru.right_bottom()], Stroke::new(2.0, tinta(0.7)));
            p.line_segment([cru.right_bottom(), cru.right_top()], Stroke::new(2.0, tinta(0.7)));
            if k > 0.25 {
                for i in 0..6 {
                    let ph = (t * 1.3 + i as f32 * 0.37).fract();
                    let x = cru.min.x + cru.width() * ((i as f32 * 0.61).fract());
                    p.circle_filled(Pos2::new(x, cru.min.y - ph * 18.0), 1.4, glow.gamma_multiply(1.0 - ph));
                }
            }
            format!("{:.0} °C", s.temp)
        }
        "laser" => {
            let bed = Rect::from_min_max(Pos2::new(inner.min.x, inner.max.y - 2.0), inner.max);
            p.rect_filled(bed, 0.0, tinta(0.6));
            let prog = run.map_or(0.0, |j| j.progress) as f32;
            if prog > 0.0 {
                let h = (inner.height() - 10.0) * prog;
                let part = Rect::from_min_max(Pos2::new(bed.center().x - 16.0, bed.min.y - h), Pos2::new(bed.center().x + 16.0, bed.min.y));
                p.rect_filled(part, 0.0, tinta(0.75));
                if run.is_some() {
                    for side in [-1.0f32, 1.0] {
                        let from = Pos2::new(if side < 0.0 { inner.min.x } else { inner.max.x }, inner.min.y + 4.0);
                        let x = part.center().x + (t * 3.0 * side).sin() * 14.0;
                        p.line_segment([from, Pos2::new(x, part.min.y)], Stroke::new(1.2, ACENTO));
                    }
                }
            }
            format!("{:.0}%", prog * 100.0)
        }
        _ => {
            let cell = inner.shrink2(Vec2::new(inner.width() * 0.12, 0.0));
            p.rect_stroke(cell, 0.0, Stroke::new(1.0, tinta(0.5)), egui::StrokeKind::Inside);
            p.rect_filled(Rect::from_min_max(cell.min + Vec2::new(0.0, cell.height() * 0.3), cell.max), 0.0, Color32::from_rgb(28, 52, 78));
            for (i, side) in [0.3f32, 0.7].iter().enumerate() {
                let x = cell.min.x + cell.width() * side;
                p.line_segment([Pos2::new(x, cell.min.y + 2.0), Pos2::new(x, cell.max.y - 4.0)], Stroke::new(2.0, tinta(0.8)));
                if working {
                    // mais bolhas do lado do hidrogênio
                    let n = if i == 0 { 7 } else { 4 };
                    for b in 0..n {
                        let ph = (t * (0.6 + speed as f32) + b as f32 / n as f32).fract();
                        let y = cell.max.y - 6.0 - ph * (cell.height() * 0.7);
                        p.circle_stroke(Pos2::new(x + ((b as f32 * 1.7).sin()) * 5.0, y), 1.6 + b as f32 % 2.0, Stroke::new(1.0, Color32::from_rgb(200, 230, 255)));
                    }
                }
            }
            format!("{:.1} kW", st.data().kw * if run.is_some() { speed } else { 0.0 })
        }
    };
    let cor = if working { TINTA } else { tinta(0.6) };
    txt(p, r.center_bottom() - Vec2::new(0.0, 3.0), Align2::CENTER_BOTTOM, reading, Voz::Dado, 12.0, cor);
}

/// onde fica o espaço `i` do inventário numa tela deste tamanho (pontos): para o roteiro jogado tocar nele
pub fn slot_rect(screen: Rect, i: usize) -> Rect {
    layout(screen).slots[i]
}

/// onde fica a entrada da estação numa tela deste tamanho
pub fn input_rect(screen: Rect) -> Rect {
    station_rects(layout(screen).left).input
}
