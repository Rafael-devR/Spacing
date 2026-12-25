# Modelos 3D do jogo nativo (Blender por script)

Cada `.py` gera um `.glb` de `native/assets/models/`: `habitat` (a base por fora), `lander` (módulo e bandeira), `greenhouse` (estufa
em obra e pronta) e `farm` (canteiro, solo e batata). Os outros modelos (astronauta, interior da base, móveis, máquinas, meteoro) ainda
são os do jogo web; os scripts deles estão na branch `web`.

```bash
python3 -m venv ~/blender && ~/blender/bin/pip install bpy        # o Blender como módulo do Python, sem janela
cd native/tools/models && ~/blender/bin/python lander.py -- /tmp/glb/lander.glb

# ver no jogo de verdade, sem recompilar (15 fotos de perto; SPACING_FOTOS=base filtra pelo nome; `marte` troca o planeta)
SPACING_MODELOS=/tmp/glb target/release/spacing --modelos /tmp/fotos
```

Aprovou? Copie o `.glb` para `native/assets/models/`, compile e rode `cargo test -p spacing-app --release` (o teste confere os nomes que
o jogo procura e o teto de triângulos).

- **Acabamento:** vai no alfa da cor (`lib.paint(..., fim=...)`): `FOSCO`, `tinta(0..1)` ou `metal(0..1)`. Quem lê é
  `spacing-render/src/shaders/model.wgsl`: metal e superfície lisa refletem o chão, o céu e o sol.
- **Curvas:** `lib.smooth(peça)` por último. Sem isso a peça fica facetada (bom para folha dourada amassada).
- **Nomes de nós são contrato:** o jogo procura por eles (`door_l`, `leg_0`, `lamp_0`, `fx_led`, `floor_low`...).
