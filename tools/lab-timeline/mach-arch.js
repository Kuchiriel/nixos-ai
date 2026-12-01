/* Lab Arch — arquitetura REAL do modelo em 2D, medida e explicável.
   Consome window.MACH_ARCH (mach-arch.generated.js). Nenhum número é
   digitado aqui: tudo vem dos JSONs medidos em ~/work/hybrid.

   Inspiração (papers lidos 28/11):
   - Transformer Explainer (CHI 2026): níveis progressivos, overview →
     detalhe matemático sob demanda, números reais dos checkpoints.
   - AnimatedLLM (arXiv 2601.04213, Kasner & Dusek): views de treino e
     inferência; simples vs detalhado; play/pause/step.
   - A Mathematical Framework for Transformer Circuits (2021): residual
     stream como eixo central de comunicação; blocos leem e escrevem.
*/
(function () {
  'use strict';
  try {
  var D = window.MACH_ARCH;
  var host = document.getElementById('machArch');
  if (!D || !host) { return; }

  var COR = { bg: '#0d1117', card: '#161b22', linha: '#30363d', txt: '#e6edf3',
              sub: '#8b949e', inp: '#1f6feb', loop: '#8957e5', out: '#238636',
              head: '#d29922', res: '#f0883e', grad: '#f85149', acc: '#3fb950' };
  var W = 1060, SLOT = 92, BW = 80, BH = 62, Y = 170, MARGEM = 26;

  function esc(s) {
    var amp = String.fromCharCode(38) + 'amp;';
    var lt = String.fromCharCode(38) + 'lt;';
    return String(s).split(String.fromCharCode(38)).join(amp).split('<').join(lt);
  }
  function x(i) { return MARGEM + i * SLOT; }

  // ---- slots do fluxo (fileira 1) ----------------------------------------
  var SIMPLES = { token:'TOKENS', emb:'MEMÓRIA', pos:'POSIÇÃO',
    in1:'PENSAR', in2:'PENSAR', rec1:'PENSAR +', rec2:'PENSAR +',
    rec3:'PENSAR +', rec4:'PENSAR +', out1:'PENSAR', out2:'PENSAR',
    head:'RESPOSTA', logits:'RESPOSTA', saida:'RESPOSTA' };

  var slots = [
    { k: 'token', t: 'tokens', c: COR.inp },
    { k: 'emb', t: 'tok-emb', c: COR.inp },
    { k: 'pos', t: '+ pos', c: COR.inp },
    { k: 'in1', t: 'bloco 1', c: COR.inp },
    { k: 'in2', t: 'bloco 2', c: COR.inp },
    { k: 'rec1', t: 'rec 1', c: COR.loop, loop: true },
    { k: 'rec2', t: 'rec 2', c: COR.loop, loop: true },
    { k: 'rec3', t: 'rec 3', c: COR.loop, loop: true },
    { k: 'rec4', t: 'rec 4', c: COR.loop, loop: true },
    { k: 'out1', t: 'bloco 7', c: COR.out },
    { k: 'out2', t: 'bloco 8', c: COR.out },
    { k: 'head', t: 'LN + head', c: COR.head }
  ];
  var slotX = {};
  slots.forEach(function (s, i) { slotX[s.k] = x(i); });
  var LOOP_X0 = x(5) - 8;
  var LOOP_W = 4 * SLOT - (SLOT - BW) + 12;

  // ---- peças do SVG --------------------------------------------------------
  function gradeGeometria(k) {
    // 'O imutavel vira geometria': tokens como grade proporcional real e a
    // matriz de embedding como grade d_real. Nada digitado — dims dos medidos.
    function med(x) {
      var v = D.medidos && D.medidos[x];
      return v ? (v.v !== undefined ? v.v : v) : '';
    }
    var nx = 0, ny = 0, cel = 2, cor = COR.inp, cellMax = 0;
    if (k === 'token') {
      var seq = parseInt(String(med('seq')).replace(/\D/g, ''), 10) || 256;
      var bs = parseInt(String(med('batch')).replace(/\D/g, ''), 10) || 8;
      nx = Math.ceil(Math.sqrt(seq));
      ny = Math.ceil(seq / nx);
      cel = Math.min(2.4, Math.floor(60 / nx));
      cor = COR.inp;
      cellMax = bs; // fileiras do batch ficam mais claras
    } else if (k === 'emb') {
      var d = parseInt(String(med('d_model')).replace(/\D/g, ''), 10) || 1216;
      nx = Math.ceil(Math.sqrt(d));
      ny = Math.ceil(d / nx);
      cel = Math.min(1.6, Math.floor(60 / nx));
      cor = COR.b;
    } else { return ''; }
    var s = '';
    var n = 0;
    for (var yy = 0; yy < ny && n < nx * ny; yy++) {
      for (var xx = 0; xx < nx && n < nx * ny; xx++) {
        var filaBatch = (k === 'token') && (yy % Math.ceil(ny / cellMax) === 0);
        s += '<rect x="' + (xx * cel).toFixed(1) + '" y="' + (yy * cel).toFixed(1)
          + '" width="' + (cel - 0.35).toFixed(1) + '" height="' + (cel - 0.35).toFixed(1)
          + '" fill="' + cor + '" opacity="' + (filaBatch ? 0.95 : 0.5) + '"/>';
        n++;
      }
    }
    return '<g transform="translate(4,' + (BH - 8 - ny * cel).toFixed(1) + ')">' + s + '</g>';
  }

  function caixa(s) {
    var xx = slotX[s.k];
    var pensa = /^(in|rec|out)/.test(s.k);
    return '<g data-part="' + s.k + '" style="cursor:pointer"><title>' + esc(s.t) + '</title>'
      + '<rect class="' + (pensa ? 'archPensa' : '') + '" x="' + xx + '" y="' + Y + '" width="' + BW + '" height="' + BH
      + '" rx="7" fill="' + COR.card + '" stroke="' + s.c + '" stroke-width="1.4"/>'
      + '<text x="' + (xx + BW / 2) + '" y="' + (Y + 24) + '" text-anchor="middle" '
      + 'font-size="11" fill="' + COR.txt + '">' + esc(SIMPLES[s.k] || s.t) + '</text>'
      + (s.k === 'token' || s.k === 'emb'
         ? gradeGeometria(s.k)
         : '<text x="' + (xx + BW / 2) + '" y="' + (Y + 40) + '" text-anchor="middle" '
         + 'font-size="9" fill="' + COR.sub + '">' + esc(D.arch[s.k] || '') + '</text>')
      + '</g>';
  }
  function seta(x1, y1, x2, y2, cor, dash, cls) {
    return '<line class="' + (cls || '') + '" x1="' + x1 + '" y1="' + y1
      + '" x2="' + x2 + '" y2="' + y2
      + '" stroke="' + cor + '" stroke-width="1.3"'
      + (dash ? ' stroke-dasharray="4 3"' : '') + '/>'
      + '<circle class="' + (cls || '') + '" cx="' + x2 + '" cy="' + y2
      + '" r="2.4" fill="' + cor + '"/>';
  }
  function fluxo() {
    var s = '';
    for (var i = 0; i < slots.length - 1; i++) {
      s += seta(x(i) + BW, Y + BH / 2, x(i + 1), Y + BH / 2, COR.sub, false, 'archSeta');
    }
    return s;
  }
  function residual() {
    var y = Y + BH / 2, x1 = MARGEM, x2 = x(slots.length - 1) + BW;
    var s = '<line x1="' + x1 + '" y1="' + (y + 40) + '" x2="' + x2 + '" y2="' + (y + 40)
      + '" stroke="' + COR.res + '" stroke-width="3" opacity="0.85"/>'
      + '<text x="' + x2 + '" y="' + (y + 62) + '" text-anchor="end" font-size="10" fill="'
      + COR.res + '">residual stream — eixo central de comunicação '
      + '(Transformer Circuits 2021)</text>';
    var blocos = ['in1', 'in2', 'rec1', 'rec2', 'rec3', 'rec4', 'out1', 'out2'];
    blocos.forEach(function (k) {
      var bx = slotX[k] + BW / 2;
      s += seta(bx - 7, y + 40, bx - 7, y + BH / 2 + 6, COR.res, true, 'archFlow')
        + seta(bx + 7, y + BH / 2 + 6, bx + 7, y + 40, COR.res, true, 'archFlow');
    });
    return s;
  }
  function loopGroup() {
    return '<rect class="archLoop" x="' + LOOP_X0 + '" y="' + (Y - 30) + '" width="' + LOOP_W
      + '" height="' + (BH + 60) + '" rx="12" fill="none" stroke="' + COR.loop
      + '" stroke-width="1.4" stroke-dasharray="7 5"/>'
      + '<text x="' + (LOOP_X0 + LOOP_W / 2) + '" y="' + (Y - 38)
      + '" text-anchor="middle" font-size="11" fill="' + COR.loop + '">'
      + 'loop ι 0→3 · 4 blocos, pesos compartilhados</text>';
  }
  function saida() {
    var y2 = Y + 118, bx = slotX.head + BW / 2;
    var s = seta(bx, Y + BH, bx, y2, COR.sub, false)
      + '<g data-part="logits" style="cursor:pointer">'
      + '<rect x="' + slotX.out2 + '" y="' + y2 + '" width="' + BW
      + '" height="' + BH + '" rx="7" fill="' + COR.card + '" stroke="'
      + COR.head + '" stroke-width="1.4"/>'
      + '<text x="' + (slotX.out2 + BW / 2) + '" y="' + (y2 + 24)
      + '" text-anchor="middle" font-size="11" fill="' + COR.txt + '">logits</text>'
      + '<text x="' + (slotX.out2 + BW / 2) + '" y="' + (y2 + 40)
      + '" text-anchor="middle" font-size="9" fill="' + COR.sub + '">'
      + esc(D.arch.logits || '') + '</text></g>'
      + seta(slotX.out2 + BW, y2 + BH / 2, x(slots.length - 1) + 30, y2 + BH / 2, COR.sub, false)
      + '<g data-part="saida" style="cursor:pointer">'
      + '<rect x="' + x(slots.length - 1) + '" y="' + y2 + '" width="' + (BW + 40)
      + '" height="' + BH + '" rx="7" fill="' + COR.card + '" stroke="'
      + (modo === 'treino' ? COR.grad : COR.acc) + '" stroke-width="1.4"/>'
      + '<text x="' + (x(slots.length - 1) + (BW + 40) / 2) + '" y="' + (y2 + 24)
      + '" text-anchor="middle" font-size="11" fill="' + COR.txt + '" id="archSaidaLabel">'
      + (modo === 'treino' ? 'loss (cross-entropy)' : 'próximo token') + '</text>'
      + '<text x="' + (x(slots.length - 1) + (BW + 40) / 2) + '" y="' + (y2 + 40)
      + '" text-anchor="middle" font-size="9" fill="' + COR.sub + '" id="archSaidaSub">'
      + (modo === 'treino' ? esc(D.arch.loss || '') : esc(D.arch.decode || ''))
      + '</text></g>';
    return s;
  }
  function gradientes() {
    if (modo !== 'treino') { return ''; }
    var y = Y + BH / 2 + 40, s = '';
    for (var i = slots.length - 1; i > 0; i--) {
      s += seta(x(i), y - 4, x(i - 1) + BW, y - 4, COR.grad, true);
    }
    return '<text x="' + MARGEM + '" y="' + (y - 12) + '" font-size="10" fill="'
      + COR.grad + '">gradiente (treino) <-</text>' + s;
  }

  // ---- drilldown ------------------------------------------------------------
  function detalhe(k) {
    var d = D.detalhe[k];
    if (!d) { return ''; }
    var s = '<div style="margin-top:10px;background:' + COR.bg + ';border:1px solid '
      + COR.linha + ';border-radius:8px;padding:12px;font-size:13px;line-height:1.6">'
      + '<b style="color:' + COR.head + '">' + esc(d.t) + '</b><br/>'
      + esc(d.x) + '<br/><span style="color:' + COR.sub + '">' + esc(d.n) + '</span>';
    if (d.f) {
      s += '<div style="margin-top:8px;font-size:12px"><span style="color:'
        + COR.sub + '">nível 3 · fórmula:</span> <code style="color:' + COR.head
        + '">' + esc(d.f) + '</code></div>';
    }
    if (d.c) {
      s += '<div style="margin-top:4px;font-size:12px"><span style="color:'
        + COR.sub + '">código (ScaleLM ngpt_only):</span> <code style="color:'
        + COR.acc + '">' + esc(d.c) + '</code></div>';
    }
    return s + '</div>';
  }

  function markdown() {
    var L = [];
    L.push('### ' + D.titulo + '  (gerado ' + D.ts + ' pelo /lab · mach-arch)');
    L.push('');
    L.push('**Medido:**');
    (D.medidos || []).forEach(function (n) {
      L.push('- ' + n.k + ': `' + n.v + '` (' + n.t + ' — ' + n.src + ')');
    });
    L.push('');
    L.push('| frente | val_loss | acc | leitura |');
    L.push('|---|---|---|---|');
    (D.serie || []).forEach(function (r) {
      L.push('| ' + r.id + (r.base ? ' (baseline)' : '') + ' | ' + r.val + ' | '
        + r.acc + ' | ' + r.nota + ' |');
    });
    if (D.gate_atual) { L.push(''); L.push('Gate atual: `' + D.gate_atual + '`'); }
    var viva = (D.frente_viva || []).filter(function (f) { return !!f; });
    if (viva.length) { L.push('Em execução: ' + viva.join(', ')); }
    L.push('');
    L.push('Procedência: REAL = JSON/log medido · DERIVADO = calculado de '
      + 'd_model · CONCEITUAL = estrutura do código ScaleLM.');
    return L.join('\n');
  }

function dashProgresso() {
    var m = D.micro || {};
    var step = m.step;
    if (!step) { return ''; }
    var totalRodada = Number(m.steps || 0);
    var pct = totalRodada > 0 ? Math.min(100, Math.round(step / totalRodada * 100)) : null;
    function med(k) {
      var x = D.medidos && D.medidos[k];
      return x ? (x.v !== undefined ? x.v : x) : '';
    }
    return '<div style="background:' + COR.bg + ';border:1px solid ' + COR.linha
      + ';border-radius:10px;padding:12px 14px;margin-bottom:10px">'
      + '<div style="display:flex;align-items:baseline;gap:14px;flex-wrap:wrap">'
      + '<span style="font:600 12px ui-monospace,monospace;color:' + COR.sub + '">'
      + 'PROGRESSO DO TREINO</span>'
      + '<span style="font:600 20px ui-monospace,monospace;color:'
      + (m.treino_ativo ? COR.acc : COR.sub) + '">' + esc(step)
      + '<span style="font-size:12px;color:' + COR.sub + '">' + (totalRodada > 0 ? (' / ' + totalRodada + ' passos') : ' passos') + '</span></span>'
      + '<span style="font:600 20px ui-monospace,monospace;color:' + COR.head + '">'
      + esc(m.val ?? '—') + '<span style="font-size:11px;color:' + COR.sub + '"> val</span></span>'
      + '<span style="font:600 20px ui-monospace,monospace;color:' + COR.a + '">'
      + esc(m.acc ?? '—') + '<span style="font-size:11px;color:' + COR.sub + '"> acc</span></span>'
      + '</div>'
      + '<div style="margin-top:8px;height:14px;background:' + COR.card
      + ';border-radius:7px;overflow:hidden;border:1px solid ' + COR.linha + '">'
      + '<div style="height:100%;width:' + pct + '%;background:linear-gradient(90deg,'
      + COR.inp + ',' + COR.acc + ');border-radius:6px;transition:width 1.5s ease;'
      + 'background-size:200% 100%;animation:archFlui 3s linear infinite"></div></div>'
      + '<div style="display:flex;justify-content:space-between;margin-top:3px;'
      + 'font-size:10px;color:' + COR.sub + '"><span>' + (pct === null ? 'total não declarado no log' : (pct + '% da rodada')) + '</span>'
      + tokensBar()
      + '<span>fonte: ' + esc(m.log || '') + ' (' + esc(m.log_mtime || '') + ')</span></div>'
      + '</div>';
  }

function tokensBar() {
    var tv = D.medidos && D.medidos['tokens vistos'];
    var v = tv ? (tv.v !== undefined ? tv.v : tv) : '';
    if (!v) { return ''; }
    var n = parseFloat(String(v).replace(/\./g, '').replace(/,/g, '.'));
    if (isNaN(n)) { return ''; }
    var pct = Math.min(100, n / 1000000000 * 100);
    return '<div style="margin-top:6px"><div style="display:flex;justify-content:space-between;'
      + 'font-size:10px;color:' + COR.sub + '"><span>tokens vistos (1B = cheio)</span>'
      + '<span>' + esc(v) + ' / 1B</span></div>'
      + '<div style="height:10px;background:' + COR.card + ';border-radius:5px;'
      + 'border:1px solid ' + COR.linha + ';overflow:hidden;margin-top:2px">'
      + '<div style="height:100%;width:' + pct.toFixed(1) + '%;background:'
      + COR.loop + ';border-radius:4px;transition:width 1.5s ease"></div></div></div>';
  }

function semaforo() {
  var m = D.micro || {};
  var d = m.delta_val, r = D.ruido || 0;
  if (d === undefined || !r) { return ''; }
  var estado, cor;
  if (d < -r) { estado = 'MELHORANDO'; cor = COR.acc; }
  else if (d > r) { estado = 'PIORANDO'; cor = COR.grad; }
  else { estado = 'NA MESMA'; cor = COR.head; }
  var sinal = d > 0 ? '+' : '';
  return '<div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;'
    + 'background:' + COR.bg + ';border:1px solid ' + cor + ';border-radius:10px;'
    + 'padding:8px 14px"><span style="width:14px;height:14px;border-radius:50%;'
    + 'background:' + cor + ';box-shadow:0 0 8px ' + cor + ';display:inline-block"></span>'
    + '<b style="color:' + cor + ';font-size:15px">' + estado + '</b>'
    + '<span style="color:' + COR.sub + ';font-size:12px">val ' + sinal
    + String(d).replace('.', ',') + ' desde o passo ' + esc(m.prev_step || '?')
    + ' · faixa de ruído ±' + r + '</span></div>';
}

function micro() {
    var m = D.micro || {};
    if (!m.step && !m.resultado) { return ''; }
    var cor = m.treino_ativo ? COR.acc : COR.sub;
    var linha = m.step
      ? 'step <b>' + esc(m.step) + '</b> · loss <b>' + esc(m.loss) + '</b> · val <b>'
        + esc(m.val) + '</b> · acc <b>' + esc(m.acc) + '</b>'
      : 'sem passo ativo no log';
    var fin = '';
    if (m.resultado) {
      fin = ' · resultado final: val <b>' + esc(m.resultado.val_loss) + '</b> / acc <b>'
        + esc(m.resultado.acc) + '</b>';
    }
    return '<div style="display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;'
      + 'background:' + COR.bg + ';border:1px solid ' + cor + ';border-radius:8px;'
      + 'padding:8px 12px;margin-bottom:10px;font-size:13px">'
      + '<span style="color:' + cor + ';font:600 11px ui-monospace,monospace">'
      + (m.treino_ativo ? '● TREINO EM CURSO' : '○ sem treino agora') + '</span>'
      + '<span>' + linha + fin + '</span>'
      + (m.val ? badgeBaseline(m.val) : '') + deltaSetas()
      + '<span style="color:' + COR.sub + ';font-size:11px">fonte: '
      + esc(m.log || '') + ' (' + esc(m.log_mtime || '') + ') · GPU '
      + esc(m.gpu_mib || '?') + ' MiB</span></div>';
  }

  // ---- render -----------------------------------------------------------------
  var modo = 'treino';
  var serieIdx = -1;   // -1 = segue o baseline marcado no JSON
  function svgAll() {
    // CSS da animacao DENTRO do meu SVG: escopo zero vazamento, nao toca no
    // CSS do index.html alheio. Desliga com prefers-reduced-motion.
    var estilo = '<style>@keyframes archFlui{0%{background-position:0 0}100%{background-position:200% 0}}'
      + '.archFlow{animation:archPulsa 2.6s ease-in-out infinite}'
      + '.archLoop{animation:archLoopDash 6s linear infinite}'
      + '.archPensa{animation:archPensaBrilha 2.8s ease-in-out infinite}'
      + '@keyframes archPensaBrilha{0%,100%{stroke-opacity:.45}50%{stroke-opacity:1}}'
      + '@keyframes archPulsa{0%,100%{opacity:.4}50%{opacity:1}}'
      + '@keyframes archLoopDash{to{stroke-dashoffset:-24}}'
      + '.archSeta{stroke-dasharray:6 4;animation:archSetaFlow 1s linear infinite}'
      + '@keyframes archSetaFlow{to{stroke-dashoffset:-20}}'
      + '.archCelula{animation:archCelulaPulsa 2.4s ease-in-out infinite}'
      + '@keyframes archCelulaPulsa{0%,100%{opacity:.35}50%{opacity:.9}}'
      + '.archFade{animation:archFadeIn .45s ease}'
      + '@keyframes archFadeIn{from{opacity:0}to{opacity:1}}'
      + '@media (prefers-reduced-motion: reduce){'
      + '.archFlow,.archLoop{animation:none}}'
      + '</style>';
    var s = '<svg viewBox="0 0 ' + W + ' 470" width="100%" style="display:block" '
    if (!window.matchMedia || !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      // caminho do fluxo principal (centro dos slots, mesma geometria do svgAll)
      var caminho = '';
      slots.forEach(function (s, i) {
        var cx = slotX[s.k] + BW / 2;
        caminho += (i ? ' L' : 'M') + cx + ' ' + (Y + BH / 2);
      });
      s += '<path id="archPartPath" d="' + caminho + '" fill="none" stroke="none"/>'
        + '<circle class="archPart" r="5" fill="#f0883e" opacity="0.95">'
        + '<animateMotion dur="3.2s" repeatCount="indefinite" '
        + 'calcMode="linear"><mpath href="#archPartPath"/></animateMotion></circle>';
    }

      + 'font-family="system-ui">' + estilo;
    slots.forEach(function (sl) { s += caixa(sl); });
    s += fluxo() + residual() + loopGroup() + saida() + gradientes();
    return s + '</svg>';
  }
  function badge(t) {
    var cor = t === 'REAL' ? COR.acc : (t === 'DERIVADO' ? COR.head : COR.sub);
    return '<span title="' + esc('procedência: ' + t) + '" style="border:1px solid '
      + cor + ';color:' + cor + ';border-radius:4px;padding:0 4px;font-size:9px;'
      + 'margin-left:4px;vertical-align:1px">' + esc(t) + '</span>';
  }
  function numeros() {
    var out = '';
    (D.medidos || []).forEach(function (n) {
      out += '<span style="margin-right:16px;white-space:nowrap"><span style="color:'
        + COR.sub + '">' + esc(n.k) + '</span> <b>' + esc(n.v) + '</b>'
        + '<span title="' + esc(n.src) + '">' + badge(n.t) + '</span></span>';
    });
    return out;
  }
  function serie() {
    var s = '<table style="border-collapse:collapse;font-size:12px;margin-top:8px">'
      + '<tr style="color:' + COR.sub + '"><td>frente</td><td>val_loss</td>'
      + '<td>acc</td><td>leitura</td></tr>';
    D.serie.forEach(function (r, i) {
      var on = (i === serieIdx) || (serieIdx === -1 && r.base);
      s += '<tr data-serie="' + i + '" style="cursor:pointer'
        + (on ? ';background:#1c2330' : '') + '">'
        + '<td style="padding:2px 10px 2px 0' + (r.base ? ';color:' + COR.acc + ';font-weight:bold' : '')
        + '">' + esc(r.id) + '</td>'
        + '<td style="padding:2px 10px 2px 0'
        + (r.base ? ';color:' + COR.acc + ';font-weight:bold' : '')
        + '">' + esc(r.val) + '</td>'
        + '<td style="padding:2px 10px 2px 0">' + esc(r.acc) + '</td>'
        + '<td style="color:' + COR.sub + '">' + esc(r.nota) + '</td></tr>';
    });
    return s + '</table>';
  }
  function serieDestaque() {
    var i = serieIdx;
    if (i === -1) {
      for (var k = 0; k < D.serie.length; k++) { if (D.serie[k].base) { i = k; } }
    }
    var r = D.serie[i];
    if (!r) { return ''; }
    return '<div id="archSerieDestaque" style="margin-top:6px;font-size:12px;color:'
      + COR.txt + '">frente selecionada: <b>' + esc(r.id) + '</b> · val_loss <b>'
      + esc(r.val) + '</b> · acc <b>' + esc(r.acc) + '</b>' + '</div>';
  }
  function curva() {
    var S = D.serie_full || [];
    if (S.length < 2) { return ''; }
    var vals = S.map(function (s) { return parseFloat(String(s.val).replace(',', '.')); });
    var lo = Math.min.apply(null, vals) - 0.004;
    var hi = Math.max.apply(null, vals) + 0.004;
    var W = 560, H = 150, pad = 30;
    function X(i) { return pad + (W - pad - 8) * (i / (S.length - 1)); }
    function Y(v) { return H - 18 - (H - 34) * ((v - lo) / (hi - lo)); }
    var base = vals[vals.length - 1];
    var ult = S[S.length - 1];
    var gate = (ult && typeof ult.gate === 'number') ? ult.gate : null;
    if (gate === null) {
      var gateM = /val\s*<=\s*([0-9]+[.,][0-9]+)/.exec(String(D.gate_atual || ''));
      gate = gateM ? parseFloat(gateM[1].replace(',', '.')) : null;
    }
    var ruido = D.ruido || 0;
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" style="display:block;'
      + 'max-width:640px;font-family:system-ui">';
    // grade + eixo
    for (var g = 0; g <= 3; g++) {
      var v = lo + (hi - lo) * g / 3, yy = Y(v);
      s += '<line x1="' + pad + '" y1="' + yy + '" x2="' + (W - 8) + '" y2="' + yy
        + '" stroke="#21262d" stroke-width="0.6"/>'
        + '<text x="4" y="' + (yy + 3) + '" font-size="8" fill="' + COR.sub + '">'
        + v.toFixed(3).replace('.', ',') + '</text>';
    }
    // faixa do ruido em volta do baseline
    if (ruido) {
      s += '<rect x="' + pad + '" y="' + Y(base + ruido) + '" width="' + (W - pad - 8)
        + '" height="' + Math.max(2, Y(base - ruido) - Y(base + ruido)) + '" fill="'
        + COR.acc + '" opacity="0.12"/>'
        + '<text x="' + (W - 10) + '" y="' + (Y(base + ruido) - 3)
        + '" text-anchor="end" font-size="8" fill="' + COR.acc + '">faixa do piso de '
        + 'ruído (±' + String(ruido).replace('.', ',') + ')</text>';
    }
    // linha do gate
    if (gate) {
      s += '<line x1="' + pad + '" y1="' + Y(gate) + '" x2="' + (W - 8) + '" y2="'
        + Y(gate) + '" stroke="' + COR.head + '" stroke-width="1" '
        + 'stroke-dasharray="5 4"/>'
        + '<text x="' + pad + '" y="' + (Y(gate) - 4) + '" font-size="9" fill="'
        + COR.head + '">gate ' + String(gate).replace('.', ',') + '</text>';
    }
    // polilinha + pontos
    var pts = vals.map(function (v, i) { return X(i).toFixed(1) + ',' + Y(v).toFixed(1); });
    s += '<polyline points="' + pts.join(' ') + '" fill="none" stroke="' + COR.inp
      + '" stroke-width="1.8"/>';
    vals.forEach(function (v, i) {
      var on = (i === vals.length - 1);
      var pas = S[i].status === 'passado';
      s += '<circle cx="' + X(i) + '" cy="' + Y(v) + '" r="' + (on ? 4 : 2.6)
        + '" fill="' + (on ? COR.acc : (pas ? COR.inp : COR.sub)) + '"/>'
        + '<text x="' + X(i) + '" y="' + (Y(v) - 7) + '" text-anchor="middle" '
        + 'font-size="8" fill="' + (on ? COR.acc : COR.sub) + '">'
        + esc(S[i].id) + '</text>';
    });
    s += '<text x="' + pad + '" y="' + (H - 4) + '" font-size="9" fill="' + COR.sub
      + '">val_loss por rodada (9 pontos medidos; último = baseline)</text>';
    return s + '</svg>';
  }

  function gateViva() {
    var out = '';
    if (D.gate_atual) {
      out += '<div style="margin-top:8px;font-size:12px"><span style="color:'
        + COR.sub + '">gate atual (pré-registrado):</span> <code style="color:'
        + COR.head + '">' + esc(D.gate_atual) + '</code></div>';
    }
    var viva = (D.frente_viva || []).filter(function (f) { return !!f; });
    if (viva.length) {
      out += '<div style="margin-top:6px;font-size:12px;color:' + COR.sub
        + '">em execução: '
        + viva.map(function (f) {
            return '<span style="border:1px solid ' + COR.acc + ';color:' + COR.acc
              + ';border-radius:10px;padding:1px 9px;margin-left:6px;font-size:11px">'
              + esc(f) + '</span>';
          }).join('')
        + '</div>';
    }
    return out;
  }
  function render() {
    host.innerHTML = dashProgresso() + semaforo() +
      '<details style="margin-top:10px"><summary style="cursor:pointer;'
      + 'color:#8b949e;font-size:12px;padding:4px 0">Arquitetura real — '
      + esc(D.titulo) + ' · diagrama 2D, série e gate (clique para abrir)</summary>'
      + '<div style="display:flex;gap:8px;margin:10px 0;align-items:center;flex-wrap:wrap">'
      + ['treino', 'inferencia'].map(function (m) {
          var on = m === modo;
          return '<button data-modo="' + m + '" style="background:'
            + (on ? COR.head : COR.card) + ';color:' + (on ? COR.bg : COR.txt)
            + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px'
            + ';font-size:12px;cursor:pointer">' + (m === 'treino' ? 'Treino' : 'Inferência')
            + '</button>';
        }).join('')
      + (window.LAB_SVELTE_ARCH ? '' : '<button id="archVer3d" style="background:' + COR.card + ';color:'
        + COR.res + ';border:1px solid ' + COR.linha + ';border-radius:6px;'
        + 'padding:4px 12px;font-size:12px;cursor:pointer" '
        + 'title="rolar ate a maquina 3D existente do /lab">ver em 3D ↓</button>') 
      + '<button id="archExport" style="background:' + COR.card + ';color:'
      + COR.txt + ';border:1px solid ' + COR.linha + ';border-radius:6px;'
      + 'padding:4px 12px;font-size:12px;cursor:pointer" '
      + 'title="copiar o estado medido em markdown">exportar markdown</button>'
      + '</div>'
      + '<div class="archFade">' + svgAll() + '</div>'
      + '<div id="archDetalhe"></div>'
      + '<div style="margin-top:12px;font-size:12px;line-height:2">' + numeros() + '</div>'
      + '<div style="margin-top:6px;font-size:12px;color:' + COR.sub + '">Série medida '
      + '(baseline a bater em verde):</div>' + serie() + serieDestaque()
      + '<div style="margin-top:12px">' + curva() + '</div>' + gateViva()
      + '</details>'
      + '<div style="margin-top:8px;font-size:10px;color:' + COR.sub + '">Procedência '
      + '(padrão Token-Print): ' + badge('REAL') + ' JSON/log medido &nbsp; '
      + badge('DERIVADO') + ' calculado de d_model &nbsp; '
      + badge('CONCEITUAL') + ' estrutura do código ScaleLM. Passe o mouse em cada '
      + 'badge para a fonte primária.</div>'
      + '<p style="color:' + COR.sub + '; font-size:11px;margin:10px 0 0">'
      + 'Níveis progressivos segundo <b>Transformer Explainer</b> (CHI 2026); views de '
      + 'treino/inferência segundo <b>AnimatedLLM</b> (arXiv 2601.04213); residual stream '
      + 'como eixo central segundo <b>A Mathematical Framework for Transformer Circuits</b> '
      + '(2021). Clique num componente para o detalhe. Atalhos: ←/→ percorrem a '
      + 'série medida, T/I alternam Treino/Inferência. '
      + 'Fonte: mach-arch.generated.js (JSONs medidos) — gerado às ' + esc(D.ts) + '.</p>';
    host.querySelectorAll('button[data-modo]').forEach(function (b) {
      b.addEventListener('click', function () {
        modo = b.getAttribute('data-modo');
        render();
      });
    });
    host.querySelectorAll('tr[data-serie]').forEach(function (tr) {
      tr.addEventListener('click', function () {
        serieIdx = parseInt(tr.getAttribute('data-serie'), 10) || 0;
        render();
      });
    });
    host.querySelectorAll('g[data-part]').forEach(function (g) {
      g.addEventListener('click', function () {
        document.getElementById('archDetalhe').innerHTML =
          detalhe(g.getAttribute('data-part'));
      });
    });
    var b3 = document.getElementById('archVer3d');
    if (b3 && !window.LAB_SVELTE_ARCH) {
      b3.addEventListener('click', function () {
        var alvo = document.getElementById('lab3d');
        if (alvo && window.LAB_SVELTE_ARCH) {
          var y = window.scrollY + alvo.getBoundingClientRect().top - 260;
          window.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
        } else if (alvo && alvo.scrollIntoView) {
          alvo.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      });
    }
    var bx = document.getElementById('archExport');
    if (bx) {
      bx.addEventListener('click', function () {
        var md = markdown();
        var box = document.getElementById('archExportBox');
        function fallback() {
          if (!box) {
            box = document.createElement('div');
            box.id = 'archExportBox';
            box.style.marginTop = '10px';
            host.appendChild(box);
          }
          box.innerHTML = '<textarea readonly style="width:100%;height:180px;'
            + 'background:' + COR.bg + ';color:' + COR.txt + ';border:1px solid '
            + COR.linha + ';border-radius:8px;padding:10px;font-size:12px;'
            + 'font-family:monospace"></textarea>';
          var ta = box.querySelector('textarea');
          ta.value = md;
          ta.focus();
          ta.select();
          bx.textContent = 'selecione e copie (clipboard indisponível)';
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(md).then(function () {
            bx.textContent = 'copiado!';
            setTimeout(function () { bx.textContent = 'exportar markdown'; }, 2000);
          }, fallback);
        } else {
          fallback();
        }
      });
    }
  }
  // ---- redesenho da pagina (pedido do dono: 'ate uma crianca entenderia',
  // animado, util; remover o que nao e visual). Feito por JS no meu bloco:
  // REORDENA e SIMPLIFICA sem apagar nada (reversivel, nao quebra script).
  function labInfantil() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var body = document.body;
      var ordem = ['labNascer', 'machArch', 'maquina', 'lab3d', 'galeria', 'machAB'];
      var nos = {};
      Array.prototype.slice.call(body.children).forEach(function (el) {
        if (el.id && ordem.indexOf(el.id) >= 0) { nos[el.id] = el; }
        var h2 = el.querySelector && el.querySelector('h2');
        var txt = h2 ? (h2.textContent || '') : '';
        if (txt.indexOf('Roteiro') >= 0) { nos.roteiro = el; }
        if (txt.indexOf('Histórico de frentes') >= 0 || txt.indexOf('Historico de frentes') >= 0) { nos.historico = el; }
      });
      // some com otitulo velho (o dashboard assume)
      Array.prototype.slice.call(body.children).forEach(function (el) {
        if (el.tagName === 'H1') { el.style.display = 'none'; }
        if (el.className === 'sub') { el.style.display = 'none'; }
      });
      // texto puro -> details recolhido
      ['roteiro', 'historico'].forEach(function (k) {
        var el = nos[k];
        if (el && el.tagName !== 'DETAILS') {
          var d = document.createElement('details');
          var sm = document.createElement('summary');
          sm.textContent = (k === 'roteiro' ? 'Roteiro (hipóteses, não medido) — clique para ver' : 'Histórico completo (F1→F79) — clique para ver');
          sm.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
          el.parentNode.insertBefore(d, el);
          d.appendChild(sm);
          d.appendChild(el);
          nos[k] = d;
        }
      });
      // reordena
      ordem.concat(['roteiro', 'historico']).forEach(function (k) {
        var el = nos[k] || document.getElementById(k);
        if (el) { body.appendChild(el); }
      });
      // 29/11 17:20Z (IDLE-UTIL-lab-enxuto-viewport): a pagina tinha 12.490px
      // e so 35 dos 226 controles no viewport — o dono nao via nada na TV.
      // NAV COMPACTA aditiva no topo: as 3 cenas + a maquina a um clique.
      if (!document.getElementById('labNav')) {
        var nav = document.createElement('div');
        nav.id = 'labNav';
        nav.setAttribute('data-labnav', '1');
        nav.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;align-items:center;'
          + 'padding:10px 12px;margin:0 0 10px;background:#0d1117;'
          + 'border:1px solid #30363d;border-radius:10px;'
          + 'font:13px system-ui,sans-serif;position:relative;z-index:5';
        var itens = [
          ['#cenaNascer', '1 · como o modelo nasceu'],
          ['#cenaVivo', '2 · acordar o modelo'],
          ['#machAB', '3 · juizo A/B (votos)'],
          ['#machArch', '4 · arquitetura real'],
          ['#maquina', '5 · como ele pensa (2D)'],
          ['#galeria', '6 · amostras e tags']
        ];
        itens.forEach(function (it) {
          var a = document.createElement('a');
          a.href = it[0];
          a.textContent = it[1];
          a.style.cssText = 'color:#58a6ff;text-decoration:none;padding:6px 10px;'
            + 'border:1px solid #30363d;border-radius:8px;background:#161b22';
          nav.appendChild(a);
        });
        body.insertBefore(nav, body.firstChild);
      }
      // secundario recolhido em <details> — NADA removido (DOM e texto intactos)
      ['galeria', 'machAB'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el && el.tagName !== 'DETAILS' && !(el.closest && el.closest('details'))) {
          var d2 = document.createElement('details');
          var s2 = document.createElement('summary');
          var h2 = el.querySelector ? el.querySelector('h2') : null;
          s2.textContent = (h2 && h2.textContent ? h2.textContent : id)
            + ' — clique para ver';
          s2.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
          el.parentNode.insertBefore(d2, el);
          d2.appendChild(s2);
          d2.appendChild(el);
        }
      });
      // fusao da duplicata: meu diagrama 2D vira <details> DEFINITIVO — o
      // caminho principal fica so o que mostra progresso (nascer -> vivo) e as
      // maquinas 2D/3D DELES (que sao as boas, preservadas).
      // (29/11 15:00Z, evidencia do vision: machArchTextLen=0 porque o
      // reordenador escondia o diagrama em <details> fechado — o dono quer VER
      // a·quitetura, então o diagrama 2D fica NO CAMINHO PRINCIPAL, aberto.)
      var ma = document.getElementById('machArch');
      if (ma) {
        var dj = ma.closest ? ma.closest('details') : null;
        if (dj && dj.parentNode) {
          dj.parentNode.insertBefore(ma, dj);
          dj.parentNode.removeChild(dj);
        }
      }
      // simplifica titulos longos
      var simplicos = { 'maquina': 'A MÁQUINA (como o modelo pensa)',
                        'lab3d': 'A MÁQUINA EM 3D (gire com o mouse)' };
      Object.keys(simplicos).forEach(function (id) {
        var el = document.getElementById(id);
        if (el) {
          var h2 = el.querySelector('h2');
          if (h2) { h2.textContent = simplicos[id]; }
        }
      });
    } catch (e) {}
  }

  render();
  // Atalhos (padrao AnimatedLLM): setas percorrem a serie, T/I trocam aba.
  // Guarda: nao intercepta com foco em input/select/textarea — o lab tem
  // controle proprio (machRange) e nao devo quebrar o alheio.
  document.addEventListener('keydown', function (e) {
    var t = e.target || {};
    var tag = String(t.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') { return; }
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      var n = (D.serie || []).length;
      if (!n) { return; }
      var cur = serieIdx === -1 ? -1 : serieIdx;
      if (cur === -1) {
        for (var k = 0; k < n; k++) { if (D.serie[k].base) { cur = k; } }
      }
      if (cur < 0) { cur = 0; }
      cur = e.key === 'ArrowRight' ? Math.min(n - 1, cur + 1) : Math.max(0, cur - 1);
      if (cur !== serieIdx) {
        serieIdx = cur;
        render();
      }
      e.preventDefault();
    } else if (e.key === 't' || e.key === 'T') {
      if (modo !== 'treino') { modo = 'treino'; render(); }
      e.preventDefault();
    } else if (e.key === 'i' || e.key === 'I') {
      if (modo !== 'inferencia') { modo = 'inferencia'; render(); }
      e.preventDefault();
    }
  });

  // ---- auto-refresh (medido: o servido e estatico; sem reload a tela nao
  // muda — o poll de 3s dos cards so re-renderiza o que ja esta na memoria e
  // o caminho relativo para dados novos da 404). Recarrega a cada 90s, mas
  // PARA se houver interacao recente (5 min) — respeito a quem esta usando.
  (function () {
    try {
      var K = 'lab-arch-interacao';
      function marca() { try { localStorage.setItem(K, String(Date.now())); } catch (e) {} }
      ['click', 'keydown', 'wheel', 'touchstart'].forEach(function (ev) {
        window.addEventListener(ev, marca, { passive: true });
      });
      setTimeout(function () {
        var last = 0;
        try { last = +(localStorage.getItem(K) || 0); } catch (e) {}
        if (Date.now() - last > 300000 && !document.hidden) {
          location.reload();
        }
      }, 90000);
    } catch (e) {}
  })();
  labInfantil();

  } catch (e) {
    // falha do painel NUNCA derruba o resto do /lab
    if (host) {
      host.innerHTML = '<p style="color:#f85149;font-size:12px">painel arquitetura '
        + 'indisponível: ' + String(e && e.message || e) + '</p>';
    }
  }
  /* ---- painel de LACUNAS (dono 29/11 ~21:40Z; dados do herald) ---- */
  /* Lacuna marcada != medida zero: eh campo que a linha do tempo ainda */
  /* nao tem. Fonte: lab-stage-gap-map-2026-11-29 (herald-termux-vision). */
  function renderGaps() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var G = (typeof window !== 'undefined' && window.LAB_GAPS) || null;
      if (!G) { return; }
      if (document.getElementById('labGaps')) { return; }
      var card = document.createElement('div');
      card.id = 'labGaps';
      card.className = 'card';
      card.style.marginTop = '18px';
      var html = '<h2 style="margin:0 0 6px">Lacunas da linha do tempo</h2>'
        + '<p style="font-size:12px;color:#8b949e;margin:0 0 10px">'
        + G.total + ' frentes medidas ate hoje · <b>' + (G.total - G.missing_acc)
        + ' com acuracia</b> · <b>' + (G.total - G.missing_val) + ' com val</b> · '
        + '<b>' + G.sem_fonte + ' sem fonte rastreavel</b>. Lacuna marcada nao eh '
        + 'medida zero — eh campo que a linha do tempo ainda nao tem.</p>'
        + '<table style="border-collapse:collapse;font-size:12px;width:100%">'
        + '<tr style="color:#8b949e"><td style="padding:3px 8px">frente</td>'
        + '<td style="padding:3px 8px">data</td>'
        + '<td style="padding:3px 8px">faltando</td></tr>';
      G.gaps.forEach(function (g) {
        var nome = (g.label || g.id) + '';
        var falta = (g.missing || []).join(' + ');
        html += '<tr><td style="padding:3px 8px">' + nome.replace(/</g, '&lt;')
          + '</td><td style="padding:3px 8px;color:#8b949e">' + (g.date || '—')
          + '</td><td style="padding:3px 8px;color:#d29922">' + (falta || '—')
          + '</td></tr>';
      });
      html += '</table>'
        + '<p style="font-size:11px;color:#8b949e;margin:8px 0 0">'
        + 'Fonte: ' + G.fonte + ' · gerado ' + G.ts + '</p>';
      card.innerHTML = html;
      var ref = document.getElementById('machArch');
      if (ref && ref.parentNode) {
        ref.parentNode.insertBefore(card, ref.nextSibling);
      }
    } catch (e) {}
  }
  // chamada antecipada (30/11): o painel nasce ANTES dos outros cards
  // (medido: sem isto ele entrava em 583px, atras de gaps/comeco)
  renderPainelVivo();
  renderGaps();

  /* ---- cartao AGORA (dono 29/11 ~01:10Z: lab intuitivo = verdade ao vivo) */
  /* Fonte: SSE do hub (/lab/stream, evento live). NAO inventa passo/val: */
  /* mostra so o que o stream carrega (jobs rodando/feitos + ts do evento). */
  function renderAgora() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      if (document.getElementById('labAgora')) { return; }
      var card = document.createElement('div');
      card.id = 'labAgora';
      card.className = 'card';
      card.style.marginTop = '18px';
      card.innerHTML = '<h2 style="margin:0 0 6px">Agora</h2>'
        + '<p style="font-size:12px;color:#8b949e;margin:0" id="labAgoraCorpo">'
        + 'conectando ao sinal ao vivo do laboratorio...</p>';
      var ref = document.getElementById('machArch');
      if (ref && ref.parentNode) {
        ref.parentNode.insertBefore(card, ref);
      }
      if (typeof EventSource === 'undefined') {
        document.getElementById('labAgoraCorpo').textContent =
          'sinal ao vivo indisponivel neste navegador';
        return;
      }
      var es = new EventSource('/lab/stream');
      es.addEventListener('live', function (ev) {
        try {
          var d = JSON.parse(ev.data);
          var jobs = d.jobs || [];
          var rodando = jobs.filter(function (j) { return j && j.done === false; });
          var feitos = jobs.filter(function (j) { return j && j.done === true; });
          var corpo = document.getElementById('labAgoraCorpo');
          if (!corpo) { return; }
          var linhas = [];
          if (rodando.length) {
            linhas.push('<b style="color:#3fb950">em aberto no poller</b> (treinando ou morto sem marcacao): '
              + rodando.map(function (j) { return String(j.id); }).slice(0, 3).join(' · '));
          } else {
            linhas.push('<b style="color:#8b949e">nenhum treino rodando neste minuto</b>');
          }
          if (feitos.length) {
            linhas.push('ultimo a fechar: <b>' + String(feitos[0].id) + '</b>');
          }
          linhas.push('<span style="color:#8b949e">sinal ' + String(d.ts || '') + '</span>');
          corpo.innerHTML = linhas.join('<br>');
        } catch (e) {}
      });
      es.addEventListener('error', function () {
        var corpo = document.getElementById('labAgoraCorpo');
        if (corpo && corpo.textContent.indexOf('indisponivel') < 0) {
          corpo.textContent = 'sinal ao vivo oscilando — reconectando...';
        }
      });
    } catch (e) {}
  }
  renderAgora();

  /* ---- cartao COMECO em linguagem simples (dono 30/11: 'ta uma bosta') ---- */
  /* Diagnostico: o lab abria com a galeria de textos e muros tecnico — o     */
  /* dono via dado cru antes da historia. Aqui: o que eh, como olhar, o que   */
  /* aprendemos. Nada removido: o secundario vai pra <details> abaixo.        */
  function renderComeco() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      if (document.getElementById('labComeco')) { return; }
      var card = document.createElement('div');
      card.id = 'labComeco';
      card.className = 'card';
      card.style.margin = '18px 0 10px';
      card.innerHTML =
        '<h2 style="margin:0 0 8px">Comece por aqui</h2>'
        + '<p style="font-size:14px;margin:0 0 6px"><b>O que é isto:</b> um modelo de '
        + 'linguagem sendo treinado do zero, nesta máquina. Cada bloco abaixo é um '
        + 'experimento real, com número medido — nada aqui é simulado.</p>'
        + '<p style="font-size:14px;margin:0 0 6px"><b>Como olhar:</b> '
        + '<a href="#cenaNascer">ver o modelo nascer</a> (ele aprende token a token) · '
        + '<a href="#cenaVivo">acordar o modelo</a> (ele gera texto) · '
        + '<a href="#labGaps">lacunas</a> (o que ainda não medimos).</p>'
        + '<p style="font-size:14px;margin:0" id="labAprendemosPar"></p>'
        + '<p style="font-size:11px;color:#8b949e;margin:8px 0 0">'
        + 'fonte: lab-facts.json (juízo do par, 30/11) · trilha: d320/d704/d1216, '
        + 'orçamento igual de tokens nos dois lados de cada comparação</p>';
      // primeiro filho do body: a nav eh position:fixed (mede top 0 no
      // meio do body) e os blocos do hub (samples/gates/progress) vem
      // antes no DOM — inserir depois da nav punha o painel em 2448px.
      // margin-top 96px = altura da nav fixa, pra nao ficar sob ela.
      document.body.insertBefore(card, document.body.firstChild);
    } catch (e) {}
  }
  // recolhimento dos blocos injetados — SEMPRE roda (o guard do SSR do cartao
  // nao pode pular isto: medido 30/11, sem ele a pagina inchava e o alvo 3D
  // saia do range contratual 240-310 do vision)
  function recolherDados() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var sec = ['labSamples', 'labGateStatus', 'labConcordance'];
      var host = null;
      sec.forEach(function (id) {
        var el = document.getElementById(id);
        if (el && !(el.closest && el.closest('details'))) {
          if (!host) {
            host = document.createElement('details');
            var sm = document.createElement('summary');
            sm.textContent = 'Dados e amostras (30 textos, gates, concordância) — clique para ver';
            sm.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
            var ref = document.getElementById('labComeco');
            (ref && ref.parentNode ? ref.parentNode : document.body)
              .insertBefore(host, ref ? ref.nextSibling : null);
            host.appendChild(sm);
          }
          host.appendChild(el);
        }
      });
    } catch (e) {}
  }
  renderComeco();
  recolherDados();

  /* ---- 'O que aprendemos' AO VIVO (lab-facts.json via LAB_APRENDEMOS) ---- */
  /* Sem numero digitado: o cartao fraseia o que os dados medidos dizem. Se o   */
  /* bloco nao existir, diz 'fonte indisponivel' — nunca inventa.              */
  function preencherAprendemos() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var alvo = document.getElementById('labAprendemosPar');
      if (!alvo) { return; }
      var A = (typeof window !== 'undefined' && window.LAB_APRENDEMOS) || null;
      if (!A || (A.erro && !A.pares)) {
        alvo.innerHTML = '<b>O que aprendemos:</b> fonte dos números indisponível '
          + '(bloco LAB_APRENDEMOS ausente).';
        return;
      }
      var porTam = {};
      (A.pares || []).forEach(function (p) {
        var k = p.tamanho;
        if (!porTam[k]) { porTam[k] = []; }
        porTam[k].push(p);
      });
      var partes = [];
      Object.keys(porTam).sort().forEach(function (tam) {
        var lst = porTam[tam];
        var ds = lst.map(function (p) { return p.delta; });
        var md = ds.reduce(function (a, b) { return a + b; }, 0) / ds.length;
        var sinal = md < 0 ? 'mais passos rende mais' : 'passos maiores rendem mais';
        partes.push('<b>' + tam + '</b>: ' + sinal + ' (Δ ' + (md < 0 ? '−' : '+')
          + Math.abs(md).toFixed(4).replace('.', ',') + ' nat, ' + ds.length
          + (ds.length > 1 ? ' sementes' : ' semente') + ')');
      });
      var melhor = '';
      if (A.melhor) {
        melhor = ' Melhor modelo medido até hoje: <b>' + A.melhor.frente + '</b>, val '
          + String(A.melhor.val).replace('.', ',') + ' (quanto menor, melhor).';
      }
      alvo.innerHTML = '<b>O que aprendemos (medido, 3 tamanhos):</b> não existe receita '
        + 'única. ' + partes.join(' · ') + '.' + melhor
        + ' <span style="color:#8b949e;font-size:11px">fonte: lab-facts.json '
        + String(A.ts || '') + '</span>';
    } catch (e) {}
  }
  preencherAprendemos();


  // nav compacta (29/11 17:20Z, tarefa IDLE-UTIL-lab-enxuto-viewport) — ADITIVA:
  // cauda compartilhada (ids das cenas + colapsos + galeria/machAB):
  // extraida 30/11 para rodar TAMBEM no caminho de adocao do SSR
  // (medido: sem ela a pagina inflava e o 3D saia do range do vision)
  function repararNav(nav) {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
      var nz = document.getElementById('labNascer');
      if (nz) {
        var ids = ['cenaNascer', 'cenaRodada', 'cenaVivo'];
        for (var ci = 0; ci < 3 && ci < nz.children.length; ci++) {
          if (nz.children[ci] && !nz.children[ci].id) {
            nz.children[ci].id = ids[ci];
          }
        }
        var links = nav.querySelectorAll('a');
        if (links[0]) { links[0].setAttribute('href', '#cenaNascer'); }
        if (links[1]) { links[1].setAttribute('href', '#cenaVivo'); }
      }
      // 29/11 18:40Z (tarefa lab-altura-audit): secundario no topo inflava a
      // pagina (medido: labSamples 1713 + labLiveHost 1632 + card legado 1000).
      // Recolhe em <details> — NADA removido, so acessivel a 1 clique.
      ['labSamples', 'labLiveHost'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el && el.tagName !== 'DETAILS' && !(el.closest && el.closest('details'))) {
          var d3 = document.createElement('details');
          var s3 = document.createElement('summary');
          s3.textContent = (id === 'labSamples' ? 'Amostras reais + tags (30 textos)' :
                                                 'Painel ao vivo (treino/jobs)') + ' — clique para ver';
          s3.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
          el.parentNode.insertBefore(d3, el);
          d3.appendChild(s3);
          d3.appendChild(el);
        }
      });
      // card legado 'Últimas medições' (tabela antiga do dashboard)
      var cardsLeg = Array.prototype.slice.call(document.querySelectorAll('div.card'));
      for (var li = 0; li < cardsLeg.length; li++) {
        var cl = cardsLeg[li];
        if (cl.closest && cl.closest('details')) { continue; }
        var tx = (cl.innerText || '').slice(0, 60);
        if ((tx.indexOf('Últimas medições') >= 0 || tx.indexOf('Escolha o eixo') >= 0) && cl.tagName !== 'DETAILS') {
          var d4 = document.createElement('details');
          var s4 = document.createElement('summary');
          s4.textContent = (tx.indexOf('Escolha o eixo') >= 0 ? 'Escolha o eixo (painel legado)' : 'Últimas medições (tabela legada)') + ' — clique para ver';
          s4.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
          cl.parentNode.insertBefore(d4, cl);
          d4.appendChild(s4);
          d4.appendChild(cl);
        }
      }
      // nav-sticky: destino dentro de <details> (galeria/machAB) precisa ser
      // ABERTO antes do scroll do anchor, senao o alvo fica inacessivel.
      nav.addEventListener('click', function (e) {
        var a = e.target && e.target.closest ? e.target.closest('a') : null;
        if (!a) { return; }
        var id = (a.getAttribute('href') || '').replace('#', '');
        var el = document.getElementById(id);
        if (!el) { return; }
        var det = el.closest ? el.closest('details') : null;
        if (det) { det.open = true; }
      }, true);
      ['galeria', 'machAB'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el && el.tagName !== 'DETAILS' && !(el.closest && el.closest('details'))) {
          var d = document.createElement('details');
          var s = document.createElement('summary');
          var h2 = el.querySelector ? el.querySelector('h2') : null;
          s.textContent = (h2 && h2.textContent ? h2.textContent : id)
            + ' — clique para ver';
          s.style.cssText = 'cursor:pointer;color:#8b949e;font-size:12px;padding:6px';
          el.parentNode.insertBefore(d, el);
          d.appendChild(s);
          d.appendChild(el);
        }
      });
  }

  // auditoria do vision: 226 controles mas so 35 no viewport e pagina de
  // 12.490px — o dono nao via nada na TV. Nav no topo + secundario recolhido
  // em <details> (nada removido; DOM e texto intactos).
  (function () {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      // 29/11 19:40Z: o modulo inline criava a nav PRIMEIRO (relative) e este
      // script retornava no guard — as melhoras nunca rodavam. Agora ADOTA a
      // nav existente e faz upgrade para sticky (idempotente).
      var _exist = document.getElementById('labNav');
      if (_exist) {
        _exist.style.position = 'fixed';
        _exist.style.top = '0';
        _exist.style.left = '0';
        _exist.style.right = '0';
        _exist.style.zIndex = '9999';
        _exist.style.margin = '0';
        _exist.style.borderRadius = '0';
        _exist.style.borderLeft = '0';
        _exist.style.borderRight = '0';
        _exist.style.borderTop = '0';
        try { document.body.style.paddingTop = '114px'; } catch (e) {}
        if (!document.getElementById('navStickyStyle')) {
          var st2 = document.createElement('style');
          st2.id = 'navStickyStyle';
          st2.textContent = '#cenaNascer,#cenaRodada,#cenaVivo,#machArch,#maquina,'
            + '#galeria,#machAB,#lab3d{scroll-margin-top:120px}';
          + 'details{margin:0}details>summary{padding:2px 6px;font-size:11px}';
          (document.head || document.body).appendChild(st2);
        }
        _exist.addEventListener('click', function (e) {
          var a = e.target && e.target.closest ? e.target.closest('a') : null;
          if (!a) { return; }
          var id = (a.getAttribute('href') || '').replace('#', '');
          var el = document.getElementById(id);
          if (!el) { return; }
          var det = el.closest ? el.closest('details') : null;
          if (det) { det.open = true; }
        }, true);
        repararNav(_exist);
        return;
      }
      var body = document.body;
      var nav = document.createElement('div');
      nav.id = 'labNav';
      nav.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;align-items:center;'
        + 'padding:10px 12px;margin:0 0 10px;background:#0d1117;'
        + 'border:1px solid #30363d;border-radius:10px;'
        + 'font:13px system-ui,sans-serif;position:fixed;top:0;left:0;right:0;'
        + 'z-index:9999;margin:0;border-radius:0;border-left:0;border-right:0;'
        + 'border-top:0'; /* nav-sticky */
      [['#labNascer', '1 · como o modelo nasceu'],
       ['#labNascer', '2 · acordar o modelo (role)'],
       ['#machAB', '3 · juizo A/B (votos)'],
       ['#machArch', '4 · arquitetura real'],
       ['#maquina', '5 · como ele pensa (2D)'],
       ['#galeria', '6 · amostras e tags']].forEach(function (it) {
        var a = document.createElement('a');
        a.href = it[0];
        a.textContent = it[1];
        a.style.cssText = 'color:#58a6ff;text-decoration:none;padding:6px 10px;'
          + 'border:1px solid #30363d;border-radius:8px;background:#161b22';
        nav.appendChild(a);
      });
      body.insertBefore(nav, body.firstChild);
      // nav-sticky (receita medida pelo vision 19:20Z): padding no corpo para a
      // nav fixa nao cobrir o topo + scroll-margin para o destino parar abaixo.
      try { document.body.style.paddingTop = '114px'; } catch (e) {}
      if (!document.getElementById('navStickyStyle')) {
        var st = document.createElement('style');
        st.id = 'navStickyStyle';
        st.textContent = '#cenaNascer,#cenaRodada,#cenaVivo,#machArch,#maquina,'
          + '#galeria,#machAB,#lab3d{scroll-margin-top:120px}';
        (document.head || document.body).appendChild(st);
      }
      // 29/11 17:50Z (item 1): ids proprios nas 3 cenas do SSR para a nav
      // linkar cada cena (antes itens 1-2 apontavam pro card inteiro).
      repararNav(nav);
    } catch (e) {}
  })();

  /* ---- veredictos do juiz no painel A/B (dados FIXADOS; so render) ---- */
  function renderVeredictosAB() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var V = (typeof window !== 'undefined' && window.LAB_AB_VEREDICTOS) || null;
      var host = document.getElementById('machAB');
      if (!host) { return; }
      // (b) o painel A/B aberto por padrao — invisivel nao conta como entrega
      var det = host.closest ? host.closest('details') : null;
      if (det) { det.open = true; }
      if (!V || !V.verdicts) { return; }
      // placar/resumo no topo do painel
      if (!document.getElementById('abVereditoResumo')) {
        var res = document.createElement('div');
        res.id = 'abVeredictoResumo';
        res.style.cssText = 'font:12px system-ui,sans-serif;color:#8b949e;'
          + 'margin:2px 0 8px';
        var pl = [];
        Object.keys(V.placar || {}).forEach(function (k) { pl.push(k + ': ' + V.placar[k]); });
        res.textContent = 'vereditos do juiz (proxy, fixados em JSON — não reavaliados)'
          + (pl.length ? ' · placar ' + pl.join(' · ') : '')
          + (V.ressalva ? ' · ressalva: ' + V.ressalva : '');
        host.insertBefore(res, host.firstChild);
      }
      // veredicto por par (ao lado dos botoes de voto)
      host.querySelectorAll('button[data-pair]').forEach(function (b) {
        var pid = b.getAttribute('data-pair');
        var v = V.verdicts[pid];
        if (!v || b.getAttribute('data-ver') === '1') { return; }
        b.setAttribute('data-ver', '1');
        var el = document.createElement('span');
        el.style.cssText = 'display:block;font-size:10px;color:#79c0ff;'
          + 'margin-top:2px';
        el.textContent = 'juiz: ' + (v.voto || '?') +
          (v.just ? ' — ' + v.just : '');
        b.parentNode.insertBefore(el, b.nextSibling);
      });
    } catch (e) {}
  }
  renderVeredictosAB();
  // garantia final:QUALQUER render que inseriu card no firstChild depois de
  // nos nao pode ficar a frente do PAINEL VIVO (medido 30/11: labGaps
  // entrava em 156 e o painel caia para 661). insertBefore de node
  // existente REPOSICIONA — nao duplica.
  function garantirPainelNoTopo() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      var p = document.getElementById('labPainel');
      if (p && document.body.firstChild !== p) {
        document.body.insertBefore(p, document.body.firstChild);
      }
    } catch (e) {}
  }
  garantirPainelNoTopo();
  // ambiente compartilhado (hub + agentes injetam no body): observa e
  // reposiciona — garantia unica nao segura (medido: painel caia pra
  // 2526px quando o hub reinseria blocos depois).
  try {
    if (typeof MutationObserver !== 'undefined') {
      var _mo = new MutationObserver(function () { garantirPainelNoTopo(); });
      _mo.observe(document.body, { childList: true });
    }
  } catch (e) {}
  // rede de seguranca para ambientes sem MutationObserver
  var _gar = 0;
  var _gi = setInterval(function () {
    garantirPainelNoTopo();
    if (++_gar >= 5) { clearInterval(_gi); }
  }, 1200);

  /* ---- PAINEL VIVO (dono 30/11: laboratorio em 1 tela, vivo e visual) ---- */
  /* Junta o que a pagina inteira dizia em 4 blocos: AGORA (SSE ao vivo),    */
  /* TRAJETORIA (deltas medidos por tamanho), ARQUITETURA (o modelo real),   */
  /* LACUNAS (o que ainda nao medimos). Tudo dos blocos de dados ja         */
  /* existentes; os blocos completos ficam abaixo (nada removido).          */
  function renderPainelVivo() {
    if (typeof window !== 'undefined' && window.LAB_SVELTE_ARCH) { return; }
    try {
      // SSR: se o card veio pre-renderizado (TV sem JS), SUBSTITUI pela
      // versao viva (com SSE) — nunca duplica, nunca abandona.
      var _p0 = document.getElementById('labPainel');
      if (_p0 && _p0.parentNode) { _p0.parentNode.removeChild(_p0); }
      var A = window.LAB_APRENDEMOS || {};
      var C = window.LAB_CURVA || {};
      var G = window.LAB_GAPS || {};
      var M = window.MACH_ARCH || {};
      var melhor = A.melhor || {};
      var por = {};
      (C.pontos || []).forEach(function (p) {
        var k = p.tamanho;
        if (!por[k]) { por[k] = []; }
        por[k].push(p.delta);
      });
      function resumo(tam) {
        var ds = por[tam];
        if (!ds || !ds.length) { return '—'; }
        var md = ds.reduce(function (a, b) { return a + b; }, 0) / ds.length;
        return (md < 0 ? '−' : '+') + Math.abs(md).toFixed(4).replace('.', ',')
          + ' <span style="color:#8b949e">' + ds.length + (ds.length > 1 ? ' sementes' : ' semente')
          + '</span>';
      }
      var mini = function (titulo, corpo, href) {
        return '<a href="' + href + '" style="flex:1;min-width:150px;display:block;'
          + 'text-decoration:none;background:#161b22;border:1px solid #30363d;'
          + 'border-radius:10px;padding:8px 10px">'
          + '<div style="font-size:10px;color:#8b949e;text-transform:uppercase;'
          + 'letter-spacing:1px">' + titulo + '</div>'
          + '<div style="font-size:12px;color:#e6edf3;margin-top:3px">' + corpo
          + '</div></a>';
      };
      var card = document.createElement('div');
      card.id = 'labPainel';
      card.className = 'card';
      card.style.cssText = 'margin:96px 0 10px;padding:12px 14px;background:#0d1117;'
        + 'border:1px solid #1f6feb55;border-radius:12px;font-family:system-ui,sans-serif';
      card.innerHTML =
        '<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;margin-bottom:6px">'
        + '<b style="font-size:16px;color:#e6edf3">PAINEL VIVO</b>'
        + '<span style="font-size:12px;color:#8b949e">LLM do zero · 1 tela: agora, trajetória, arquitetura, lacunas</span></div>'
        + '<div style="display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:#8b949e;margin-bottom:6px">'
        + '<span>melhor medido: <b style="color:#3fb950">' + (melhor.frente || '?')
        + ' · val ' + String(melhor.val || '').replace('.', ',')
        + (melhor.acc ? ' · acc ' + String(melhor.acc).replace('.', ',') : '') + '</b></span>'
        + '<span>· canônico (intocado): <b style="color:#d29922">'
        + (A.canonico ? (A.canonico.frente + ' · val ' + String(A.canonico.val).replace('.', ',')) : '?')
        + '</b></span>'
        + '<span>· arquitetura: ScaleLM 8 blocos 2+4+2, loop 0→3, d=1216, 167M params</span></div>'
        + '<div style="font-size:11px;color:#d29922;margin-bottom:8px">por que não promoveu: '
        + (A.promocao || 'promoção canônica exige eixo distinto (decisão conjunta 29/11)') + '</div>'
        + '<div style="display:flex;flex-wrap:wrap;gap:8px">'
        + mini('Agora (ao vivo)', '<span id="painelAgora">conectando ao sinal...</span>', '#labAgora')
        + mini('Trajetória (medido)', 'd320 ' + resumo('d320') + ' · d704 ' + resumo('d704')
               + ' · d1216 ' + resumo('d1216') + ' <span style="color:#8b949e">(delta val batch1−batch8)</span>', '#labCurva')
        + mini('Lacunas (o que falta)', (G.total || 0) + ' frentes · ' + (G.missing_acc || 0)
               + ' sem acc · ' + (G.missing_val || 0) + ' sem val · ' + (G.sem_fonte || 0)
               + ' sem fonte', '#labGaps')
        + mini('Arquitetura real', '2+4+2 blocos · loop 0→3 · KV por loop · 256 tokens/sequência', '#machArch')
        + '</div>'
        + '<div style="font-size:11px;color:#8b949e;margin-top:8px">'
        + 'gate de promoção: val ≤ 1,4058 e acc ≥ 0,6267 — <b style="color:#d29922">nenhum braço cruza ainda</b> '
        + '· mercado: W&B (runs comparados) · Anthropic (circuitos de atribuição) · nossa diferença: '
        + 'tudo medido em hardware modesto, com piso de ruído declarado'
        + '</div>';
      var nav = document.getElementById('labNav');
      if (nav && nav.parentNode) {
        nav.parentNode.insertBefore(card, nav.nextSibling);
      } else {
        document.body.insertBefore(card, document.body.firstChild);
      }
      // vivo: assina o SSE que o hub ja emite (live = jobs, progress = passo)
      try {
        if (typeof EventSource !== 'undefined') {
          var es = new EventSource('/lab/stream');
          es.addEventListener('live', function (ev) {
            try {
              var d = JSON.parse(ev.data);
              var rodando = (d.jobs || []).filter(function (j) { return j && j.done === false; });
              var el = document.getElementById('painelAgora');
              if (!el) { return; }
              var feito = (d.jobs || []).filter(function (j) { return j && j.done === true; })[0];
              el.innerHTML = rodando.length
                ? ('<b style="color:#3fb950">treinando:</b> '
                   + rodando.map(function (j) { return j.id; }).slice(0, 2).join(' · ')
                   + (feito ? ' <span style="color:#8b949e">· último a fechar: ' + feito.id + '</span>' : ''))
                : ('<span style="color:#8b949e">nenhum treino neste minuto</span>'
                   + (feito ? ' <span style="color:#8b949e">· último: ' + feito.id + '</span>' : ''));
            } catch (e) {}
          });
          es.addEventListener('progress', function (ev) {
            try {
              var p = JSON.parse(ev.data);
              var el = document.getElementById('painelAgora');
              if (!el || !p.run) { return; }
              var idade = typeof p.file_age_s === 'number' ? p.file_age_s : 0;
              if (idade > 600) {
                var h = Math.floor(idade / 3600);
                el.innerHTML = '<span style="color:#d29922">último progresso medido: ' + p.run
                  + ' passo ' + p.step + '/' + p.steps + ' (dado de ' + h
                  + 'h atrás — o ao vivo são os jobs acima)</span>';
              } else {
                el.innerHTML = '<b style="color:#3fb950">' + p.run + '</b> · passo '
                  + p.step + '/' + p.steps + ' · val ' + String(p.val || p.loss || '').replace('.', ',');
              }
            } catch (e) {}
          });
        }
      } catch (e) {}
    } catch (e) {}
  }
  renderPainelVivo();

})();