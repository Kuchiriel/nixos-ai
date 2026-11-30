/**
 * mechanisms.js — Mecanismos prontos nunca treinados (F133, F130, F134)
 * 
 * Baseado na auditoria f146: halting (ACT), elastic attention, posição seq≥4096
 * Integração: colar no index.html, chama window.LabMechanisms.init()
 */

(function () {
  'use strict';

  // ============================================================
  // F133: ACT Halting (Adaptive Computation Time)
  // ============================================================
  const HaltingController = {
    // Estado do halting
    ponderCost: 0.1,          // custo por step de ponderação
    maxSteps: 8,              // máximo steps de halting
    epsilon: 0.01,            // threshold de parada

    // Forward com halting
    forward: function (x, blockFn, maxSteps = this.maxSteps) {
      // x: [batch, seq, d_model]
      const batchSize = x.shape[0];
      const seqLen = x.shape[1];
      const dModel = x.shape[2];

      let h = x.clone();           // estado atual
      let haltingProbs = [];       // probabilidades de parada
      let remainders = [];         // restos de halting
      let nUpdates = [];           // número de updates por posição

      for (let step = 0; step < maxSteps; step++) {
        // 1. Aplica bloco transformer
        h = blockFn(h);  // [batch, seq, d_model]

        // 2. Calcula probabilidade de halting para cada posição
        // Sigmoide de uma projeção linear do estado oculto
        const haltLogits = this.haltProjection(h);  // [batch, seq, 1]
        const haltProb = this.sigmoid(haltLogits).squeeze(-1);  // [batch, seq]

        // 3. Acumula probabilidades
        const cumsum = haltingProbs.reduce((a, b) => a + b, torch.zerosLike(haltProb));
        const stillRunning = cumsum < (1 - this.epsilon);

        if (!stillRunning.any()) break;

        // 4. Atualiza contadores apenas para posições ainda rodando
        const p = haltProb * stillRunning.float();
        haltingProbs.push(p);
        nUpdates = nUpdates.map((n, i) => n + (stillRunning[i] ? 1 : 0));

        // 5. Para posições que pararam, guarda resto
        const justStopped = cumsum.add(p) >= (1 - this.epsilon) & cumsum < (1 - this.epsilon);
        if (justStopped.any()) {
          remainders.push((1 - this.epsilon) - cumsum[justStopped]);
        }
      }

      // Retorna estado final + metadados de halting
      return {
        hidden: h,
        haltingProbs: haltingProbs,
        remainders: remainders,
        nUpdates: nUpdates,
        ponderCost: this.ponderCost * nUpdates.mean().item()
      };
    },

    haltProjection: function (h) {
      // Projeção linear aprendida: [batch, seq, d_model] -> [batch, seq, 1]
      if (!this._haltProj) {
        this._haltProj = torch.nn.Linear(h.shape[-1], 1);
      }
      return this._haltProj(h);
    },

    sigmoid: function (x) {
      return 1 / (1 + torch.exp(-x));
    }
  };

  // ============================================================
  // F130: Elastic Attention (Depth/Width adaptativo)
  // ============================================================
  const ElasticAttention = {
    // Configuração
    minHeads: 2,
    maxHeads: 16,
    minDepth: 1,
    maxDepth: 8,

    // Seleciona heads ativos baseado em importância
    selectHeads: function (attnWeights, threshold = 0.05) {
      // attnWeights: [batch, heads, seq, seq]
      const headImportance = attnWeights.abs().mean([0, 2, 3]);  // [heads]
      const activeMask = headImportance > threshold;
      const activeIndices = torch.where(activeMask)[0];
      return activeIndices;
    },

    // Reduz profundidade dinamicamente
    selectDepth: function (blockOutputs, threshold = 0.01) {
      // blockOutputs: lista de [batch, seq, d_model] por bloco
      const changes = blockOutputs.slice(1).map((out, i) => 
        (out - blockOutputs[i]).abs().mean().item()
      );
      const significant = changes.map(c => c > threshold);
      const lastSignificant = significant.lastIndexOf(true);
      return lastSignificant >= 0 ? lastSignificant + 2 : 1; // +1 p/ 0-index, +1 p/ incluir o primeiro
    },

    // Forward elástico
    forward: function (x, blocks) {
      let h = x;
      const activeHeads = null; // será determinado no primeiro bloco
      let depth = blocks.length;

      for (let i = 0; i < blocks.length; i++) {
        h = blocks[i](h);
        
        // A cada N blocos, reavalia heads/profundidade
        if (i % 4 === 0 && i > 0) {
          if (activeHeads === null && h.shape[1] > 1) {
            // Estima importância dos heads
            // (requer acesso aos pesos de atenção do bloco)
          }
          
          // Verifica se pode parar cedo
          if (i >= this.minDepth) {
            const change = (h - this._prevH).abs().mean().item();
            if (change < threshold) {
              depth = i + 1;
              break;
            }
          }
        }
        this._prevH = h.clone();
      }

      return { hidden: h, depthUsed: depth, headsUsed: activeHeads };
    }
  };

  // ============================================================
  // F134: Position Encoding para seq ≥ 4096 (RoPE estendido)
  // ============================================================
  const ExtendedRoPE = {
    // Base frequency scaling para sequências longas
    baseFreq: 10000,
    scalingFactor: 1.0, // ajustado dinamicamente
    
    // Cache de frequências por tamanho de sequência
    freqCache: new Map(),

    // Gera frequências RoPE para seq_len
    getFrequencies: function (dim, seqLen, device) {
      const cacheKey = `${dim}_${seqLen}`;
      if (this.freqCache.has(cacheKey)) {
        return this.freqCache.get(cacheKey);
      }

      // theta_i = base^(-2i/dim)
      const indices = torch.arange(0, dim, 2, { device, dtype: torch.float32 });
      const theta = torch.pow(this.baseFreq, -indices / dim);

      // Para seq ≥ 4096, aplica scaling NTK-aware
      if (seqLen > 4096) {
        const scale = Math.log(seqLen / 4096) / Math.log(2) + 1;
        theta.div_(scale);
        this.scalingFactor = scale;
      }

      // pos = [0, 1, ..., seqLen-1]
      const pos = torch.arange(seqLen, { device, dtype: torch.float32 });
      
      // freqs = pos.unsqueeze(-1) @ theta.unsqueeze(0)
      const freqs = pos.unsqueeze(-1).mm(theta.unsqueeze(0));  // [seqLen, dim/2]
      
      // sin/cos
      const sin = torch.sin(freqs);
      const cos = torch.cos(freqs);

      const result = { sin, cos, scalingFactor: this.scalingFactor };
      this.freqCache.set(cacheKey, result);
      return result;
    },

    // Aplica RoPE a query/key
    // q, k: [batch, heads, seqLen, headDim] - tensor-like objects com .shape e indexação
    applyRoPE: function (q, k, seqLen) {
      const dim = q.shape[q.shape.length - 1];
      const { sin, cos } = this.getFrequencies(dim, seqLen, q.device);

      // Reshape para broadcast
      const sinExp = sin.unsqueeze(0).unsqueeze(0);  // [1, 1, seqLen, dim/2]
      const cosExp = cos.unsqueeze(0).unsqueeze(0);

      // Split q/k em pares (índices pares/ímpares)
      // JS/TS: usa slice/filter para índices pares/ímpares
      const halfDim = dim / 2;
      
      // Helper para extrair índices pares/ímpares
      const evenSlice = (t) => {
        const result = [];
        for (let i = 0; i < t.shape[-1]; i += 2) {
          result.push(t.select(-1, i));
        }
        return torch.stack(result, -1);
      };
      const oddSlice = (t) => {
        const result = [];
        for (let i = 1; i < t.shape[-1]; i += 2) {
          result.push(t.select(-1, i));
        }
        return torch.stack(result, -1);
      };

      const q1 = evenSlice(q);
      const q2 = oddSlice(q);
      const k1 = evenSlice(k);
      const k2 = oddSlice(k);

      // Rotate: q_rot = q1 * cos - q2 * sin
      const qRot = torch.cat([q1 * cosExp - q2 * sinExp, q1 * sinExp + q2 * cosExp], -1);
      const kRot = torch.cat([k1 * cosExp - k2 * sinExp, k1 * sinExp + k2 * cosExp], -1);

      return { q: qRot, k: kRot };
    }
  };

  // ============================================================
  // Integração com Lab 3D (visualização)
  // ============================================================
  function createMechanismVisualization(mechanismName, stageData) {
    const visualizations = {
      halting: {
        name: 'ACT Halting (F133)',
        description: 'Profundidade adaptativa por token',
        visual: 'Anel de progresso ao redor de cada peça do loop recorrente',
        color: '#f0883e',
        data: stageData.halting || { steps: 'N/A', cost: 'N/A' }
      },
      elastic: {
        name: 'Elastic Attention (F130)',
        description: 'Heads/profundidade dinâmicos',
        visual: 'Barras de intensidade nas cabeças de atenção (azul=inativo, verde=ativo)',
        color: '#79c0ff',
        data: stageData.elastic || { heads: 'N/A', depth: 'N/A' }
      },
      position: {
        name: 'Extended RoPE seq≥4096 (F134)',
        description: 'RoPE com scaling NTK-aware',
        visual: 'Espectro de frequência na base da máquina (KV cache)',
        color: '#d29922',
        data: stageData.position || { scaling: 'N/A', maxSeq: 'N/A' }
      }
    };

    return visualizations[mechanismName] || { name: mechanismName, data: {} };
  }

  // API global
  window.LabMechanisms = {
    HaltingController: HaltingController,
    ElasticAttention: ElasticAttention,
    ExtendedRoPE: ExtendedRoPE,
    createVisualization: createMechanismVisualization,
    init: function () {
      console.log('[LabMechanisms] Módulos F133/F130/F134 carregados');
      // Adiciona botões de toggle no painel se houver UI
      if (document.getElementById('lab3dMechanismsPanel')) {
        this.buildPanel();
      }
    },
    buildPanel: function () {
      const panel = document.getElementById('lab3dMechanismsPanel');
      if (!panel) return;

      const mechanisms = ['halting', 'elastic', 'position'];
      mechanisms.forEach((m, i) => {
        const vis = createMechanismVisualization(m);
        const btn = document.createElement('button');
        btn.textContent = vis.name;
        btn.style.cssText = `
          padding: 8px 12px; margin: 4px; border: none;
          border-radius: 4px; background: ${vis.color}; color: #0d1117;
          font-weight: 600; cursor: pointer;
        `;
        btn.onclick = () => toggleMechanism(m);
        panel.appendChild(btn);
      });
    }
  };

  function toggleMechanism(name) {
    console.log(`[LabMechanisms] Toggle ${name}`);
    // Integração futura: mostra/oculta visualização na cena 3D
  }
})();