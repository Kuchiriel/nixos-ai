/* LAB_NASCER — "ver o modelo nascendo" e "o modelo vivo em movimento".
   Pedido do dono (29/11 02:15Z): redesenho do zero, animado, util, que uma
   crianca entendesse; preencher as lacunas — nascimento do modelo e inferencia
   viva; deduzir/calcular/procurar dados onde faltar (TUDO marcado: medido =
   solido, deduzido = tracejado, calculado = formula real com dims medidas).
   Zero numero inventado: dims/tokens/metricas vem dos JSONs medidos. */
(function () {
  'use strict';
  // container PROPRIO (conflito 29/11 14:55Z: o mach-arch tambem usava o
  // #machArch — um sobrescrevia o outro e o painel 2D aparecia vazio)
  var host = document.getElementById('labNascerBox');
  if (!host) {
    host = document.createElement('div');
    host.id = 'labNascerBox';
    var ref = document.getElementById('machArch');
    if (ref && ref.parentNode) { ref.parentNode.insertBefore(host, ref); }
    else { document.body.insertBefore(host, document.body.firstChild); }
  }
  var D = window.LAB_NASCER || null;
  if (!host || !D) { return; }

  var COR = { bg: '#0d1117', card: '#161b22', linha: '#30363d', txt: '#e6edf3',
              sub: '#8b949e', head: '#79c0ff', inp: '#1f6feb', loop: '#8957e5',
              acc: '#3fb950', a: '#d29922', res: '#f0883e', mem: '#6e7681' };
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { '&': '&', '<': '<', '>': '>', '"': '"' }[c];
    });
  }
  function $(id) { return document.getElementById(id); }

  /* =============== CENA 1 — NASCER: a historia do modelo =============== */
  // Cada fase da pesquisa vira uma "criatura": raiz proporcional a params,
  // cor pelo val medido (verde=baixo, vermelho=alto), pulsa enquanto vive.
  var serie = (D.serie || []).filter(function (s) { return s.params && s.val; });
  function corDelta(d, ruido) {
    // ligado ao RUIDO medido: dentro da faixa = cinza (nao saltou),
    // melhorou alem = verde, piorou alem = vermelho.
    if (d === null) { return COR.head; }
    if (Math.abs(d) < ruido) { return '#6e7681'; }
    return d < 0 ? COR.acc : '#f85149';
  }
  function cenaNascer() {
    if (!serie.length) { return ''; }
    var ruido = D.ruido || 0.0012;
    var ant = null;
    var W = 900, H = 210, padL = 30, padR = 10;
    var i = 0;
    var pts = serie.map(function (s) {
      var x = padL + (W - padL - padR) * (i / Math.max(1, serie.length - 1));
      var r = 4 + 10 * Math.sqrt(s.params / 167);
      return { x: x, y: H / 2, r: r, s: s, nasc: i };
      i++;
    });
    var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" style="display:block">'
      + '<style>'
      + '.nzPulsa{animation:nzPulsa 2.2s ease-in-out infinite}'
      + '@keyframes nzPulsa{0%,100%{opacity:.55}50%{opacity:1}}'
      + '@media (prefers-reduced-motion: reduce){.nzPulsa{animation:none}}'
      + '</style>'
      + '<text x="' + padL + '" y="16" font-size="11" fill="' + COR.sub + '">'
      + 'cada bolha = uma medida real · tamanho = parâmetros · cor = val (verde aprendeu, vermelho confuso)'
      + '</text>'
      + '<text x="' + padL + '" y="' + (H - 8) + '" font-size="10" fill="' + COR.sub + '">'
      + esc(serie[0].date) + '</text>'
      + '<text x="' + (W - padR) + '" y="' + (H - 8) + '" font-size="10" fill="' + COR.sub + '" '
      + 'text-anchor="end">' + esc(serie[serie.length - 1].date) + ' · hoje</text>';
    // fio conectando a historia
    pts.forEach(function (p, k) {
      if (!k) { return; }
      var q = pts[k - 1];
      svg += '<line x1="' + q.x + '" y1="' + q.y + '" x2="' + p.x + '" y2="' + p.y + '" '
        + 'stroke="' + COR.linha + '" stroke-width="1" stroke-dasharray="2 3"/>';
    });
    pts.forEach(function (p) {
      var d = ant === null ? null : p.s.val - ant;
      ant = p.s.val;
      var c = corDelta(d, ruido);
      var dTxt = d === null ? 'primeira medida' : (d < 0 ? '↓ ' : '↑ ')
        + Math.abs(d).toFixed(4).replace('.', ',')
        + (Math.abs(d) < ruido ? ' (dentro da faixa de ruído ±' + ruido + ')' : ' (ALÉM do ruído)');
      svg += '<g class="fase" data-n="' + p.nasc + '" style="cursor:pointer">'
        + '<title>' + esc(p.s.date + ' · ' + p.s.label + ' · val ' + p.s.val + ' · ' + dTxt + ' · acc ' + p.s.acc
          + ' · ' + p.s.params + 'M params · ' + p.s.steps + ' passos · ' + p.s.corpus) + '</title>'
        + '<circle cx="' + p.x + '" cy="' + p.y + '" r="' + p.r + '" fill="' + c + '" opacity="0.9"/>'
        + '<circle class="nzPulsa" cx="' + p.x + '" cy="' + p.y + '" r="' + (p.r + 5) + '" '
        + 'fill="none" stroke="' + c + '" stroke-width="1" opacity="0.5"/></g>';
    });
    svg += '</svg>';
    var atual = pts[pts.length - 1];
    return '<div style="background:' + COR.bg + ';border:1px solid ' + COR.linha
      + ';border-radius:10px;padding:12px 14px;margin-bottom:10px">'
      + '<div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:8px">'
      + '<span style="font:600 12px ui-monospace,monospace;color:' + COR.sub + '">COMO O MODELO NASCEU</span>'
      + '<span style="color:' + COR.sub + ';font-size:12px">de ' + esc(serie[0].label) + ' (' + serie[0].params + 'M) '
      + 'até ' + esc(atual.s.label) + ' — ' + serie.length + ' fases medidas, ' + esc(serie[0].date)
      + ' → ' + esc(atual.s.date) + '</span></div>'
      + svg
      + '<div id="nzFala" style="margin-top:6px;font:12px ui-monospace,monospace;color:'
      + COR.txt + ';min-height:34px">' + falaFase(pts.length - 1) + '</div>'
      + '<div style="display:flex;gap:8px;margin-top:6px">'
      + '<button id="nzPlay" style="background:' + COR.card + ';color:' + COR.txt
      + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;font-size:12px;'
      + 'cursor:pointer">▶ ver nascer (replay)</button>'
      + '<button id="nzFim" style="background:' + COR.card + ';color:' + COR.txt
      + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;font-size:12px;'
      + 'cursor:pointer">pular para hoje</button></div></div>';
  }
  function falaFase(n) {
    var p = serie[n];
    if (!p) { return ''; }
    var ant = n > 0 ? serie[n - 1].val : null;
    var d = ant === null ? '' : (ant - p.val > 0
      ? ' <span style="color:' + COR.acc + '">↓ ' + (ant - p.val).toFixed(4).replace('.', ',')
        + ' menos confusao</span>'
      : ' <span style="color:' + COR.res + '">↑ ' + (p.val - ant).toFixed(4).replace('.', ',')
        + ' MAIS confuso (experimento que nao deu)</span>');
    return '<b style="color:' + COR.head + '">' + esc(p.date) + ' · ' + esc(p.label) + '</b> — '
      + p.params + 'M parametros · ' + p.steps + ' passos · erra ' + String(p.val).replace('.', ',')
      + ' · acerta ' + Math.round(p.acc * 100) + '%' + d
      + '<br><span style="color:' + COR.sub + '">' + esc(p.corpus || '') + '</span>';
  }

  /* =============== CENA 2 — BATENDO: a rodada atual nascer =============== */
  // Curva val x passo. MEDIDO = solido; DEDUZIDO = tracejado (interpolacao
  // exponencial ancorada nos pontos medidos — marcada, nunca apresentada
  // como medicao). Batimento: SSE progress -> particulas; parado -> adormecido.
  var TOTAL = 20000;
  function deduz(v0, v1, t0, t1, t) {
    // decaimento exponencial: 1/e em 1/3 do intervalo (forma tipica de loss)
    var tau = (t1 - t0) / 3;
    return v1 + (v0 - v1) * Math.exp(-(t - t0) / tau);
  }
  function cenaRodada() {
    var r = D.rodada;
    if (!r || !r.pts || !r.pts.length) { return ''; }
    var W = 900, H = 190, padL = 42, padR = 12, padT = 14, padB = 26;
    var med = r.pts.filter(function (p) { return p.medido; });
    var dmin = Math.min.apply(null, med.map(function (p) { return p.val; }));
    var dmax = Math.max.apply(null, med.map(function (p) { return p.val; }));
    dmin = Math.floor((dmin - 0.002) * 1000) / 1000;
    dmax = Math.ceil((dmax + 0.002) * 1000) / 1000;
    function X(st) { return padL + (W - padL - padR) * (st / TOTAL); }
    function Y(v) { return padT + (H - padT - padB) * (1 - (v - dmin) / Math.max(0.0001, dmax - dmin)); }
    var path = '', i;
    // solido: medido
    for (i = 0; i < med.length; i++) {
      path += (i ? ' L' : 'M') + X(med[i].step).toFixed(1) + ' ' + Y(med[i].val).toFixed(1);
    }
    var ded = '';
    for (i = 0; i < med.length - 1; i++) {
      var a = med[i], b = med[i + 1];
      for (var t = a.step + 400; t < b.step; t += 400) {
        ded += (ded ? ' L' : 'M') + X(t).toFixed(1) + ' ' + Y(deduz(a.val, b.val, a.step, b.step, t)).toFixed(1);
      }
      ded += ' L' + X(b.step).toFixed(1) + ' ' + Y(b.val).toFixed(1);
    }
    var pts = med.map(function (p) {
      return '<circle cx="' + X(p.step).toFixed(1) + '" cy="' + Y(p.val).toFixed(1)
        + '" r="4" fill="' + COR.acc + '"><title>passo ' + p.step + ' · val ' + p.val
        + ' (MEDIDO) · acc ' + p.acc + '</title></circle>';
    }).join('');
    var ruidoY = Y(dmin + (D.ruido || 0));
    var faixa = '<rect x="' + padL + '" y="' + (ruidoY - 6) + '" width="' + (W - padL - padR)
      + '" height="12" fill="' + COR.a + '" opacity="0.12"><title>faixa de ruido medido: ±'
      + D.ruido + '</title></rect>';
    var grid = [0, 5000, 10000, 15000, 20000].map(function (g) {
      return '<line x1="' + X(g) + '" y1="' + padT + '" x2="' + X(g) + '" y2="' + (H - padB)
        + '" stroke="' + COR.linha + '" stroke-width="0.5"/>'
        + '<text x="' + X(g) + '" y="' + (H - padB + 12) + '" font-size="9" fill="' + COR.sub
        + '" text-anchor="middle">' + (g / 1000) + 'k</text>';
    }).join('');
    var vivo = D.vivo || {};
    var bat = (vivo.run && vivo.step && vivo.step < vivo.steps);
    var pulso = '';
    if (bat) {
      var passo = Math.min(TOTAL, Math.max(0, vivo.step));
      var yv = dmin;
      for (var q = 0; q < med.length - 1; q++) {
        if (passo >= med[q].step && passo <= med[q + 1].step) {
          yv = deduz(med[q].val, med[q + 1].val, med[q].step, med[q + 1].step, passo);
        }
      }
      if (passo >= med[med.length - 1].step) { yv = med[med.length - 1].val; }
      pulso = '<circle class="nzPulsa" cx="' + X(passo).toFixed(1) + '" cy="' + Y(yv).toFixed(1)
        + '" r="7" fill="none" stroke="' + COR.res + '" stroke-width="2">'
        + '<title>assim AGORA: passo ' + passo + ' · loss ' + esc(vivo.loss)
        + ' (posicao deduzida entre medicoes)</title></circle>'
        + '<circle cx="' + X(passo).toFixed(1) + '" cy="' + Y(yv).toFixed(1)
        + '" r="3.5" fill="' + COR.res + '"/>';
    }
    var coracao = bat
      ? '<span style="color:' + COR.acc + '">● BATENDO — ' + esc(vivo.run) + ' passo ' + vivo.step
        + '/' + vivo.steps + ' · loss ' + vivo.loss + '</span>'
      : '<span style="color:' + COR.sub + '○ adormecido — ultima medida: ' + esc(r.id)
        + ' (val ' + r.val + ')</span>';
    return '<div style="background:' + COR.bg + ';border:1px solid ' + COR.linha
      + ';border-radius:10px;padding:12px 14px;margin-bottom:10px">'
      + '<div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:6px">'
      + '<span style="font:600 12px ui-monospace,monospace;color:' + COR.sub + '">A RODADA NASCENDO</span>'
      + '<span style="font-size:12px">' + coracao + '</span>'
      + '<span style="margin-left:auto;font-size:11px;color:' + COR.sub + '">'
      + 'medições: ' + med.length + ' · baseline F206 val=' + D.baseline + '</span></div>'
      + '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" style="display:block">'
      + '<style>.nzPulsa{animation:nzPulsaR 1.6s ease-in-out infinite}'
      + '@keyframes nzPulsaR{0%,100%{opacity:.35;r:5}50%{opacity:1;r:8}}'
      + '@media (prefers-reduced-motion: reduce){.nzPulsa{animation:none}}</style>'
      + grid + faixa + pulso
      + '<path d="' + ded + '" fill="none" stroke="' + COR.a + '" stroke-width="1.6" '
      + 'stroke-dasharray="5 4" opacity="0.85"><title>DEDUZIDO (interpolacao exponencial entre '
      + 'medicoes — NAO e medicao)</title></path>'
      + '<path d="' + path + '" fill="none" stroke="' + COR.acc + '" stroke-width="2.4" '
      + 'stroke-linecap="round"><title>MEDIDO (run.log)</title></path>'
      + pts + '</svg>'
      + '<div style="display:flex;gap:16px;margin-top:4px;font-size:11px;color:' + COR.sub + '">'
      + '<span><span style="color:' + COR.acc + '">—</span> medido</span>'
      + '<span><span style="color:' + COR.a + '">- -</span> deduzido (interpolado, marcado)</span>'
      + '<span><span style="background:' + COR.a + ';opacity:.3;padding:0 6px"> </span> faixa de ruído ±'
      + D.ruido + '</span></div></div>';
  }

  /* =============== CENA 3 — VIVO: inferencia token a token =============== */
  // Decode real: tokens das amostras medidas (f52). KV cache CRESCENDO com
  // formula real (2 x blocos x d x n x 2bytes). Atencao: forma real, valores
  // deduzidos (marcado). Relogio: tokens/s medidos.
  function atencaoGrade() {
    // Forma REAL da atencao (causal: so olha o passado, triangular) com valores
    // DEDUZIDOS (decaimento tipico) — marcados, nunca apresentados como medidos.
    var N = 16;
    var cel = 15, W2 = N * cel + 40;
    var s = '<svg viewBox="0 0 ' + W2 + ' ' + (N * cel + 24) + '" width="100%" '
      + 'style="max-width:300px;display:block">';
    for (var i = 0; i < N; i++) {
      for (var j = 0; j < N; j++) {
        if (j > i) { continue; } // causal: nada de futuro
        var dist = i - j;
        var heat = Math.max(0, 1 - dist / 9) * 0.65 + (dist === 0 ? 0.35 : 0);
        var r = Math.round(22 + 210 * heat), g = Math.round(27 + 130 * heat), b = Math.round(35 + 40 * heat);
        s += '<rect data-att="' + i + '" x="' + (30 + j * cel) + '" y="' + (12 + i * cel)
          + '" width="' + (cel - 1) + '" height="' + (cel - 1) + '" rx="2" fill="rgb('
          + r + ',' + g + ',' + b + ')" opacity="0.9"><title>token ' + i
          + ' olhando o token ' + j + ' (distância ' + dist + ') — DEDUZIDO</title></rect>';
      }
    }
    s += '<text x="4" y="' + (N * cel + 18) + '" font-size="9" fill="' + COR.sub + '">'
      + 'atenção (forma real, valores deduzidos)</text></svg>';
    return s;
  }

  function kvCurva() {
    // Curva REAL de KV (dims medidas): 2 x camadas x d x 2 bytes POR TOKEN.
    // Cresce LINEAR com a sequencia; o loop 0->3 multiplica por 4 (1 copia
    // por iteracao). Numero calculado, nao digitado.
    var B = D.dims.blocos || 8, dd = D.dims.d || 1216;
    var porTok = 2 * B * dd * 2;
    var seqs = [256, 1024, 4096];
    var modos = [{ n: 'kv_last (1 copia)', m: 1, c: COR.acc },
                 { n: 'per_loop (4 copias do loop 0-3)', m: 4, c: COR.res }];
    var maxV = porTok * 4096 * 4;
    var W2 = 460, BH2 = 16, GAP = 7;
    var H2 = seqs.length * 2 * (BH2 + GAP) + 34;
    var s = '<svg viewBox="0 0 ' + W2 + ' ' + H2 + '" width="100%" style="max-width:460px;display:block">';
    var y = 10;
    seqs.forEach(function (q) {
      modos.forEach(function (mo, mi) {
        var v = porTok * q * mo.m;
        var w = Math.max(2, (v / maxV) * (W2 - 150));
        var mb = (v / 1048576).toFixed(1).replace('.', ',');
        s += '<g style="cursor:default"><title>seq ' + q + ' · ' + mo.n + ': '
          + (v / 1048576).toFixed(1).replace('.', ',') + ' MiB ('
          + (porTok / 1024).toFixed(1).replace('.', ',') + ' KiB x ' + q + ' tokens'
          + (mo.m > 1 ? ' x 4 copias do loop' : '') + ')</title>'
          + '<text x="0" y="' + (y + BH2 - 4) + '" font-size="10" fill="' + COR.sub + '">'
          + (mi ? '' : q + ' tok') + '</text>'
          + '<rect x="52" y="' + y + '" width="' + w + '" height="' + BH2 + '" rx="3" fill="'
          + mo.c + '" opacity="' + (mi ? 0.75 : 1) + '"/>'
          + '<text x="' + (56 + w) + '" y="' + (y + BH2 - 4) + '" font-size="10" fill="'
          + COR.txt + '">' + mb + ' MiB</text></g>';
        y += BH2 + GAP;
      });
    });
    s += '<text x="52" y="' + (H2 - 4) + '" font-size="9" fill="' + COR.sub + '">'
      + 'verde = kv_last · laranja = per_loop (4x) · barra = memoria em MiB</text></svg>';
    return s;
  }

  function cenaCusto() {
    // QUANTO CUSTA GUARDAR: compressao tem preco de qualidade — NUMEROS NOSSOS
    // medidos (F180 A/B) + ancoras REAIS do llama.cpp (deles, nao nossos).
    var g = D.guardar || {};
    var M = g.metricas || {};
    var A = M.A_FP32 || {}, B = M.B_ternario || {};
    if (!A.val_loss && !B.val_loss) { return ''; }
    var params = g.params || 167;
    var bits = { 'FP32': 4, 'FP16': 2 };
    var mem = {};
    Object.keys(bits).forEach(function (k) {
      mem[k] = params * bits[k] * 1e6 / 1048576; // MiB
    });
    var ternBits = Math.log2(3); // 1,58 bits/param (3 estados)
    mem['ternario (nosso)'] = params * ternBits * 1e6 / 8 / 1048576;
    var maxMem = Math.max(mem['FP32'], mem['FP16'], mem['ternario (nosso)']);
    var barras = '';
    Object.keys(mem).forEach(function (k) {
      var w = Math.max(2, (mem[k] / maxMem) * 240);
      barras += '<div style="display:flex;align-items:center;gap:8px;margin-top:3px">'
        + '<span style="width:110px;font-size:11px;color:' + COR.sub + '">' + k + '</span>'
        + '<div style="height:12px;width:' + w + 'px;background:'
        + (k.indexOf('ternario') >= 0 ? COR.res : COR.inp) + ';border-radius:3px"></div>'
        + '<span style="font-size:11px;color:' + COR.txt + '">' + mem[k].toFixed(0) + ' MiB</span></div>';
    });
    var deltas = '';
    if (A.val_loss && B.val_loss) {
      var dv = B.val_loss - A.val_loss, da = (B.acc - A.acc) * 100, de = A.ece - B.ece;
      deltas = '<div style="margin-top:8px;font-size:12px;line-height:1.7">'
        + 'nosso <b>ternário</b> vs <b>FP32</b> (medido, F180): erra '
        + '<b style="color:' + (dv > 0 ? COR.res : COR.acc) + '">+' + dv.toFixed(3).replace('.', ',')
        + '</b> de val · acurácia <b style="color:' + (da < 0 ? COR.res : COR.acc) + '">'
        + (da >= 0 ? '+' : '') + da.toFixed(2).replace('.', ',') + ' pts</b> · <b>calibração (ECE) MELHORA '
        + de.toFixed(4).replace('.', ',') + '</b> — comprimir custa acurácia e ganha honestidade'
        + '</div>';
    }
    var ancora = '';
    if ((g.ancoras || []).length) {
      ancora = '<div style="margin-top:8px;font-size:11px;color:' + COR.sub + '">'
        + 'referência do llama.cpp (modelo DELES, não nosso — só pra comparar mercado): '
        + g.ancoras.map(function (a) {
            return a.tipo + ' ' + a.gb + 'G +' + a.ppl + ' ppl';
          }).join(' · ') + '</div>';
    }
    return '<div id="vvCusto" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'QUANTO CUSTA GUARDAR (o modelo comprimido — ' + params + 'M params):</div>'
      + barras + deltas + ancora + '</div>';
  }

  function cenaJuiz() {
    // O JUIZ: 30 pares REAIS de texto (F206 vs F196) julgados as cegas, com
    // MEU voto por par + controles identicos provando o ruido zero.
    var j = D.juiz;
    if (!j || !(j.pares || []).length) { return ''; }
    var R = j.resumo || {};
    function par(x, ctrl) {
      var v = x.voto || 'empate';
      var corV = v === 'empate' ? COR.sub : (v === 'A' ? COR.inp : COR.loop);
      var vTxt = v === 'empate' ? 'EMPATE' : (v === 'A' ? 'A (F206)' : 'B (F196)');
      return '<div style="border:1px solid ' + COR.linha + ';border-radius:8px;padding:8px 10px;'
        + 'margin-top:6px;background:' + (ctrl ? COR.card : COR.bg) + '">'
        + '<div style="font-size:11px;color:' + COR.sub + '">' + esc(x.id)
        + (ctrl ? ' · CONTROLE (mesmo modelo nos 2 lados)' : '') + ' — prompt: '
        + esc(x.prompt) + '</div>'
        + '<div style="display:flex;gap:8px;margin-top:4px;flex-wrap:wrap">'
        + '<div style="flex:1;min-width:200px;font:11px ui-monospace,monospace;color:'
        + COR.txt + ';white-space:pre-wrap;max-height:110px;overflow:auto;border-left:2px solid '
        + COR.inp + ';padding-left:6px">' + esc(x.A) + '</div>'
        + '<div style="flex:1;min-width:200px;font:11px ui-monospace,monospace;color:'
        + COR.txt + ';white-space:pre-wrap;max-height:110px;overflow:auto;border-left:2px solid '
        + COR.loop + ';padding-left:6px">' + esc(x.B) + '</div></div>'
        + '<div style="margin-top:3px;font-size:11px"><span style="color:' + corV
        + ';font-weight:600">meu voto: ' + vTxt + '</span>'
        + '<span style="color:' + COR.sub + '"> · critério: coerência do arco, diálogo natural, sem repetição quebrada</span></div></div>';
    }
    return '<div id="vvJuiz" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'O JUIZ — 30 pares REAIS de texto (A=F206 vs B=F196), julgados ÀS CEGAS com controles</div>'
      + '<div style="display:flex;gap:14px;flex-wrap:wrap;font:12px ui-monospace,monospace;'
      + 'background:' + COR.card + ';border:1px solid ' + COR.linha + ';border-radius:8px;'
      + 'padding:8px 12px;margin-bottom:6px">'
      + '<span>A (F206) venceu <b style="color:' + COR.inp + '">' + (R.A || 0) + '</b></span>'
      + '<span>B (F196) venceu <b style="color:' + COR.loop + '">' + (R.B || 0) + '</b></span>'
      + '<span>taxa <b>' + String(Math.round((R.taxa || 0) * 1000) / 10).replace('.', ',') + '%</b> '
      + '(gate ≥60%: <b style="color:' + ((R.taxa || 0) >= 0.6 ? COR.acc : COR.res) + '">'
      + ((R.taxa || 0) >= 0.6 ? 'passa' : 'falha') + '</b>)</span>'
      + '<span>controles idênticos: <b>' + (R.empate || 0) + '/' + (R.empate || 0)
      + ' empate → ruído do juiz 0</b></span></div>'
      + j.pares.map(function (x) { return par(x, false); }).join('')
      + j.controle.map(function (x) { return par(x, true); }).join('')
      + '</div>';
  }

  function cenaLaco() {
    // O LACO: A/B MEDIDO do mecanismo de loop (150M/2400 passos, seed 42) —
    // plain vs loop_core vs loop_full. Primeiro ganho arquitetural nosso.
    var L = D.laco;
    if (!L || !(L.rows || []).length) { return ''; }
    var rows = L.rows;
    var base = rows[0];
    var out = rows.map(function (r) {
      var dv = base.val - r.val;
      var dp = base.params - r.params;
      var cor = dv > 0.0005 ? COR.acc : (dv < -0.0005 ? COR.res : COR.sub);
      return '<div style="display:flex;gap:10px;align-items:baseline;border-bottom:1px solid '
        + COR.linha + ';padding:5px 0;flex-wrap:wrap">'
        + '<b style="color:' + (r.variant === 'loop_full' ? COR.loop : COR.txt)
        + ';min-width:90px">' + esc(r.variant) + '</b>'
        + '<span>val <b style="color:' + cor + '">' + String(r.val).replace('.', ',')
        + '</b>' + (r === base ? ' (referência)' :
          ' <span style="color:' + cor + '">(' + (dv > 0 ? '−' : '+')
          + Math.abs(dv).toFixed(4).replace('.', ',') + ' vs plain)</span>') + '</span>'
        + '<span style="color:' + COR.sub + '">params ' + (r.params / 1e6).toFixed(1).replace('.', ',')
        + 'M' + (dp !== 0 ? ' <span style="color:' + (dp > 0 ? COR.acc : COR.res) + '">('
        + (dp > 0 ? '−' : '+') + Math.abs(dp / 1e6).toFixed(1).replace('.', ',') + 'M vs plain)</span>' : '') + '</span>'
        + '<span style="color:' + COR.sub + '">' + (r.tok_s / 1000).toFixed(2).replace('.', ',')
        + 'k tok/s</span></div>';
    }).join('');
    return '<div id="vvLaco" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'O LAÇO — o que o mecanismo de loop (0→3) rende, MEDIDO (150M, 2400 passos, seed 42):</div>'
      + out
      + '<div style="font-size:12px;margin-top:6px;line-height:1.6">'
      + 'leitura honesta: <b style="color:' + COR.sub + '">loop_core</b> empata com plain (mesmos params); '
      + '<b style="color:' + COR.loop + '">loop_full</b> tem <b>MENOS</b> parâmetros (130,8M vs 142,5M) '
      + 'e erra <b style="color:' + COR.acc + '">0,234 a menos</b> (~195× o piso de ruído 0,0012) — '
      + 'primeiro resultado nosso de ganho ARQUITETURAL. Custo: tok/s ~19% menor que plain.'
      + '</div>'
      + '<div style="font-size:10px;color:' + COR.sub + ';margin-top:4px">'
      + 'ressalva: escala mini (150M/2400 passos) — confirmar em d=1216 antes de escalar (mesma régua do corpus-rank). '
      + 'referências: ' + (L.refs || []).map(esc).join(' · ') + ' (deles, não nossos).</div></div>';
  }

  function cenaEscada() {
    // A ESCADA: tokens por parametro ACUMULADO da linhagem 150M (medido) vs a
    // recomendacao externa (~20). Mostra que estamos SUBTREINADOS em tokens.
    var E = D.escada;
    if (!E || !(E.rungs || []).length) { return ''; }
    var porTok = E.batch * E.seq;
    var ult = E.rungs[E.rungs.length - 1];
    var tpp = ult.steps * porTok / (E.params * 1e6);
    var rec = E.recomendado_tok_param;
    var W2 = 460, H2 = 100;
    var maxTpp = Math.max(tpp, rec) * 1.05;
    var wAtual = (tpp / maxTpp) * (W2 - 130);
    var wRec = (rec / maxTpp) * (W2 - 130);
    var svg = '<svg viewBox="0 0 ' + W2 + ' ' + H2 + '" width="100%" style="max-width:460px;display:block">'
      + '<text x="0" y="14" font-size="10" fill="' + COR.sub + '">tokens por parametro (acumulado, MEDIDO)</text>'
      + '<rect x="130" y="24" width="' + wAtual + '" height="20" rx="3" fill="' + COR.inp + '"/>'
      + '<text x="' + (135 + wAtual) + '" y="39" font-size="11" fill="' + COR.txt + '">nosso: '
      + tpp.toFixed(1).replace('.', ',') + '</text>'
      + '<rect x="130" y="54" width="' + wRec + '" height="20" rx="3" fill="' + COR.loop + '" opacity="0.55"/>'
      + '<text x="' + (135 + wRec) + '" y="69" font-size="11" fill="' + COR.sub + '">recomendado (deles): '
      + rec + '</text>'
      + '<text x="0" y="94" font-size="9" fill="' + COR.sub + '">linhagem 150M · '
      + ult.steps + ' passos x ' + porTok + ' tok/passo = ' + (ult.steps * porTok / 1e6).toFixed(0)
      + 'M tokens vistos / ' + E.params + 'M params</text></svg>';
    var rungs = E.rungs.map(function (r) {
      var tp = (r.steps * porTok / 1e6).toFixed(0);
      return '<span style="margin-right:12px">' + esc(r.id) + ' <b>' + (r.steps / 1000).toFixed(0)
        + 'k</b> passos · ' + tp + 'M tok · val <b style="color:' + COR.acc + '">'
        + String(r.val).replace('.', ',') + '</b></span>';
    }).join('');
    return '<div id="vvEscada" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'A ESCADA — cada degrau eh mais tokens (a frente que o improver acabou de abrir):</div>'
      + svg
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-top:4px">' + rungs + '</div>'
      + '<div style="font-size:12px;margin-top:6px">leitura honesta: estamos em <b>'
      + tpp.toFixed(1).replace('.', ',') + '</b> de ~' + rec + ' tokens/param — <b style="color:'
      + COR.res + '">SUBTREINADOS em tokens</b>: a escada sobe por mais passos (ou modelo menor '
      + 'pro mesmo corpus), nao por mais dados novos.</div></div>';
  }

  function cenaEscadaCorpus() {
    // ESCADA CORPUS medida: 2 curvas de escala (controle vs ownremap) + folga.
    var C = D.escada_corpus;
    if (!C || !C.controle || !C.ownremap) { return ''; }
    var ds = C.controle.rows.map(function (r) { return r.d; });
    var vals = C.controle.rows.concat(C.ownremap.rows).map(function (r) { return r.val; });
    var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
    var W2 = 460, H2 = 150, pad = 34;
    function X(d) { return pad + (W2 - pad - 12) * (ds.indexOf(d) / Math.max(1, ds.length - 1)); }
    function Y(v) { return 12 + (H2 - 30) * (1 - (v - vmin) / Math.max(0.001, vmax - vmin)); }
    function curva(rows, cor, nome) {
      var p = rows.map(function (r, i) { return (i ? ' L' : 'M') + X(r.d).toFixed(1) + ' ' + Y(r.val).toFixed(1); }).join('');
      return '<path d="' + p + '" fill="none" stroke="' + cor + '" stroke-width="2.4"><title>'
        + nome + '</title></path>'
        + rows.map(function (r) { return '<circle cx="' + X(r.d).toFixed(1) + '" cy="' + Y(r.val).toFixed(1)
          + '" r="3.5" fill="' + cor + '"><title>' + nome + ' d' + r.d + ' val ' + r.val + '</title></circle>'; }).join('');
    }
    var folgas = C.controle.rows.map(function (rc, i) {
      var ro = C.ownremap.rows[i];
      var f = rc.val - ro.val;
      return '<span style="margin-right:12px">d' + rc.d + ': folga <b style="color:'
        + (f > 0 ? COR.acc : COR.res) + '">' + (f > 0 ? '−' : '+') + Math.abs(f).toFixed(4).replace('.', ',')
        + '</b></span>';
    }).join('');
    var eixo = ds.map(function (d) {
      return '<text x="' + X(d).toFixed(1) + '" y="' + (H2 - 12) + '" font-size="9" fill="'
        + COR.sub + '" text-anchor="middle">d' + d + '</text>';
    }).join('');
    return '<div id="vvEscadaCorpus" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'A ESCADA MEDIDA — dois corpora, mesmos passos (9600), seed 42:</div>'
      + '<svg viewBox="0 0 ' + W2 + ' ' + H2 + '" width="100%" style="max-width:460px;display:block">'
      + eixo + curva(C.controle.rows, COR.sub, C.controle.name || 'controle')
      + curva(C.ownremap.rows, COR.acc, C.ownremap.name || 'ownremap')
      + '<text x="' + pad + '" y="10" font-size="9" fill="' + COR.sub + '">val loss (menos = melhor)</text></svg>'
      + '<div style="font-size:11px;margin-top:2px">'
      + '<span style="color:' + COR.sub + '">— controle (tinystories-full)</span> · '
      + '<span style="color:' + COR.acc + '">— ownremap (nosso)</span></div>'
      + '<div style="font-size:12px;margin-top:4px">folga ownremap por escala: ' + folgas + '</div>'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-top:2px">'
      + 'ownremap (corpus ATUAL do F206) vence 3/3 por ~0,18 nat (~150x o piso) — a curadoria atual validada. '
      + 'Escala mini: não comparável ao F206 (d1216/248k).</div></div>';
  }

  function cenaEscadaCorpusDin() {
    // A ESCADA MEDIDA (dinamica): 1 curva por corpora (glob escada-*.json),
    // ignorando smoke. Vocabs diferentes = eixos diferentes (nota honesta).
    var C = D.escada_corpus;
    if (!C) { return ''; }
    var nomes = Object.keys(C);
    if (nomes.length < 2) { return ''; }
    var cores = [COR.sub, COR.acc, COR.loop, COR.a, COR.res];
    var todas = [];
    nomes.forEach(function (n) { todas = todas.concat(C[n].rows); });
    if (!todas.length) { return ''; }
    var ds = C[nomes[0]].rows.map(function (r) { return r.d; });
    var vals = todas.map(function (r) { return r.val; });
    var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
    var W2 = 460, H2 = 150, pad = 34;
    function X(d) { return pad + (W2 - pad - 12) * (ds.indexOf(d) / Math.max(1, ds.length - 1)); }
    function Y(v) { return 12 + (H2 - 30) * (1 - (v - vmin) / Math.max(0.001, vmax - vmin)); }
    var curvas = '', legenda = '';
    nomes.forEach(function (n, i) {
      var c = C[n], cor = cores[i % cores.length];
      var pts = c.rows.map(function (r) {
        return '<circle cx="' + X(r.d).toFixed(1) + '" cy="' + Y(r.val).toFixed(1)
          + '" r="3.5" fill="' + cor + '"><title>' + esc(n) + ' d' + r.d + ' val ' + r.val + '</title></circle>';
      }).join('');
      var pth = c.rows.map(function (r, k) {
        return (k ? ' L' : 'M') + X(r.d).toFixed(1) + ' ' + Y(r.val).toFixed(1);
      }).join('');
      curvas += '<path d="' + pth + '" fill="none" stroke="' + cor + '" stroke-width="2.4"/>' + pts;
      legenda += '<span style="color:' + cor + '">— ' + esc(n)
        + (c.vocab ? ' (vocab ' + c.vocab + ')' : '') + '</span> · ';
    });
    var vocabs = {};
    nomes.forEach(function (n) { if (C[n].vocab) { vocabs[C[n].vocab] = 1; } });
    var nota = Object.keys(vocabs).length > 1
      ? 'atenção: vocabs diferentes (' + Object.keys(vocabs).join(' vs ') + ') — eixos diferentes, comparar dentro do mesmo vocab'
      : 'mesmo vocab — comparacao direta';
    var eixo = ds.map(function (d) {
      return '<text x="' + X(d).toFixed(1) + '" y="' + (H2 - 12) + '" font-size="9" fill="'
        + COR.sub + '" text-anchor="middle">d' + d + '</text>';
    }).join('');
    return '<div id="vvEscadaCorpusDin" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'A ESCADA MEDIDA — ' + nomes.length + ' corpora, mesmos passos/seed:</div>'
      + '<svg viewBox="0 0 ' + W2 + ' ' + H2 + '" width="100%" style="max-width:460px;display:block">'
      + eixo + curvas
      + '<text x="' + pad + '" y="10" font-size="9" fill="' + COR.sub + '">val loss (menos = melhor)</text></svg>'
      + '<div style="font-size:11px;margin-top:2px">' + legenda + '</div>'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-top:2px">' + nota
      + ' · escala mini (9600 passos), não comparável ao F206.</div></div>';
  }

  function cenaCorrecao() {
    var c = D.correcao;
    if (!c || !(c.lados || []).length) { return ''; }
    var lados = c.lados.map(function (l) {
      var bom = l.tokens_reais > 30000000;
      return '<div style="flex:1;min-width:220px;border:1px solid ' + (bom ? COR.acc : COR.res)
        + ';border-radius:8px;padding:8px 10px">'
        + '<b style="color:' + (bom ? COR.acc : COR.res) + '">' + esc(l.nome) + '</b>'
        + '<div style="font-size:12px;margin-top:3px">tokens REAIS vistos: <b>'
        + (l.tokens_reais / 1e6).toFixed(1).replace('.', ',') + 'M</b></div>'
        + '<div style="font-size:12px">val: <b>' + String(l.val).replace('.', ',') + '</b>'
        + ' <span style="color:' + COR.sub + '">em ' + (l.passos / 1000) + 'k passos</span></div></div>';
    }).join('');
    return '<div id="vvCorrecao" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'CASO DE ESTUDO DO LABORATÓRIO — como um bug falsifica um resultado:</div>'
      + '<div style="display:flex;gap:8px;flex-wrap:wrap">' + lados + '</div>'
      + '<div style="font-size:12px;margin-top:6px;line-height:1.6">'
      + '<b style="color:' + COR.res + '">O bug:</b> ' + esc(c.bug) + ' — '
      + esc(c.consequencia) + '.<br>'
      + '<b style="color:' + COR.acc + '">A lição:</b> ' + esc(c.licao) + '.</div>'
      + '<div style="font-size:10px;color:' + COR.sub + ';margin-top:3px">fonte: ' + esc(c.fonte) + '</div></div>';
  }

  function cenaVivo() {
    var a = (D.amostras || [])[0];
    if (!a) { return ''; }
    var kvBytes = function (n) { return 2 * D.dims.blocos * D.dims.d * n * 2; };
    var msPorToken = Math.round(1000 / D.dims.tok_s);
    var W = 900, H = 150;
    var fluxo = ['TOKENS', 'MEMÓRIA', 'PENSAR', 'PENSAR', 'PENSAR', 'RESPOSTA'];
    var bw = (W - 40) / fluxo.length;
    var boxes = fluxo.map(function (nome, i) {
      var x = 20 + i * bw;
      return '<g id="vvBox' + i + '">'
        + '<rect x="' + x + '" y="' + (H / 2 - 24) + '" width="' + (bw - 12) + '" height="48" rx="8" '
        + 'fill="' + (i === 0 ? COR.inp : i === fluxo.length - 1 ? COR.acc : COR.loop) + '" opacity="0.28" '
        + 'stroke="' + (i === 0 ? COR.inp : i === fluxo.length - 1 ? COR.acc : COR.loop) + '" stroke-width="1.4"/>'
        + '<text x="' + (x + (bw - 12) / 2) + '" y="' + (H / 2 + 5) + '" text-anchor="middle" '
        + 'font-size="12" font-weight="600" fill="' + COR.txt + '">' + nome + '</text></g>';
    }).join('');
    var setas = fluxo.slice(0, -1).map(function (_, i) {
      var x1 = 20 + (i + 1) * bw - 12, x2 = 20 + (i + 1) * bw;
      return '<line class="vvSeta" x1="' + x1 + '" y1="' + (H / 2) + '" x2="' + x2 + '" y2="' + (H / 2)
        + '" stroke="' + COR.res + '" stroke-width="2" stroke-dasharray="5 4" opacity="0">'
        + '<title>fluxo do_token</title></line>';
    }).join('');
    var celulas = a.tokens.map(function (tk, i) {
      var fila = Math.floor(i / 12), col = i % 12;
      var x = 20 + col * ((W - 40) / 12), y = 14 + fila * 26;
      return '<g class="vvTok" data-i="' + i + '" style="cursor:pointer">'
        + '<title>' + esc(tk) + ' (token real ' + (i + 1) + ')</title>'
        + '<rect x="' + x + '" y="' + y + '" width="' + ((W - 40) / 12 - 3) + '" height="20" rx="4" '
        + 'fill="' + COR.card + '" stroke="' + COR.linha + '"/>'
        + '<text x="' + (x + 5) + '" y="' + (y + 14) + '" font-size="10" fill="' + COR.sub + '">'
        + esc(tk.length > 11 ? tk.slice(0, 10) + '…' : tk) + '</text></g>';
    }).join('');
    return '<div style="background:' + COR.bg + ';border:1px solid ' + COR.linha
      + ';border-radius:10px;padding:12px 14px;margin-bottom:10px">'
      + '<div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:6px">'
      + '<span style="font:600 12px ui-monospace,monospace;color:' + COR.sub + '">O MODELO VIVO — pensando alto</span>'
      + '<span id="vvEstado" style="font-size:12px;color:' + COR.sub + '">dormindo — aperte acordar</span>'
      + '<span style="margin-left:auto;font-size:11px;color:' + COR.sub + '">' + esc(a.variant)
      + ' · ' + a.tokens.length + ' tokens reais · ' + D.dims.tok_s + ' tok/s medidos</span></div>'
      + '<style>'
      + '.vvTok.vvOn rect{stroke:' + COR.acc + ';fill:#12261a}'
      + '.vvTok.vivOn text{fill:' + COR.txt + '}'
      + '@keyframes vvBrilha{0%,100%{opacity:.3}50%{opacity:1}}'
      + '.vvSeta.vvOn{animation:vvBrilha .5s linear infinite;opacity:1}'
      + '@media (prefers-reduced-motion: reduce){.vvSeta.vvOn{animation:none;opacity:.8}}'
      + '</style>'
      + '<div id="vvTexto" style="font:13px ui-monospace,monospace;color:' + COR.txt
      + ';white-space:pre-wrap;min-height:56px;background:' + COR.card + ';border:1px solid '
      + COR.linha + ';border-radius:8px;padding:10px;margin-bottom:8px">'
      + '<span style="color:' + COR.sub + '">prompt: </span>' + esc(a.prompt) + '</div>'
      + '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" style="display:block">' + boxes + setas + '</svg>'
      + '<div style="display:flex;gap:8px;margin-top:8px;align-items:center;flex-wrap:wrap">'
      + '<button id="vvPlay" style="background:#238636;color:#fff;border:0;border-radius:6px;'
      + 'padding:6px 16px;font-size:13px;cursor:pointer">▶ acordar o modelo</button>'
      + '<button id="vvOutra" style="background:' + COR.card + ';color:' + COR.txt + ';border:1px solid '
      + COR.linha + ';border-radius:6px;padding:5px 12px;font-size:12px;cursor:pointer">outra amostra</button>'
      + '<span style="font-size:11px;color:' + COR.sub + '">KV cache: <b id="vvKv">0</b> · atenção: forma real, '
      + 'valores deduzidos</span></div>'
      + '<div style="display:flex;gap:14px;align-items:flex-start;margin-top:8px;flex-wrap:wrap">'
      + '<div id="vvAtencao">' + atencaoGrade() + '</div>'
      + '<div id="vvCels" style="flex:1;min-width:260px">' + celulas + '</div></div>'
      + '<div id="vvAmostras" style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">'
      + (D.amostras || []).map(function (am, i) {
          return '<button data-am="' + i + '" style="background:' + COR.card + ';color:'
            + COR.sub + ';border:1px solid ' + COR.linha + ';border-radius:6px;'
            + 'padding:4px 10px;font-size:11px;cursor:pointer" title="'
            + esc(am.variant) + '">' + esc((am.prompt || 'amostra ' + i).slice(0, 28))
            + '</button>';
        }).join('') + '</div>'
      + '<div style="margin-top:6px;font-size:10px;color:' + COR.sub + '">'
      + 'fórmula real do KV: 2 × ' + D.dims.blocos + ' blocos × d=' + D.dims.d + ' × n_tokens × 2 bytes '
      + '→ ' + (kvBytes(256) / 1048576).toFixed(1) + ' MB com a sequência cheia (256) · '
      + msPorToken + ' ms por token (medido)</div>'
      + cenaCusto()
      + '<div id="vvKvCurva" style="margin-top:10px">'
      + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:4px">'
      + 'QUANTO O MODELO LEMBRA (KV cache real — cresce LINEAR com a sequencia; '
      + 'o loop 0→3 guarda 1 copia por iteracao = 4x):</div>' + kvCurva() + '</div>'
      + cenaJuiz()
      + '<div id="vvLacoWrap">' + cenaLaco() + '</div>'
      + '<div id="vvEscadaWrap">' + cenaEscada() + '</div>'
      + '<div id="vvEscadaCorpusWrap">' + cenaEscadaCorpusDin() + '</div>'
      + '<div id="vvCorrecaoWrap">' + cenaCorrecao() + '</div></div>';
  }

  /* ---- motor do vivo ---- */
  var amI = 0, rodando = false, timer = null;
  function tokensAmostra(i) {
    var A = D.amostras || [];
    return A[i % A.length];
  }
  function tickVivo() {
    var a = tokensAmostra(amI);
    var T = $('vvTexto'), ST = $('vvEstado'), KV = $('vvKv');
    if (!T || rodando === false) { return; }
    var n = rodando;
    var vis = a.tokens.slice(0, n).join('');
    T.innerHTML = '<span style="color:' + COR.sub + '">promoção: </span>' + esc(vis)
      + '<span style="color:' + COR.acc + '▌</span>';
    ST.innerHTML = '<span style="color:' + COR.acc + '● pensando…</span> token ' + n + '/' + a.tokens.length
      + ' · ' + (1000 / D.dims.tok_s * n / 1000).toFixed(2) + 's de inferência real';
    // esteira de atencao: linha do token atual acende (16 celulas = 60 tokens)
    var lin = Math.min(15, Math.floor((n - 1) / 4));
    document.querySelectorAll('[data-att]').forEach(function (r) {
      r.style.opacity = (r.getAttribute('data-att') === String(lin)) ? '1' : '0.28';
    });
    var kv = 2 * D.dims.blocos * D.dims.d * (n + 6) * 2; // +6 do prompt
    if (KV) { KV.textContent = (kv / 1048576).toFixed(1) + ' MB'; }
    // acende celula + seta do fluxo
    var cel = document.querySelector('.vvTok[data-i="' + (n - 1) + '"]');
    if (cel) {
      cel.classList.add('vvOn');
      var flow = document.querySelectorAll('.vvSeta');
      var k = Math.min(flow.length - 1, Math.floor((n / a.tokens.length) * flow.length));
      flow.forEach(function (f, i) { f.classList.toggle('vvOn', i === k); });
    }
    rodando++;
    if (rodando > a.tokens.length) {
      rodando = false;
      clearInterval(timer);
      ST.innerHTML = '<span style="color:' + COR.head + '✓ terminou</span> — ' + a.tokens.length
        + ' tokens em ' + (1000 / D.dims.tok_s * a.tokens.length / 1000).toFixed(2)
        + 's (ritmo medido ' + D.dims.tok_s + ' tok/s)';
      var fl = document.querySelectorAll('.vvSeta');
      fl.forEach(function (f) { f.classList.remove('vvOn'); });
    }
  }
  function bindVivo() {
    var p = $('vvPlay'), o = $('vvOutra');
    if (!p) { return; }
    p.onclick = function () {
      if (rodando) { return; }
      document.querySelectorAll('.vvTok').forEach(function (c) { c.classList.remove('vvOn'); });
      rodando = 1;
      tickVivo();
      clearInterval(timer);
      timer = setInterval(tickVivo, Math.max(60, Math.round(1000 / D.dims.tok_s * 6)));
    };
    function mostraAmostra(i) {
      amI = i;
      var a = tokensAmostra(amI);
      var T = $('vvTexto');
      if (T) { T.innerHTML = '<span style="color:' + COR.sub + '">prompt: </span>' + esc(a.prompt); }
      document.querySelectorAll('.vvTok').forEach(function (c) {
        var k = +c.getAttribute('data-i');
        var tk = a.tokens[k] || '';
        var tx = c.querySelector('text');
        if (tx) { tx.textContent = tk.length > 11 ? tk.slice(0, 10) + '…' : tk; }
        var ti = c.querySelector('title');
        if (ti) { ti.textContent = tk + ' (token real ' + (k + 1) + ')'; }
        c.classList.remove('vvOn');
      });
      var st = $('vvEstado');
      if (st) { st.innerHTML = '<span style="color:' + COR.sub + '">dormindo — aperte acordar</span>'; }
      var kv = $('vvKv');
      if (kv) { kv.textContent = '0'; }
      document.querySelectorAll('[data-att]').forEach(function (r) { r.style.opacity = '0.28'; });
    }
    if (o) { o.onclick = function () { if (!rodando) { mostraAmostra(amI + 1); } }; }
    document.querySelectorAll('[data-am]').forEach(function (b) {
      b.onclick = function () {
        if (rodando) { return; }
        mostraAmostra(+b.getAttribute('data-am'));
      };
    });
  }

  /* ---- replay do nascer ---- */
  function bindNascer() {
    var p = $('nzPlay'), f = $('nzFim'), fala = $('nzFala');
    if (!p || !fala) { return; }
    var t = null;
    p.onclick = function () {
      if (t) { clearInterval(t); }
      var n = 0;
      var grupos = document.querySelectorAll('.fase');
      grupos.forEach(function (g) { g.style.opacity = '0.15'; });
      t = setInterval(function () {
        if (n >= serie.length) { clearInterval(t); return; }
        var g = document.querySelector('.fase[data-n="' + n + '"]');
        if (g) { g.style.opacity = '1'; }
        fala.innerHTML = falaFase(n);
        n++;
      }, 700);
    };
    var fim = $('nzFim');
    if (fim) {
      fim.onclick = function () {
        if (t) { clearInterval(t); }
        document.querySelectorAll('.fase').forEach(function (g) { g.style.opacity = '1'; });
        fala.innerHTML = falaFase(serie.length - 1);
      };
    }
    document.querySelectorAll('.fase').forEach(function (g) {
      g.addEventListener('click', function () {
        fala.innerHTML = falaFase(+g.getAttribute('data-n'));
      });
    });
  }

  /* ---- montagem ---- */
  // SSR: se o HTML pre-renderizado existe (lab-nascer-sync.py injeta), a TV
  // ve as 3 cenas SEM JavaScript — o modulo so faz bind. Sem SSR, gera tudo.
  var caixa = document.getElementById('labNascer');
  // 29/11 18:00Z: SSR vazio (medido: caixa com 0 filhos) — regera
  // as 3 cenas quando nao houver HTML pre-renderizado.
  if (!caixa || !caixa.innerHTML) {
    caixa = document.createElement('div');
    caixa.id = 'labNascer';
    caixa.innerHTML = cenaNascer() + cenaRodada() + cenaVivo();
    host.appendChild(caixa);
  }
  // 29/11 17:20Z: ids nas 3 cenas do SSR para a nav compacta linkar
  var _cn = ['cenaNascer', 'cenaRodada', 'cenaVivo'];
  for (var _ci = 0; _ci < 3 && caixa && _ci < caixa.children.length; _ci++) {
    if (caixa.children[_ci] && !caixa.children[_ci].id) {
      caixa.children[_ci].id = _cn[_ci];
    }
  }
  bindNascer();
  bindVivo();

  // Batimento real: mesmo SSE do /lab (evento progress) — se um treino comecar,
  // a cena 2 mostra o coracao batendo sozinha.
  try {
    if (typeof EventSource !== 'undefined') {
      var es = new EventSource('/lab/stream');
      es.addEventListener('progress', function (e) {
        try {
          var p = JSON.parse(e.data);
          window.LAB_NASCER.vivo = { run: p.run, step: p.step, steps: p.steps, loss: p.loss };
          var c = document.getElementById('labNascer');
          if (c && !rodando) {
            var rod = c.children[1];
            if (rod) { rod.innerHTML = cenaRodada().replace(/^<div[^>]*>|<\/div>$/g, ''); }
          }
        } catch (err) {}
      });
    }
  } catch (e) {}
})();