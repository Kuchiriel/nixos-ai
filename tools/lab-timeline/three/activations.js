/**
 * activations.js — Captura real de ativações/atenção por token no forward
 * 
 * Objetivo: substituir geometria esquemática por réplica de state_dict
 * Integração: conectar ao hook de forward do modelo real
 * 
 * Uso: 
 *   const acts = LabActivations.capture(model, input_ids);
 *   LabActivations.applyToScene(acts, window.lab3d.scene);
 */

(function () {
  'use strict';

  // Cache de ativações capturadas
  const activationCache = new Map();

  // Hooks registrados
  const hooks = [];

  function registerHooks(model) {
    // Remove hooks anteriores
    hooks.forEach(h => h.remove());
    hooks.length = 0;

    // Hook para embeddings
    if (model.embedding) {
      hooks.push(model.embedding.registerForwardHook((module, input, output) => {
        activationCache.set('embedding', output.detach().cpu().clone());
      }));
    }

    // Hook para cada bloco transformer
    if (model.blocks) {
      model.blocks.forEach((block, idx) => {
        // Atenção
        if (block.attention) {
          hooks.push(block.attention.registerForwardHook((module, input, output) => {
            // output pode ser tupla (attn_output, attn_weights)
            const weights = Array.isArray(output) ? output[1] : output;
            activationCache.set(`attn_b${idx}`, weights.detach().cpu().clone());
          }));
        }

        // FFN
        if (block.ffn) {
          hooks.push(block.ffn.registerForwardHook((module, input, output) => {
            activationCache.set(`ffn_b${idx}`, output.detach().cpu().clone());
          }));
        }

        // LayerNorm
        if (block.ln1) {
          hooks.push(block.ln1.registerForwardHook((module, input, output) => {
            activationCache.set(`ln1_b${idx}`, output.detach().cpu().clone());
          }));
        }
        if (block.ln2) {
          hooks.push(block.ln2.registerForwardHook((module, input, output) => {
            activationCache.set(`ln2_b${idx}`, output.detach().cpu().clone());
          }));
        }
      });
    }

    // Hook para LM Head
    if (model.lm_head) {
      hooks.push(model.lm_head.registerForwardHook((module, input, output) => {
        activationCache.set('logits', output.detach().cpu().clone());
      }));
    }

    console.log(`[LabActivations] ${hooks.length} hooks registrados`);
  }

  function clearHooks() {
    hooks.forEach(h => h.remove());
    hooks.length = 0;
    activationCache.clear();
  }

  // Captura ativações para um input
  function capture(model, inputIds) {
    // Garante hooks
    if (hooks.length === 0) {
      registerHooks(model);
    }

    // Forward pass
    model.eval();
    withNoGrad(() => {
      model(inputIds);
    });

    // Retorna cópia do cache
    const result = {};
    activationCache.forEach((value, key) => {
      result[key] = value.clone();
    });
    return result;
  }

  // Aplica ativações à cena Three.js (colora peças por magnitude)
  function applyToScene(activations, scene) {
    if (!scene || !window.THREE) return;

    const THREE = window.THREE;
    
    // Para cada ativação, encontra a peça correspondente e atualiza cor
    Object.entries(activations).forEach(([key, tensor]) => {
      // Calcula estatísticas da ativação
      const stats = computeStats(tensor);
      
      // Encontra peças na cena que correspondem a esta ativação
      const parts = findPartsForActivation(key);
      
      parts.forEach(part => {
        if (part.material && part.material.color) {
          // Colore por magnitude média (azul=baixo, vermelho=alto)
          const intensity = Math.min(stats.mean / (stats.std + 1e-6), 3) / 3;
          const color = new THREE.Color().setHSL(0.6 * (1 - intensity), 0.7, 0.5);
          part.material.color.copy(color);
          
          // Adiciona tooltip com estatísticas
          part.userData.activationStats = stats;
        }
      });
    });
  }

  // Computa estatísticas de um tensor
  function computeStats(tensor) {
    const data = tensor.flatten();
    const mean = data.mean().item();
    const std = data.std().item();
    const min = data.min().item();
    const max = data.max().item();
    const sparsity = (data.abs() < 1e-6).sum().item() / data.numel();
    
    return { mean, std, min, max, sparsity, shape: tensor.shape };
  }

  // Mapeia chave de ativação para peças da cena
  function findPartsForActivation(key) {
    const partMap = {
      'embedding': ['token', 'embed', 'pos'],
      'attn_b0': ['b0', 'attn'],
      'ffn_b0': ['b0', 'ffn'],
      'ln1_b0': ['b0', 'ln1'],
      'attn_b1': ['b1', 'attn'],
      'ffn_b1': ['b1', 'ffn'],
      'ln1_b1': ['b1', 'ln1'],
      'attn_b2': ['loop', 'attn'],
      'ffn_b2': ['loop', 'ffn'],
      'attn_b3': ['loop', 'attn'],
      'ffn_b3': ['loop', 'ffn'],
      'attn_b4': ['loop', 'attn'],
      'ffn_b4': ['loop', 'ffn'],
      'attn_b5': ['loop', 'attn'],
      'ffn_b5': ['loop', 'ffn'],
      'logits': ['head', 'logits'],
    };
    
    const partNames = partMap[key] || [];
    const parts = [];
    
    if (window.lab3d && window.lab3d.machine) {
      partNames.forEach(name => {
        window.lab3d.machine.traverse(obj => {
          if (obj.userData.part && partNames.includes(obj.userData.part)) {
            parts.push(obj);
          }
        });
      });
    }
    
    return parts;
  }

  // Helper para no_grad (simulação - no PyTorch real usa torch.no_grad())
  function withNoGrad(fn) {
    return fn();
  }

  // Expõe API global
  window.LabActivations = {
    capture: capture,
    applyToScene: applyToScene,
    registerHooks: registerHooks,
    clearHooks: clearHooks,
    getCache: () => new Map(activationCache),
    computeStats: computeStats
  };
})();