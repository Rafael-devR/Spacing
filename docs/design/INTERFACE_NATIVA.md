# Interface do jogo nativo

> Refeita do zero em 2026-12-24 a pedido do dono: minimalista, espaço, cinema, NASA. O desenho anterior (fonte de pixel, azul-marinho com
> ciano, caixas translúcidas, letras em círculos) foi descartado; está no histórico do git.

## A ideia

O mundo é a interface. Os menus ficam sobre o jogo de verdade, nunca sobre um desenho chapado, e o HUD é tinta branca nas bordas
escurecidas do quadro, como num filme.

- **Uma cor de acento só**, o laranja internacional dos trajes (`#FF5B1F`): o escolhido e o objetivo. O resto é branco quente e preto.
  Âmbar, vermelho e verde são estados (atenção, perigo, pronto), nunca enfeite.
- **Nenhuma caixa arredondada.** Texto sobre o mundo ganha um véu em degradê; aviso é legenda de filme; botão de texto é um retângulo reto.
- **Nenhuma letra faz papel de ícone.** Os ícones são desenhados em traço (`estilo::Glifo`).
- **Um botão branco por tela:** a ação principal.
- **Número é dado do jogo.** Nada de coordenada ou código inventado para parecer técnico.

## Onde está cada coisa (`native/spacing-app/src/`)

| Arquivo | O quê |
| --- | --- |
| `estilo.rs` | cores, letras, véus, réguas, botões, ícones e o logotipo. Tela nova usa daqui. |
| `fontes.rs` | Jost (linhagem da Futura) nos títulos e menus; B612 (feita para cabines da Airbus) em textos e números. As duas são OFL. |
| `vitrine.rs` | a tomada 3D do título: câmera, astronauta e, na Lua, céu preto com a Terra (`Cine`, em `spacing-render`) |
| `telas.rs` | título, configurações, pausa, controles, carregamento |
| `hud.rs` | telemetria, objetivo, barra de itens, ação, legendas, cartões, botões de toque |
| `items_screen.rs` · `energia.rs` · `map.rs` | mochila e estações · energia da base · mapa |

## Decisões que não são óbvias

- **A tela mistura transparência em espaço linear.** Um preto a 50% quase não aparece sobre o chão claro da Lua. `estilo::veu(a)`
  compensa: use-o sempre que precisar escurecer.
- **O mundo da vitrine nunca fica em `App::game`.** Ele tem campo próprio (`cenario`), para o salvamento automático não gravar o
  cenário por cima do progresso do jogador.
- **A vitrine tem semente fixa** (12345): o enquadramento foi escolhido para aquela montanha.
- **Modo de teste** (Configurações): FPS, botões de diagnóstico, meteoro e troca de planeta. Desligado por padrão, porque trocar de
  planeta é da história do jogo.
- **O botão do mapa só aparece** depois que o Mapa é fabricado.

## Conferir sem o celular

`spacing --telas <pasta>` fotografa os menus, a energia, o mapa e o HUD em perigo; `--captura` e `--roteiro`, o resto. As fotos saem em
844×390 pontos, com densidade 2.
