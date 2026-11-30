/**
 * timelapse.js — Timelapse com mudança real de blocos/heads para Lab 3D.
 *
 * Objetivo: animar a evolução da arquitetura (d_model, heads, layers)
 * ao longo dos marcos reais (data.json), mostrando mudanças reais
 * de geometria (não só escala de d_model).
 *
 * Integração: colar no index.html antes do lab3d.js ou avaliar via eval().
 */

const LabTimelapse = (function () {
  'use strict';

  // Configuração de interpolação suave
  const INTERPOLATION_DURATION = 1200; // ms
  const EASING = 'cubic-bezier(0.4, 0, 0.2, 1)';

  // Cache de geometrias por marco
  const geometryCache = new Map();

  // Gera geometria da máquina para um marco específico
  function buildStageGeometry(stage, scale) {
    const d = stage.d;
    const heads = stage.heads || 8;
    const layers = stage.layers || 4; // blocos B0-B7 = 8 blocos, mas loop recorrente = 4 iterações

    // Calcula dimensões baseadas na arquitetura real
    const headDim = Math.round(d / heads);
    const ffnMult = stage.ffn_mult || 4;
    const ffnSize = d * ffnMult;

    return {
      // Entrada (token -> embed -> pos)
      token: { count: 1, width: 0.3, height: 0.7 * scale, depth: 0.3 },
      embed: { count: heads, width: 1.1, height: 0.26 * scale, depth: 0.24, spacing: 0.32 },
      pos: { count: 4, width: 0.85, height: 0.24 * scale, depth: 0.22, spacing: 0.3 },

      // Blocos de atenção
      blocks: {
        b0: { x: -3.7, width: 1.3, height: 1.7 * scale, depth: 1.5 },
        b1: { x: -2.1, width: 1.3, height: 1.7 * scale, depth: 1.5, beta: 0.05 },
        loop: { x: 0.4, width: 2.9, height: 1.9 * scale, depth: 1.9, copies: 4 },
        b67: { x: 2.8, width: 1.6, height: 1.7 * scale, depth: 1.5 },
        lnfinal: { x: 4.3, width: 0.85, height: 1.5 * scale, depth: 1.2 },
      },

      // Head
      head: { x: 5.6, width: 1.0, height: 1.5 * scale, depth: 1.2 },

      // Logits
      logits: { count: 8, x: 7.2, baseWidth: 0.16, maxHeight: 0.9 },

      // KV Cache
      kv: { count: 4, x: 1.0, width: 3.0, height: 0.16, depth: 0.32, spacing: 0.08, z: 3.35 },

      // Metadados computados
      meta: {
        d_model: d,
        heads: heads,
        head_dim: Math.round(d / heads),
        layers: layers,
        ffn_size: ffnSize,
        params: stage.params || Math.round(d * d * 12 * 1e-6), // estimativa
      },
    };
  }

  // Interpola entre dois estágios
  function interpolateStages(stageA, stageB, t) {
    const geomA = buildStageGeometry(stageA, 1);
    const geomB = buildStageGeometry(stageB, 1);

    // Interpola propriedades numéricas
    const result = {};
    for (const key of ['meta']) {
      result[key] = {};
      for (const prop of Object.keys(geomA[key])) {
        const a = geomA[key][prop];
        const b = geomB[key][prop];
        if (typeof a === 'number' && typeof b === 'number') {
          result[key][prop] = a + (b - a) * t;
        } else {
          result[key][prop] = t < 0.5 ? a : b;
        }
      }
    }

    return result;
  }

  // Anima transição entre estágios
  function animateTransition(fromStage, toStage, onFrame, duration = INTERPOLATION_DURATION) {
    const startTime = performance.now();

    function frame(now) {
      const elapsed = now - startTime;
      const t = Math.min(1, elapsed / duration);
      // Easing cubic-bezier(0.4, 0, 0.2, 1)
      const eased = t * t * t * (t * (t * 6 - 15) + 10);

      const interp = interpolateStages(fromStage, toStage, eased);
      onFrame(interp, t);

      if (t < 1) {
        requestAnimationFrame(frame);
      }
    }

    requestAnimationFrame(frame);
  }

  // Gera keyframes para CSS animation (exportável)
  function generateKeyframes(stages) {
    const keyframes = [];
    for (let i = 0; i < stages.length; i++) {
      const s = stages[i];
      const pct = (i / (stages.length - 1)) * 100;
      keyframes.push({
        percent: pct,
        d_model: s.d,
        heads: s.heads || 8,
        layers: s.layers || 4,
        params: s.params,
        date: s.date,
        label: s.label,
      });
    }
    return keyframes;
  }

  return {
    buildStageGeometry: buildStageGeometry,
    interpolateStages: interpolateStages,
    animateTransition: animateTransition,
    generateKeyframes: generateKeyframes,
    INTERPOLATION_DURATION: INTERPOLATION_DURATION,
  };
})();

if (typeof window !== 'undefined') {
  window.LabTimelapse = LabTimelapse;
}