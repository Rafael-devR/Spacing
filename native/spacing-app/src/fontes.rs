//! As fontes do jogo (SIL OFL, em `assets/fonts/`): Jost, da linhagem da Futura (a letra da placa da Apollo 11), nos títulos e
//! menus; B612, feita para as telas de cabine da Airbus, nos textos pequenos e nos números (os
//! algarismos dela têm todos a mesma largura: a conta muda sem o texto pular). Quem escolhe entre elas é `estilo::Voz`.
use std::sync::Arc;

use egui::{FontData, FontDefinitions, FontFamily};

pub const LEVE: &str = "jost-leve";
pub const LINHA: &str = "jost";
pub const FORTE: &str = "jost-forte";

const FONTES: [(&str, &[u8]); 4] = [
    (LEVE, include_bytes!("../../assets/fonts/jost/Jost-Light.ttf")),
    (LINHA, include_bytes!("../../assets/fonts/jost/Jost-Regular.ttf")),
    (FORTE, include_bytes!("../../assets/fonts/jost/Jost-SemiBold.ttf")),
    ("b612", include_bytes!("../../assets/fonts/b612/B612-Regular.ttf")),
];

/// B612 nas duas famílias padrão do egui; as Jost ganham famílias com nome
pub fn install(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    for (nome, dados) in FONTES {
        fonts.font_data.insert(nome.into(), Arc::new(FontData::from_static(dados)));
    }
    fonts.families.entry(FontFamily::Proportional).or_default().insert(0, "b612".into());
    fonts.families.entry(FontFamily::Monospace).or_default().insert(0, "b612".into());
    for nome in [LEVE, LINHA, FORTE] {
        fonts.families.insert(FontFamily::Name(nome.into()), vec![nome.into(), "b612".into()]);
    }
    ctx.set_fonts(fonts);
}
