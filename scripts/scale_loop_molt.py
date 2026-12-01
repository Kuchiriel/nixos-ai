#!/usr/bin/env python3
"""scale-loop-molt — variante MoLT-KV do ScaleLM (arXiv 2611.34923).

POR QUE UM ARQUIVO NOVO (e nao uma variante em scale-loop-ab.py):
  (a) scale-loop-ab.py e' o TREINADOR de todo mundo (F79..F210, d1216). Mexer
      nele durante um pre-registro e' risco para quem esta' treinando agora;
  (b) a MoLT-KV precisa de uma MASCARA DE PREFIXO ESTRITO (j < t) que o Attn
      atual NAO tem: o parametro `mask` existe na assinatura mas NUNCA e'
      usado (medido 01/12: grep mask -> so a linha da assinatura e a da
      mascara causal). Implementar isso exige tocar o Attn.

O QUE E' MoLT-KV (do paper, lido no texto integro, linhas 342-343 e 410-422):
  - cada loop REINICIA DAS EMBEDDINGS (nao acumula o residual do loop anterior);
  - o loop atual le a KV-MEMORIA do loop anterior em posicoes ESTRITAMENTE
    ANTERIORES (j < t) + a KV local do proprio loop na posicao corrente;
  - isso elimina a dependencia cross-loop de MESMA posicao (o token nao depende
    mais da sua propria saida do loop anterior);
  - LOOP FORCING: supervisiona next-token prediction em TODO loop, a partir do
    token inicial, treinando cada loop em PARALELO a partir da KV-memoria do
    loop precedente (nao de prefixos decodificados sequencialmente).

PARAMETROS: a variante REUTILIZA os mesmos pesos do ScaleLM (nenhum parametro
novo): o projector de memoria KV usa o proprio W_k/W_v do bloco, aplicado ao
hidden do loop anterior. Entao o orcamento de parametros e' IDENTICO ao
controle ngpt_only (cumpre o pre-registro: "orcamento de parametros pareado
(+-1%)").

ABSTRACAO (para nao duplicar o ScaleLM inteiro): este arquivo carrega o
scale-loop-ab.py por runpy e SUBCLASSA o que precisa:
  - MoltAttn: Attn + mascara de prefixo estrito (memoria do loop anterior);
  - MoltScaleLM: ScaleLM + forward que faz embedding-restart, passa a KV
    memoria entre loops e devolve as saidas de todos os loops (loop forcing).

O smoke mede: (1) a variante roda; (2) o numero de parametros e' igual ao
controle; (3) a memoria cross-loop so usa j<t (teste de mascara que FALHA se
a posicao corrente vazar); (4) o loop forcing produz uma saida por loop.
"""
from __future__ import annotations

import math
import runpy

import torch
import torch.nn.functional as F
from torch import nn

SCALE_AB = "/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py"


def _load():
    return runpy.run_path(SCALE_AB)


class MoltAttn(nn.Module):
    """Attn do ScaleLM + leitura de KV-MEMORIA do loop anterior em j<t.

    Diferenca essencial para o ngpt_only: em vez de a mascara causal padrao
    (que deixa o token corrente ver o proprio KV local E o cache inteiro),
    aqui a memoria do loop anterior entra com mascara ESTRITA de prefixo:
    a coluna j da memoria so e' visivel para as queries i > j.
    """

    def __init__(self, attn: nn.Module, scale_in: bool = False):
        super().__init__()
        self.inner = attn
        self.scale_in = scale_in

    def forward(self, x, mem_kv=None, causal=False):
        """mem_kv = (K,V) do loop ANTERIOR (mesmo comprimento de sequencia).

        O K/V local deste loop e calculado como no Attn original; o K/V da
        memoria e concatenado e a mascara de prefixo estrito e aplicada:
            scores[i, j_mem] permitido  <=>  j_mem < i
        (o token corrente nao ve a sua propria posicao na memoria).
        """
        a = self.inner
        b, t, d = x.shape
        call = isinstance(a.q, nn.Module)
        q = (a.q(x) if call else x @ a.q).view(b, t, a.h, a.dh).transpose(1, 2)
        k = (x @ a.k).view(b, t, a.h, a.dh).transpose(1, 2)
        v = (a.v(x) if call else x @ a.v).view(b, t, a.h, a.dh).transpose(1, 2)

        scale = math.sqrt(a.dh * a.h)
        if mem_kv is not None:
            mk, mv = mem_kv
            k_all = torch.cat([mk, k], dim=2)
            v_all = torch.cat([mv, v], dim=2)
            mem_len = mk.shape[2]
            scores = q @ k_all.transpose(-2, -1) / scale
            qi = torch.arange(t, device=x.device).view(t, 1)
            mj = torch.arange(mem_len, device=x.device).view(1, mem_len)
            # ESTRITO: so j < i (a coluna da memoria nao inclui a posicao i)
            mem_ok = mj < qi
            # KV local: causal normal (posicao i ve si mesmo e o passado)
            li = torch.arange(t, device=x.device).view(t, 1)
            lj = torch.arange(t, device=x.device).view(1, t)
            local_ok = lj <= li
            ok = torch.cat([mem_ok.expand(t, mem_len),
                            local_ok.expand(t, t)], dim=1)
            scores = scores.masked_fill(
                ~ok.view(1, 1, t, mem_len + t), float("-inf"))
        else:
            v_all = v
            scores = q @ k.transpose(-2, -1) / scale
            if causal:
                ones = torch.ones((t, k.shape[2]), dtype=torch.bool,
                                  device=x.device)
                m = torch.tril(ones, diagonal=0).unsqueeze(0).unsqueeze(0)
                scores = scores.masked_fill(~m, float("-inf"))
        att = torch.softmax(scores, -1)
        out = (att @ v_all).transpose(1, 2).contiguous().view(b, t, d) @ a.o
        if self.scale_in:
            y = F.normalize(x + a.alpha * out, dim=-1)
        else:
            y = x + out
        # a memoria do proximo loop e o K/V LOCAL deste loop (do hidden
        # calculado aqui), que e' o que o paper chama de "memory KV projected
        # from the preceding loop's outputs".
        return y, (k.detach(), v.detach())


