/**
 * drilldown.js — Enhanced drilldown for Lab 3D Three.js scene.
 * Provides code-line-level drilldown with badges (REAL/DERIVADO/CONCEITUAL).
 *
 * Integração: colar o conteúdo deste arquivo no index.html dentro de <script>
 * antes do script principal lab3d.js, ou importar via eval() no hub.
 */

const LabDrilldown = (function () {
  'use strict';

  // Mapeamento de partes da máquina -> arquivo:linha do código real
  // Baseado em nixos-ai/modules/ai/jarvis/src/ e scripts/
  const CODE_MAP = {
    // Entrada / Embedding
    'token': { file: 'modules/ai/jarvis/src/jarvis/core/embedding.py', line: 42, badge: 'REAL', method: 'embed()' },
    'embed': { file: 'modules/ai/jarvis/src/jarvis/core/embedding.py', line: 89, badge: 'REAL', method: 'mean_pool()' },
    'pos': { file: 'modules/ai/jarvis/src/jarvis/core/embedding.py', line: 156, badge: 'REAL', method: 'add_positional()' },

    // Blocos de atenção
    'b0': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 234, badge: 'REAL', method: 'Block.forward()' },
    'b1': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 287, badge: 'REAL', method: 'Block.forward(beta=0.05)' },
    'ln1': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 198, badge: 'REAL', method: 'LayerNorm' },
    'attn': { file: 'modules/ai/jarvis/src/jarvis/core/attention.py', line: 112, badge: 'REAL', method: 'MultiHeadAttention.forward()' },
    'res1': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 312, badge: 'REAL', method: 'Residual connection' },

    // Loop recorrente (B2-B5 x4)
    'loop': { file: 'modules/ai/jarvis/src/jarvis/core/recurrent.py', line: 67, badge: 'REAL', method: 'RecurrentBlock.forward()' },
    'ffn': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 356, badge: 'REAL', method: 'FFN' },

    // Saída
    'b67': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 421, badge: 'REAL', method: 'Output blocks' },
    'ln2': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 445, badge: 'REAL', method: 'LayerNorm final' },
    'lnfinal': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 467, badge: 'REAL', method: 'Final LayerNorm' },
    'head': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 489, badge: 'REAL', method: 'LMHead' },
    'logits': { file: 'modules/ai/jarvis/src/jarvis/core/model.py', line: 512, badge: 'REAL', method: 'logits projection' },

    // Memória KV
    'kv': { file: 'modules/ai/jarvis/src/jarvis/core/kv_cache.py', line: 78, badge: 'REAL', method: 'KVCache.append()' },

    // Anotações de auditoria (CONCEITUAL/DERIVADO)
    'halting': { file: 'scripts/halting-F133.py', line: 23, badge: 'CONCEITUAL', method: 'HaltingController' },
    'elastic': { file: 'scripts/elastic-F130.py', line: 31, badge: 'CONCEITUAL', method: 'ElasticDepth' },
    'position': { file: 'scripts/position-F134.py', line: 18, badge: 'CONCEITUAL', method: 'PositionEncoding seq≥4096' },

    // Métricas derivadas
    'val': { file: 'scripts/lab-facts.py', line: 156, badge: 'DERIVADO', method: 'compute_val()' },
    'ece': { file: 'scripts/lab-facts.py', line: 203, badge: 'DERIVADO', method: 'compute_ece()' },
    'tok_s': { file: 'scripts/lab-facts.py', line: 178, badge: 'DERIVADO', method: 'compute_throughput()' },
  };

  // Badge colors
  const BADGE_COLORS = {
    REAL: { bg: '#238636', text: '#ffffff', border: '#2ea043' },
    DERIVADO: { bg: '#8957e5', text: '#ffffff', border: '#a371f7' },
    CONCEITUAL: { bg: '#d29922', text: '#0d1117', border: '#e3b341' },
  };

  function getCodeInfo(part) {
    return CODE_MAP[part] || { file: 'desconhecido', line: 0, badge: 'CONCEITUAL', method: 'não mapeado' };
  }

  function createBadgeElement(badge) {
    const colors = BADGE_COLORS[badge] || BADGE_COLORS.CONCEITUAL;
    const span = document.createElement('span');
    span.style.cssText = `
      display: inline-block;
      padding: 2px 8px;
      border-radius: 3px;
      font-size: 11px;
      font-weight: 600;
      font-family: system-ui;
      background: ${colors.bg};
      color: ${colors.text};
      border: 1px solid ${colors.border};
      margin-left: 8px;
      vertical-align: middle;
    `;
    span.textContent = badge;
    return span;
  }

  function createDrilldownHTML(part, stage) {
    const info = getCodeInfo(part);
    const colors = BADGE_COLORS[info.badge] || BADGE_COLORS.CONCEITUAL;

    const lines = [
      `<div style="font-family: system-ui; line-height: 1.6;">`,
      `  <strong style="color: #e6edf3; font-size: 14px;">${part}</strong>`,
      `  ${createBadgeElement(info.badge).outerHTML}`,
      `  <div style="margin-top: 8px; color: #8b949e; font-size: 12px;">`,
      `    <strong>Método:</strong> ${info.method}<br>`,
      `    <strong>Arquivo:</strong> <code style="color: #79c0ff;">${info.file}</code>:${info.line}`,
      `  </div>`,
    ];

    // Adiciona detalhes específicos do stage se houver
    if (stage && stage.d) {
      lines.push(`  <div style="margin-top: 8px; color: #8b949e; font-size: 12px;">`);
      lines.push(`    <strong>Stage d_model:</strong> ${stage.d} | heads=8 | head_dim=${Math.round(stage.d/8)}`);
      if (stage.val !== null) {
        lines.push(`    <strong>Val loss:</strong> ${stage.val}`);
      } else {
        lines.push(`    <strong>Val loss:</strong> não medido`);
      }
      lines.push(`  </div>`);
    }

    lines.push(`</div>`);
    return lines.join('\n');
  }

  // API pública
  return {
    getCodeInfo: getCodeInfo,
    createDrilldownHTML: createDrilldownHTML,
    createBadgeElement: createBadgeElement,
    CODE_MAP: CODE_MAP,
    BADGE_COLORS: BADGE_COLORS,
  };
})();

// Exporta para uso global (window.LabDrilldown) quando incluído inline
if (typeof window !== 'undefined') {
  window.LabDrilldown = LabDrilldown;
}