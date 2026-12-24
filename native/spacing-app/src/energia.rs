//! O console de energia da base (porte do PowerPanel.ts do jogo web): quanto sol chega, quanto se gera e se pede, a bateria, quem
//! consome e como está cada painel.
use egui::{Align2, Pos2, Vec2};
use spacing_core::rules::StationId;

use crate::estilo::{self, tinta, txt, Voz, AVISO, TINTA};
use crate::game::Game;
use crate::hud::UiAction;

pub fn draw(ctx: &egui::Context, g: &Game, _actions: &mut Vec<UiAction>) {
    let tela = ctx.content_rect();
    egui::Area::new(egui::Id::unique("tela-energia")).fixed_pos(Pos2::ZERO).order(egui::Order::Middle).fade_in(false).show(ctx, |ui| {
        ui.set_min_size(tela.size());
        let p = ui.painter().clone();
        estilo::folha(&p, tela, "Energia da base", 0.93);
        let e = &g.power;
        let (x0, x1) = (tela.min.x + 28.0, tela.max.x - 28.0);
        let falta = e.satisfaction < 1.0;
        // os três números que explicam tudo
        let num = |v: f64| format!("{v:.2}").replace('.', ",");
        let col = (x1 - x0) / 3.0;
        for (i, (nome, valor, un, cor)) in [
            ("Sol chegando", format!("{:.0}", e.sun * 100.0), "%", TINTA),
            ("Gerando", num(e.generation), "kW", TINTA),
            ("Pedido", num(e.demand), "kW", if falta { AVISO } else { TINTA }),
        ]
        .into_iter()
        .enumerate()
        {
            let x = x0 + col * i as f32;
            txt(&p, Pos2::new(x, 78.0), Align2::LEFT_TOP, nome, Voz::Corpo, 12.0, tinta(0.74));
            let r = txt(&p, Pos2::new(x, 90.0), Align2::LEFT_TOP, valor, Voz::Leve, 40.0, cor);
            txt(&p, Pos2::new(r.max.x + 6.0, r.max.y - 12.0), Align2::LEFT_BOTTOM, un, Voz::Corpo, 13.0, tinta(0.74));
        }
        // bateria
        let y = 164.0;
        txt(&p, Pos2::new(x0, y), Align2::LEFT_TOP, "Bateria", Voz::Corpo, 12.0, tinta(0.74));
        txt(&p, Pos2::new(x1, y), Align2::RIGHT_TOP, format!("{:.0} de {:.0} kJ", e.battery, e.capacity()), Voz::Dado, 12.0, TINTA);
        estilo::regua(&p, Pos2::new(x0, y + 20.0), x1 - x0, (e.battery / e.capacity()) as f32, TINTA);
        if falta {
            txt(&p, Pos2::new(x0, y + 28.0), Align2::LEFT_TOP, format!("Falta energia: as máquinas andam a {:.0}%.", e.satisfaction * 100.0), Voz::Corpo, 12.0, AVISO);
        }
        // quem consome, e os painéis
        let y0 = 218.0;
        let meio = (x0 + x1) * 0.5;
        let linhas = ((tela.max.y - 20.0 - y0 - 24.0) / 20.0).max(1.0) as usize;
        let coluna = |x: f32, larg: f32, nome: &str, itens: &[(String, String)], vazio: &str| {
            txt(&p, Pos2::new(x, y0), Align2::LEFT_TOP, nome, Voz::Linha, 17.0, TINTA);
            if itens.is_empty() {
                estilo::paragrafo(&p, Pos2::new(x, y0 + 26.0), vazio, Voz::Corpo, 12.0, tinta(0.74), larg);
            }
            // o que não cabe vira uma linha com a conta do resto
            let cabe = if itens.len() > linhas { linhas - 1 } else { itens.len() };
            for (i, (a, b)) in itens.iter().take(cabe).enumerate() {
                let at = Pos2::new(x, y0 + 26.0 + 20.0 * i as f32);
                txt(&p, at, Align2::LEFT_TOP, a.as_str(), Voz::Corpo, 12.0, tinta(0.85));
                txt(&p, at + Vec2::new(larg, 0.0), Align2::RIGHT_TOP, b.as_str(), Voz::Dado, 12.0, TINTA);
            }
            if itens.len() > cabe {
                txt(&p, Pos2::new(x, y0 + 26.0 + 20.0 * cabe as f32), Align2::LEFT_TOP, format!("e mais {}", itens.len() - cabe), Voz::Corpo, 12.0, tinta(0.6));
            }
        };
        let cargas: Vec<(String, String)> = e
            .last_loads
            .iter()
            .map(|l| {
                let nome = match l.id.as_str() {
                    "life" => "Suporte de vida".to_string(),
                    "suit" => "Recarga do traje".to_string(),
                    id => StationId::parse(id).map_or(id.to_string(), |s| s.data().name.clone()),
                };
                (nome, format!("{} kW", num(l.kw)))
            })
            .collect();
        let mut paineis = vec![("Telhado da base".to_string(), format!("{} kW", num(e.roof_kw())))];
        paineis.extend(e.panels.iter().map(|q| {
            let estado = if q.linked { format!("{} kW, {:.0}% de luz", num(q.kw), q.light * 100.0) } else { "longe do cabo".to_string() };
            (format!("Painel em {}, {}", q.x, q.z), estado)
        }));
        coluna(x0, meio - x0 - 24.0, "Consumo", &cargas, "Nada ligado agora.");
        coluna(meio + 24.0, x1 - meio - 24.0, "Geração", &paineis, "");
        if e.panels.is_empty() {
            estilo::paragrafo(&p, Pos2::new(meio + 24.0, y0 + 50.0), "Nenhum painel no chão. Fabrique na bancada e coloque perto da base.", Voz::Corpo, 12.0, tinta(0.74), x1 - meio - 24.0);
        }
    });
}