class MoltScaleLM(nn.Module):
    """ScaleLM ngpt_only com o paragrafo MoLT-KV + loop forcing.

    - embedding restart: cada loop comeca de tok(x)+pos(x), do zero;
    - memoria cross-loop: o K/V local do loop l-1 entra no loop l pela
      mascara de prefixo estrito (j < t);
    - loop forcing: devolve a saida de TODOS os loops (o loss pode ser a
      media sobre os loops) e permite treino paralelo.

    NOTA DE FIDELIDADE AO BLOCO ORIGINAL: o Block do ScaleLM faz
        ln  = self.ln(x);  x = attn(ln);  x = x + ff(self.ln(x))
    ou seja, o FF recebe o LN do hidden POS-atencao. Aqui o mesmo.
    """

    N_LOOPS = 4

    def __init__(self, vocab, d, variant="molt_kv"):
        super().__init__()
        mod = _load()
        base = mod["ScaleLM"](vocab, d, "ngpt_only")
        self.d, self.variant = d, variant
        self.tok = base.tok
        self.pos = base.pos
        self.blocks = base.blocks
        self.ln = base.ln
        self.head = base.head
        self.scale_in = base.scale_in
        # projetao de memoria: usa o proprio W_k/W_v do bloco (0 params novos)
        self.molt_attn = nn.ModuleDict({
            "2": MoltAttn(self.blocks[2].att, self.scale_in)})

    def _loop_block(self, blk, h, mem, causal):
        """Um passo do bloco recorrente com a MoLA (memoria de prefixo)."""
        ln = blk.ln(h)
        y, local_kv = self.molt_attn["2"](ln, mem_kv=mem, causal=causal)
        f = blk.ff(blk.ln(y))
        if blk.scale_in:
            out = F.normalize(y + blk.beta * f, dim=-1)
        else:
            out = y + f
        return out, local_kv

    @staticmethod
    def _project_mem(blk, h_out):
        """Projeta o hidden de SAIDA do loop na KV de memoria.

        Usa o proprio W_k/W_v do bloco (0 parametros novos) e o mesmo padrao
        de shape do Attn: (b, h, t, dh).

        POR QUE PROJETAR A SAIDA E NAO A ENTRADA (medido 01/12): se a memoria
        fosse projetada da ENTRADA do loop, o loop 1 receberia o mesmo K/V do
        loop 0 (a entrada e' sempre a mesma embedding, por causa do restart)
        e os loops 1..3 sairiam IDENTICOS (delta 0) — o reuso nao existiria.
        O paper: "memory KV projected from the preceding loop's OUTPUTS".

        POR QUE PASSAR PELO LN (medido 01/12, e' o achado que muda o
        resultado): o K/V LOCAL e' calculado de blk.ln(h_in) (norma ~11,3 por
        token no d=128), enquanto o h_out de saida esta NORMALIZADO (norma
        1,0 por token, por causa do scale_in/nGPT). Projetando direto do
        h_out, a memoria fica com 11,3x MENOS norma (fator 0,0883 medido) e
        os scores da memoria entram no softmax com 9,2% da energia do local:
        o reuso vira MARGINAL, e a variante nao testaria o mecanismo, so o
       |Bi| de um detalhe de escala. Aplicando o MESMO LayerNorm do bloco
        (blk.ln) na saida, a memoria fica na mesma escala do local (fator
        0,9982 medido, ratio de scores 1,042).
        """
        a = blk.att
        b, t, d = h_out.shape
        src = blk.ln(h_out)
        k = (src @ a.k).view(b, t, a.h, a.dh).transpose(1, 2)
        v = (src @ a.v).view(b, t, a.h, a.dh).transpose(1, 2)
        return (k.detach(), v.detach())

    def forward(self, x, causal=False, return_all_loops=False):
        t = x.shape[1]
        emb = self.tok(x) + self.pos(torch.arange(t, device=x.device))
        h = emb
        for i, blk in enumerate(self.blocks):
            if i == 2:
                mem = None
                loop_outs = []
                for _l in range(self.N_LOOPS):
                    # EMBEDDING RESTART: o loop NAO herda o residual anterior.
                    # A ENTRADA e' sempre a embedding; o que muda entre loops e'
                    # a MEMORIA KV, vinda da SAIDA do loop anterior.
                    h_in = emb
                    if self.scale_in:
                        h_in = F.normalize(h_in, dim=-1)
                    h, _local_kv = self._loop_block(blk, h_in, mem, causal)
                    mem = self._project_mem(blk, h)
                    loop_outs.append(self.head(self.ln(h)))
                return loop_outs if return_all_loops else loop_outs[-1]
            h = blk(h, causal=causal)
        return self.head(self.ln(h))


def build(vocab, d, variant="molt_kv"):
    return MoltScaleLM(vocab, d, variant)
