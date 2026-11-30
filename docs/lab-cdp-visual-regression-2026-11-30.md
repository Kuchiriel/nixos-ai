# Checker de regressão visual 1080p do /lab — 30/11/2026

`scripts/lab-cdp-visual-regression.mjs` usa o manifesto 30/11 como baseline e
reexecuta `lab-cdp-owner-visual.mjs`. Para cada um dos 6 links fixed-nav + 3D,
exige:

- link clicado;
- `navVisible=true`;
- `targetVisible=true`;
- topo do alvo entre 108–140 px (3D: 240–310 px);
- `controlsVisible>0`;
- screenshot after >1 KiB;
- zero erros de console.

Também compara hashes, contagens e posições com o baseline.

## Resultado atual

| destino | resultado | delta de topo | delta controls | hash |
|---|---|---:|---:|---|
| Nascimento | passou | 0,00 px | -55 | mudou |
| Vivo | passou | -0,33 px | 0 | mudou |
| A/B | passou | +0,17 px | -3 | mudou |
| Arquitetura | passou | +0,67 px | 0 | mudou |
| 2D | passou | +0,17 px | 0 | mudou |
| Galeria | passou | +0,17 px | -3 | mudou |
| **3D** | **FALHOU** | **-62,83 px** | -3 | mudou |

O 3D continua clicável, nav/alvo visíveis, 12 controles visíveis, screenshot
143.536 B e zero console errors, mas ficou em `targetTop=209,09 px`, fora da
faixa contratual 240–310 px. As outras 6 assinaturas passaram.

Resultado agregado: `ok=false`, **6/7 checks passaram**, regressão isolada no
3D. O checker não mascarou nem afrouxou o limite.

Evidência: `docs/lab-cdp-visual-regression-2026-11-30.json`; screenshots e
manifesto atuais em `/tmp/lab-cdp-visual-regression-current-2026-11-30b/`.

Nenhum arquivo de UI foi editado e nenhum serviço foi reiniciado.
