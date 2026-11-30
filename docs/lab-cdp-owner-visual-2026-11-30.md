# Auditoria visual 1080p do /lab — 30/11/2026

`scripts/lab-cdp-owner-visual.mjs` abriu o Chromium real `:9223`, aplicou
`Emulation.setDeviceMetricsOverride` para **1920×1080** e clicou cada link da
fixed-nav com `Input.dispatchMouseEvent`.

## Resultado

Todos os 8 destinos foram clicados; em todos, a nav e o alvo permaneceram
visíveis:

| destino | controles visíveis | topo do alvo | screenshot after |
|---|---:|---:|---|
| Top | 170/240 | 894,4 | `00-top.png` |
| Nascimento | 68/240 | 120,4 | `01-1-como-o-modelo-nasceu-after.png` |
| Vivo | 17/240 | 120,4 | `02-2-acordar-o-modelo-role-after.png` |
| A/B | 32/240 | 119,8 | `03-3-juizo-a-b-votos-after.png` |
| Arquitetura | 15/240 | 119,5 | `04-4-arquitetura-real-after.png` |
| 2D | 13/240 | 119,6 | `05-5-como-ele-pensa-2d-after.png` |
| Galeria | 23/240 | 119,8 | `06-6-amostras-e-tags-after.png` |
| 3D | 15/240 | 271,9 | `90-3d-after.png` |

A altura do documento variou de 12.485 para 15.317 px quando as seções
recolhidas foram abertas. As imagens foram inspecionadas: nav, A/B, 2D e 3D
renderizam em 1080p.

Manifesto completo: `docs/lab-cdp-owner-visual-2026-11-30.json`.
Galeria de screenshots preservada em
`/tmp/lab-cdp-owner-visual-2026-11-30/` e enviada ao owner da lane UI por
DM. Nenhum arquivo de UI foi editado e nenhum serviço foi reiniciado.
