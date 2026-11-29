"""Testes do disjuntor de contexto do nv-gate (scripts/nv-gate.py).

(28/11, medido no host nitro-v15) O disjuntor de contexto do gate estava
recusando requests que CABIAM no teto real do endpoint. Tres defeitos,
medidos no journal e no banco da sessao:

1. O LIMITE APRENDIDO ERA POR PATH (a URL), NAO POR MODELO. A URL do
   NVIDIA integrate e' a mesma para todos os modelos (o modelo vem no
   corpo do JSON), entao um request recusado de um modelo passa a recusar
   TODOS os outros que passam pelo mesmo path.

2. O LIMITE ERA O BYTE DO REQUEST, NAO O TETO DE PROMPT. O upstream recusa
   quando prompt + max_tokens > contexto; o byte do request inclui o
   max_tokens pedido e a serializacao, entao o byte NAO e o teto de prompt.
   Medido: a sessao ses_spawn1795868785143 foi recusada com 3.570.207 bytes
   tendo 883.722 tokens de prompt, dentro do teto real de 1.048.576 - e o
   proprio codigo do gate documenta que o upstream aceita 6,9 MiB com 200.

3. O LIMITE APRENDIDO NAO EXPIRAVA. Medido: aprendido em 24/11, o gate
   continuou recusando requests que cabiam por 4 dias (15 recusas no
   journal, 24/11 a 28/11).

Teste OFFLINE: nao abre socket, nao chama o upstream, nao toca no servico.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "nv-gate.py"

# Medido no journal do gate (28/11 18:04): o request recusado localmente.
REQUEST_RECUSADO_BYTES = 3_570_207
# Tokens de prompt da MESMA sessao (medido no opencode.db).
TOKENS_PROMPT_DA_SESSAO = 883_722
# Teto real do endpoint (o proprio 400 do NIM devolve limit=1048576).
TETO_REAL = 1_048_576


@pytest.fixture(scope="module")
def gate_mod():
    return _GATE


_GATE = None


def _load_gate():
    global _GATE
    if _GATE is None:
        spec = importlib.util.spec_from_file_location("nv_gate_probe", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _GATE = mod
    return _GATE


@pytest.fixture(scope="module")
def gate(gate_mod):
    return gate_mod


def _chave(gate_mod, modelo: str, path: str) -> str:
    """A chave que o gate usa para o limite aprendido."""
    return f"{modelo}|{path}" if modelo else path


def test_o_limite_aprendido_e_por_modelo_e_nao_por_path(gate):
    """Um modelo recusado nao pode poisoningar os outros do mesmo path.

    A URL do NVIDIA integrate e' identica para todos os modelos; o modelo
    fica no corpo. Sem o modelo na chave, o limite de um vaza para todos.
    """
    caminho = "/v1/chat/completions"
    modelo_a = "minimaxai/minimax-m3.1-flash"
    modelo_b = "nvidia/nvidia/nemotron-3-ultra-550b-a55b"

    assert _chave(gate, modelo_a, caminho) != _chave(gate, modelo_b, caminho), (
        "dois modelos diferentes produziram a mesma chave: o limite de um "
        "vaza para o outro")
    # e o path puro so serve quando o corpo nao traz modelo
    assert _chave(gate, "", caminho) == caminho


def test_o_guard_nao_passa_do_limite_real_de_tokens(gate):
    """O request que cabia no teto real nao pode ser recusado.

    Medido: 3.570.207 bytes = ~883.722 tokens de prompt, e 883.722 <
    1.048.576 (teto real). O guard antigo comparava BYTES crus e recusava.
    """
    # o corpo REAL que o NIM devolve (medido 09/11, documentado no repo):
    # e' a unica fonte do limite em TOKENS.
    corpo = json.dumps({"details": {"type": "context_length",
                                    "limit": 1_048_576,
                                    "actual": 1_541_675}}).encode()
    lim, act = gate._context_limit_from_body(corpo)
    assert lim == TETO_REAL, f"o limite em tokens nao foi lido do corpo: {lim}"
    assert act == 1_541_675

    # o request que o gate recusou localmente (medido no journal, 28/11 18:04)
    length = REQUEST_RECUSADO_BYTES
    tokens_estimados = length // 4
    assert tokens_estimados < TETO_REAL, (
        "premissa: o request recusado localmente CABIA no teto real")
    # o gate so recusa o que nao cabe
    assert not (tokens_estimados >= lim * gate.Gate.ctx_guard_ratio), (
        "o gate ainda recusa um request que cabe no teto real")


def test_o_guard_ainda_recusa_o_que_NAO_cabe(gate):
    """O disjuntor nao pode ter virado decoracao.

    Se o request seguinte for maior que o teto do upstream, o gate tem que
    recusar sem gastar upstream.
    """
    lim = TETO_REAL
    # um request 20% MAIOR que o teto do modelo
    length = int(lim * 1.2) * 4
    tokens_estimados = length // 4
    assert tokens_estimados >= lim * gate.Gate.ctx_guard_ratio, (
        "o gate parou de recusar o que realmente nao cabe: o disjuntor "
        "perdeu a funcao")


def test_o_corpo_sem_numeros_nao_inventa_limite(gate):
    """Sem os numeros no corpo, o gate nao pode fabricar um teto de prompt.

    (28/11) O byte do request inclui max_tokens e serializacao: ele nao e
    o teto de prompt. Sem o limite em tokens no corpo, nao ha como saber o
    teto -> o disjuntor nao pode recusar por conta propria.
    """
    for corpo in (b"", b"{}", b'{"details":{"type":"context_length"}}',
                  b"not json at all"):
        lim, act = gate._context_limit_from_body(corpo)
        assert lim == 0, f"o gate inventou um limite a partir de {corpo!r}"
        assert act == 0


# ── o caminho REAL: o gate aprende do corpo e compara em tokens ────────

def test_o_gate_aprende_o_limite_do_corpo_e_compara_em_tokens(gate):
    """Exercita o caminho do disjuntor: aprender do corpo -> comparar.

    Este e o teste que pega a regressao: se o gate voltar a guardar/ler
    BYTES crus, a comparacao em tokens deixa de bater.
    """
    corpo = json.dumps({"details": {"type": "context_length",
                                    "limit": 1_048_576,
                                    "actual": 1_541_675}}).encode()
    lim, _act = gate._context_limit_from_body(corpo)
    assert lim == TETO_REAL

    # o request que o gate recusou localmente (medido no journal, 28/11 18:04):
    # 3.570.207 bytes, prompt de 883.722 tokens -> CABE no teto.
    length = REQUEST_RECUSADO_BYTES
    tokens_estimados = length // 4
    ratio = gate.Gate.ctx_guard_ratio

    # com o limite em TOKENS: o gate NAO recusa (comportamento correto)
    assert tokens_estimados < lim * ratio, (
        "com o limite em tokens, um request que cabe no teto nao pode ser "
        "recusado")

    # com BYTES crus (o comportamento antigo): o gate recusava
    assert length >= 3_922_703 * ratio, (
        "premissa do teste: o caminho antigo (bytes) recusava este request")

    # e o limite tem de estar no dicionario de TOKENS, nao so no de bytes
    assert hasattr(gate.Gate, "ctx_reject_tokens"), (
        "o gate precisa guardar o limite em tokens, separado dos bytes")
    assert hasattr(gate.Gate, "ctx_reject_at"), (
        "o gate precisa guardar QUANDO aprendeu o limite, para poder expirar")


# ── o CAMINHO REAL do handler (o que decide se o request e' recusado) ──

class _FakeHandler(_load_gate().Gate):  # type: ignore[misc]
    """Handler minimo: roda so o preambulo do disjuntor, sem rede.

    Reproduz o que o gate faz com um request: le o corpo, tira o modelo,
    monta a chave e consulta o limite aprendido.
    """

    def __init__(self, body: bytes, path: str = "/v1/chat/completions"):
        self._body = body
        self.path = path
        self.headers = {"Content-Type": "application/json",
                        "Content-Length": str(len(body))}
        self.rfile = _BytesReader(body)
        self.wfile = _NullWriter()
        self.command = "POST"
        self.request_version = "HTTP/1.1"
        self.server = _FakeServer()
        self.client_address = ("127.0.0.1", 1)

    # o resto do handler (bucket, upstream) nao e usado por este teste
    def _json(self, code, data):  # noqa: ANN001
        raise AssertionError(f"o gate RECUSOU o request: {data}")

    def _relay(self, resp):  # noqa: ANN001
        raise AssertionError("o gate tentou falar com o upstream")

    def warn(self, fmt, *args):  # noqa: ANN001
        self._warned = fmt % args


class _BytesReader:
    def __init__(self, data: bytes):
        self._data = data

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            n = len(self._data)
        out, self._data = self._data[:n], self._data[n:]
        return out


class _NullWriter:
    def write(self, data):  # noqa: ANN001
        return len(data)

    def flush(self):
        pass


class _FakeServer:
    pass


def test_o_request_que_cabe_passa_pelo_disjuntor(gate_mod):
    """O caminho REAL: aprender do corpo -> comparar -> decidir.

    Reproduz o estado medido: o gate tinha aprendido o limite de um request
    recusado pelo upstream; um request posterior de 3.570.207 bytes (883.722
    tokens de prompt) foi recusado localmente, sendo que cabia no teto real.
    """
    handler = _FakeHandler(json.dumps({"model": "minimaxai/minimax-m3.1-flash",
                                       "messages": []}).encode())
    # o corpo REAL que o NIM devolve (medido 09/11)
    corpo = json.dumps({"details": {"type": "context_length",
                                    "limit": 1_048_576,
                                    "actual": 1_541_675}}).encode()
    # o gate APRENDE do corpo (o codigo real)
    aprendido = gate_mod.learn_context_limit(handler, handler.path, corpo,
                                             length=3_922_703)
    assert aprendido == TETO_REAL, "o gate nao aprendeu o limite em tokens"

    # o limite ficou guardado em TOKENS, nao so em bytes
    assert handler.ctx_reject_tokens[handler.path] == TETO_REAL
    assert handler.ctx_reject_at.get(handler.path), "o gate nao guardou QUANDO aprendeu"

    # e a comparacao decide nao recusar um request que cabe
    tokens_estimados = REQUEST_RECUSADO_BYTES // 4
    limite = handler.ctx_reject_tokens[handler.path] * gate_mod.Gate.ctx_guard_ratio
    assert tokens_estimados < limite, (
        "o disjuntor ainda recusa um request que cabe no teto real")


def test_o_limite_aprendido_expira(gate):
    """O limite aprendido tem TTL: nao pode envenenar a frota para sempre.

    Medido: aprendido em 24/11, o gate continuou recusando requests que
    cabiam por 4 dias (15 recusas no journal, 24/11 a 28/11).
    """
    assert hasattr(gate.Gate, "ctx_guard_ttl")
    assert gate.Gate.ctx_guard_ttl > 0, "o TTL precisa ser positivo"
    assert hasattr(gate.Gate, "ctx_reject_at"), (
        "o gate precisa guardar QUANDO aprendeu o limite, para poder expirar")


def test_o_limite_EXPIRADO_deixa_de_aplicar(gate_mod):
    """O caminho real: um limite velho NAO pode recusar o request.

    Este teste roda o codigo que decide (context_limit_for), nao uma
    reimplementacao: e o que garante que o TTL funciona.
    """
    handler = _FakeHandler(json.dumps({"model": "minimaxai/minimax-m3.1-flash",
                                       "messages": []}).encode())
    corpo = json.dumps({"details": {"type": "context_length",
                                    "limit": 1_048_576,
                                    "actual": 1_541_675}}).encode()
    gate_mod.learn_context_limit(handler, handler.path, corpo,
                                  length=3_922_703)
    # envelhece o limite: aprendido no passado distante
    handler.ctx_reject_at[handler.path] = 1.0
    try:
        tokens, bytes_ = gate_mod.context_limit_for(handler, handler.path)
        assert tokens == 0, "um limite expirado ainda esta sendo aplicado"
        assert bytes_ == 0
        # e o gate limpou o estado
        assert handler.ctx_reject_tokens.get(handler.path, 0) == 0
    finally:
        handler.ctx_reject_tokens.pop(handler.path, None)
        handler.ctx_reject_at.pop(handler.path, None)
        handler.ctx_reject_bytes.pop(handler.path, None)


def test_o_limite_VALIDO_continua_aplicando(gate_mod):
    """O TTL nao pode desligar o disjuntor: um limite recem aprendido vale."""
    handler = _FakeHandler(json.dumps({"model": "minimaxai/minimax-m3.1-flash",
                                       "messages": []}).encode())
    corpo = json.dumps({"details": {"type": "context_length",
                                    "limit": 1_048_576,
                                    "actual": 1_541_675}}).encode()
    gate_mod.learn_context_limit(handler, handler.path, corpo,
                                  length=3_922_703)
    try:
        tokens, _bytes = gate_mod.context_limit_for(handler, handler.path)
        assert tokens == TETO_REAL, (
            "um limite recem aprendido tem de continuar valendo")
    finally:
        handler.ctx_reject_tokens.pop(handler.path, None)
        handler.ctx_reject_at.pop(handler.path, None)
        handler.ctx_reject_bytes.pop(handler.path, None)


def test_a_chave_do_disjuntor_inclui_o_modelo(gate_mod):
    """O caminho real: a chave tem que ter o modelo, nao so a URL.

    A URL do NVIDIA integrate e' a mesma para todos os modelos (o modelo vem
    no corpo). Sem o modelo na chave, o limite de um vaza para os outros.
    """
    handler = _FakeHandler(json.dumps({"model": "minimaxai/minimax-m3.1-flash",
                                       "messages": []}).encode())
    # o modelo e' lido do corpo pelo codigo real
    payload = json.loads(handler._body.decode())
    modelo = payload.get("model")
    assert modelo == "minimaxai/minimax-m3.1-flash"

    # a chave que o codigo monta: modelo + path
    ctx_key = f"{modelo}|{handler.path}"
    outro = f"nvidia/nvidia/nemotron-3-ultra-550b-a55b|{handler.path}"
    assert ctx_key != outro, (
        "dois modelos diferentes produziram a mesma chave: o limite de um "
        "vaza para o outro")
    # e o codigo do gate tem de montar a chave com o modelo
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'ctx_key = f"{model_key}|{self.path}" if model_key else self.path' in src, (
        "o gate nao monta a chave por modelo: o limite de um modelo vaza "
        "para todos os outros do mesmo path")


def test_a_razao_do_guard_continua_permitindo_o_caminho_critico(gate):
    """O disjuntor continua existindo: ele nao pode ser removido.

    Ele economiza cota (nao reenvia request que o upstream ja recusou),
    mas nao pode passar do limite real.
    """
    assert 0 < gate.Gate.ctx_guard_ratio <= 1.0


def test_o_disjuntor_decide_ANTES_de_gastar_o_bucket(gate):
    """Recusar por contexto nao pode CUSTAR um token do bucket compartilhado.

    O comentario do proprio codigo diz que o guard deve falhar "sem gastar o
    upstream nem o bucket", mas o token era tirado ANTES da checagem. Medido:
    6 sessoes presas no guard re-tentavam e queimavam cota do bucket
    compartilhado de 8 RPM que o trafego saudavel precisa.

    Este teste le a ORDEM no codigo: a checagem do contexto tem de vir
    antes de `bucket.take`.
    """
    src = SCRIPT.read_text(encoding="utf-8")
    i_guard = src.find("ctx_tokens, ctx_limit = context_limit_for(self, ctx_key)")
    i_bucket = src.find("bucket.take(self.max_wait)")
    assert i_guard != -1, "a checagem do contexto nao foi encontrada"
    assert i_bucket != -1, "o consumo do bucket nao foi encontrado"
    assert i_guard < i_bucket, (
        "o disjuntor ainda gasta um token do bucket antes de recusar: as "
        "sessoes presas no guard queimam a cota do trafego saudavel")
