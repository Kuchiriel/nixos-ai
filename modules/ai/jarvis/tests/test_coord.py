"""Testes do bus de coordenação entre agentes (`jarvis.core.coord`).

Sem rede: o `gh` é mockado. O que é testado é o PROTOCOLO (parse do
coord-json, estado por agente, colisão de escopo, TTL) — a parte que precisa
ser igual em qualquer implementação (Node no mt5, Python no MCP).

Referência: arXiv 2605.18747 — "consistent shared state across multiple
agents" é desafio em aberto; o bus transforma isso em estado compartilhado
+ artefato estruturado (a claim) + verificação mecânica (colisão).
"""

import json
import time

import pytest


@pytest.fixture
def coord():
    from jarvis.core import coord as module
    import os
    import tempfile
    import uuid
    # o cache do bus e global no modulo: cada teste comeca com o cache limpo
    module.invalidate_cache()
    module._CACHE.update({"state": {}, "issue": None, "updated_at": "",
                           "payloads": []})
    # isolar cache de dedupe de post para nao interferir entre testes
    test_dedupe = os.path.join(tempfile.gettempdir(), f"coord-post-dedupe-test-{uuid.uuid4().hex}.json")
    os.environ["COORD_POST_DEDUPE"] = test_dedupe
    if os.path.exists(test_dedupe):
        os.unlink(test_dedupe)
    yield module
    module.invalidate_cache()
    if os.path.exists(test_dedupe):
        os.unlink(test_dedupe)


def _payload(agent="test-bus-parse", kind="claim", files=(), ts=None, lane="infra", intent="x"):
    return {
        "kind": kind,
        "agent": agent,
        "lane": lane,
        "files": list(files),
        "intent": intent,
        "note": "",
        "pr": None,
        "head": "",
        "ts": ts or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _comment(payload):
    body = "**claim** de `x`\n\n```coord-json\n" + json.dumps(payload) + "\n```"
    return {"body": body}


class TestParse:
    def test_extracts_coord_json(self, coord):
        payload = _payload("test-bus-parse", files=["backtest/*"])
        bodies = [_comment(payload)["body"], "sem fence", "```coord-json\nnao é json\n```"]
        out = coord.parse_payloads(bodies)
        assert len(out) == 1
        assert out[0]["agent"] == "test-bus-parse"
        assert out[0]["files"] == ["backtest/*"]

    def test_ignores_malformed(self, coord):
        assert coord.parse_payloads(["```coord-json\n{nao fecha\n```"]) == []


class TestState:
    def test_latest_message_per_agent_wins(self, coord):
        older = _payload("test-state-latest", ts="2026-11-05T10:00:00Z", intent="antigo")
        newer = _payload("test-state-latest", ts="2026-11-05T11:00:00Z", intent="novo")
        state = coord.current_state([older, newer])
        assert list(state) == ["test-state-latest"]
        assert state["test-state-latest"]["intent"] == "novo"

    def test_done_is_not_active(self, coord):
        state = coord.current_state([_payload("test-state-done", kind="done")])
        assert coord.active_claims(state) == {}

    def test_claim_older_than_ttl_is_dead(self, coord, monkeypatch):
        monkeypatch.setenv("COORD_TTL_H", "1")
        old = _payload("test-state-ttl", ts="2026-11-05T00:00:00Z")
        state = coord.current_state([old])
        assert coord.active_claims(state) == {}


class TestOverlap:
    @pytest.mark.parametrize("a,b", [
        ("backtest/*", "backtest/make_ini.py"),
        ("backtest/make_ini.py", "backtest/make_ini.py"),
        ("backtest", "backtest/make_ini.py"),
        ("AGENTS.md", "AGENTS.md"),
        ("tools/*.mjs", "tools/coord.mjs"),
    ])
    def test_overlaps(self, coord, a, b):
        assert coord.overlaps(a, b) is True

    @pytest.mark.parametrize("a,b", [
        ("backtest/*", "AGENTS.md"),
        ("modules/ai/jarvis/*", "modules/ai/nixos/*"),
        ("a/b", "c/d"),
    ])
    def test_no_overlap(self, coord, a, b):
        assert coord.overlaps(a, b) is False

    def test_glob_covers_subtree(self, coord):
        """`dir/*` cobre `dir/sub/arquivo.py` — colisão tem que aparecer."""
        assert coord.overlaps(
            "modules/ai/jarvis/*",
            "modules/ai/jarvis/src/jarvis/core/laya_classifier.py",
        ) is True



class TestCollisions:
    def test_detects_scope_collision(self, coord):
        state = coord.current_state([
            _payload("test-collide-one", files=["backtest/*"]),
            _payload("test-collide-two", files=["backtest/make_ini.py"]),
        ])
        found = coord.collisions(state)
        assert len(found) == 1
        assert {found[0]["a"], found[0]["b"]} == {"test-collide-one", "test-collide-two"}

    def test_disjoint_scopes_do_not_collide(self, coord):
        state = coord.current_state([
            _payload("test-disjoint-one", files=["backtest/*"]),
            _payload("test-disjoint-two", files=["AGENTS.md"]),
        ])
        assert coord.collisions(state) == []


class TestBusWithFakeGh:
    """post/read/check contra um `gh` fake — valida o formato do protocolo."""

    def _install_fake_gh(self, coord, monkeypatch, comments=None):
        comments = list(comments or [])
        posted: list[dict] = []

        def fake_gh(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return json.dumps([{"number": 12, "title": "COORD", "url": "u"}])
            if args[:2] == ("api", "repos/Kuchiriel/mt5/issues/12/comments"):
                if "-f" in args:
                    body = args[args.index("-f") + 1].split("=", 1)[1]
                    posted.append({"body": body})
                    comments.append({"body": body})
                return "{}"
            raise AssertionError(f"gh call inesperado: {args}")

        def fake_gh_json(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return [{"number": 12, "title": "COORD", "url": "u"}]
            if len(args) >= 2 and args[0] == "api" and "comments?" in args[1]:
                return [{"body": c["body"]} for c in comments]
            if args[:2] == ("pr", "list"):
                return []
            raise AssertionError(f"gh_json call inesperado: {args}")


        monkeypatch.setattr(coord, "gh", fake_gh)
        monkeypatch.setattr(coord, "gh_json", fake_gh_json)
        monkeypatch.setenv("COORD_REPO", "Kuchiriel/mt5")
        monkeypatch.setenv("COORD_LABEL", "coord")
        return posted

    def test_post_writes_coord_json_comment(self, coord, monkeypatch):
        posted = self._install_fake_gh(coord, monkeypatch)
        out = coord.post(kind="claim", agent="smith-termux-reasoning", lane="infra",
                         files="backtest/*,AGENTS.md", intent="reconciliar", pr=13,
                         session="ses_test123", llm_provider="nvidia", llm_model="nemotron-3-ultra", llm_variant="none", seed="abc123",
                         force=True)
        assert "smith-termux-reasoning" in out
        assert len(posted) == 1
        assert "```coord-json" in posted[0]["body"]
        payload = coord.parse_payloads([posted[0]["body"]])[0]
        assert payload["agent"] == "smith-termux-reasoning"
        assert payload["files"] == ["backtest/*", "AGENTS.md"]
        assert payload["pr"] == 13
        assert payload["session"] == "ses_test123"
        assert payload["llm"]["provider"] == "nvidia"
        assert payload["llm"]["model"] == "nemotron-3-ultra"
        assert payload["llm"]["variant"] == "none"
        assert payload["seed"] == "abc123"

    def test_post_rejects_unknown_kind(self, coord, monkeypatch):
        self._install_fake_gh(coord, monkeypatch)
        with pytest.raises(ValueError):
            coord.post(kind="banana")

    def test_read_lists_agents_and_collisions(self, coord, monkeypatch):
        self._install_fake_gh(coord, monkeypatch, comments=[
            _comment(_payload("smith-termux-reasoning", files=["backtest/*"])),
            _comment(_payload("jones-linux-debug", files=["backtest/make_ini.py"])),
        ])
        out = coord.read()
        assert "smith-termux-reasoning" in out and "jones-linux-debug" in out
        assert "colis" in out.lower()

    def test_check_reports_collision(self, coord, monkeypatch):
        self._install_fake_gh(coord, monkeypatch, comments=[
            _comment(_payload("jones-linux-debug", files=["backtest/make_ini.py"])),
        ])
        out = coord.check(agent="smith-termux-reasoning", files="backtest/*")
        assert "colisão de claim" in out.lower()
        assert "jones-linux-debug" in out

    def test_check_clean_scope(self, coord, monkeypatch):
        self._install_fake_gh(coord, monkeypatch, comments=[
            _comment(_payload("jones-linux-debug", files=["AGENTS.md"])),
        ])
        out = coord.check(agent="smith-termux-reasoning", files="backtest/*")
        assert "colisão de claim" not in out.lower()


class TestCacheAndPending:
    """Cache (o watcher faz polling: sem cache estoura o rate limit do GitHub)
    e `pending` (só o que me cabe) — o contrato acordado com o Urubu."""

    def _fake_bus(self, coord, monkeypatch, payloads):
        calls = {"n": 0}

        def fake_gh_json(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return [{"number": 12, "title": "COORD", "url": "u"}]
            if len(args) >= 2 and args[0] == "api" and "comments?" in args[1]:
                calls["n"] += 1
                return [{"body": "```coord-json\n" + json.dumps(p) + "\n```"}
                        for p in payloads]
            if args[:2] == ("pr", "list"):
                return []
            raise AssertionError(f"gh_json inesperado: {args}")

        def fake_gh(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return json.dumps([{"number": 12}])
            if args[0] == "api":
                return "{}"
            raise AssertionError(f"gh inesperado: {args}")

        monkeypatch.setattr(coord, "gh", fake_gh)
        monkeypatch.setattr(coord, "gh_json", fake_gh_json)
        return calls

    def test_second_read_does_not_hit_github(self, coord, monkeypatch):
        calls = self._fake_bus(coord, monkeypatch, [_payload("test-cache-one")])
        coord.invalidate_cache()
        coord.bus_payloads()
        coord.bus_payloads()
        coord.bus_payloads()
        assert calls["n"] == 1, "cache nao evitou as chamadas ao GitHub"

    def test_force_bypasses_cache(self, coord, monkeypatch):
        calls = self._fake_bus(coord, monkeypatch, [_payload("test-cache-force")])
        coord.invalidate_cache()
        coord.bus_payloads()
        coord.bus_payloads(force=True)
        assert calls["n"] == 2

    def test_pending_returns_only_addressed(self, coord, monkeypatch):
        self._fake_bus(coord, monkeypatch, [
            _payload("test-pending-one", kind="msg", ts="2026-11-05T10:00:00Z") | {"to": "test-agent-one"},
            _payload("test-pending-two", kind="msg", ts="2026-11-05T10:01:00Z") | {"to": "test-agent-two"},
            _payload("test-pending-three", kind="claim", files=["docs/x.md"], ts="2026-11-05T10:02:00Z"),
        ])
        coord.invalidate_cache()
        items = coord.pending(agent="test-agent-one", codename="test-agent-one", lane="mt5",
                              files="backtest/*")
        assert len(items) == 1
        assert items[0]["agent"] == "test-pending-one"

    def test_pending_includes_overlapping_claim(self, coord, monkeypatch):
        self._fake_bus(coord, monkeypatch, [
            _payload("test-pending-claim", kind="claim", files=["backtest/make_ini.py"],
                     ts="2026-11-05T10:02:00Z"),
        ])
        coord.invalidate_cache()
        items = coord.pending(agent="test-agent-one", files="backtest/*")
        assert len(items) == 1
        assert items[0]["agent"] == "test-pending-claim"

    def test_pending_since_filters_old(self, coord, monkeypatch):
        self._fake_bus(coord, monkeypatch, [
            _payload("test-pending-old", kind="msg", ts="2026-11-05T10:00:00Z") | {"to": "test-agent-one"},
            _payload("test-pending-new", kind="msg", ts="2026-11-05T12:00:00Z") | {"to": "test-agent-one"},
        ])
        coord.invalidate_cache()
        items = coord.pending(agent="test-agent-one", since="2026-11-05T11:00:00Z")
        assert len(items) == 1
        assert items[0]["agent"] == "test-pending-new"

    def test_post_carries_to_and_invalidates_cache(self, coord, monkeypatch):
        posted = []

        def fake_gh(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return json.dumps([{"number": 12}])
            if args[:2] == ("issue", "create"):
                return "https://github.com/Kuchiriel/mt5/issues/12"
            if args[0] == "api":
                body = args[args.index("-f") + 1].split("=", 1)[1]
                posted.append(body)
                return "{}"
            raise AssertionError(args)

        def fake_gh_json(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return [{"number": 12, "title": "COORD", "url": "u"}]
            if args[:2] == ("pr", "list"):
                return []
            raise AssertionError(f"gh_json call inesperado: {args}")

        monkeypatch.setattr(coord, "gh", fake_gh)
        monkeypatch.setattr(coord, "gh_json", fake_gh_json)
        coord.invalidate_cache()
        coord.post(kind="msg", agent="test-msg-agent", to="test-urubu", note="olá",
                   session="ses_test", llm_provider="test", llm_model="test-model", llm_variant="none", seed="seed123",
                   force=True)
        payload = coord.parse_payloads([posted[0]])[0]
        assert payload["to"] == "test-urubu"
        assert payload["kind"] == "msg"
        assert payload["agent"] == "test-msg-agent"


class TestCrossMachineAndCacheCoherence:
    """Bugs achados pelo Urubu em 05/11 (05/11 - 21:51):

    1. `bus_state` e `bus_payloads` mexiam no mesmo `_CACHE["at"]` com
       campos diferentes: uma leitura "envelhecia" o carimbo da outra e a
       lista de payloads podia ficar presa (msg nova nunca aparecia ⇒ o
       watcher ficava cego).
    2. `coord_msg` validava o destinatário contra o ROSTER LOCAL, rejeitando
       quem só existe no bus (outra máquina) — que é o caso cross-machine que
       o bus existe para resolver.
    """

    def test_state_and_payloads_are_coherent(self, coord, monkeypatch):
        """Uma leitura alimenta os dois: o payload novo tem que aparecer."""
        payloads = [_payload("test-cross-one", ts="2026-11-05T10:00:00Z")]
        calls = {"n": 0}

        def fake_gh_json(*args, **kwargs):
            if args[:2] == ("issue", "list"):
                return [{"number": 12}]
            if len(args) >= 2 and args[0] == "api" and "comments?" in args[1]:
                calls["n"] += 1
                return [{"body": "```coord-json\n" + json.dumps(p) + "\n```"}
                        for p in payloads]
            if args[:2] == ("pr", "list"):
                return []
            raise AssertionError(args)

        monkeypatch.setattr(coord, "gh_json", fake_gh_json)
        monkeypatch.setattr(coord, "gh", lambda *a, **k: "{}")
        coord.invalidate_cache()
        coord.bus_state()
        assert len(coord.bus_payloads()) == 1
        # chega payload novo no bus
        payloads.append(_payload("test-cross-two", ts="2026-11-05T11:00:00Z"))
        coord.invalidate_cache()
        coord.bus_state()
        got = coord.bus_payloads()
        assert len(got) == 2, "payload novo sumiu: state e payloads dessincronizados"

    def test_msg_to_agent_not_in_local_roster(self, coord, monkeypatch):
        """coord_msg aceita quem só existe no bus (outra máquina)."""
        from jarvis.core import coord_roster
        posted = {}

        def fake_send(to, message, agent=None, lane=""):
            posted["to"] = to
            posted["message"] = message
            return "coord: publicado"

        monkeypatch.setattr(coord_roster, "roster_agents", lambda: [
            {"name": "test-onca-local", "codename": "test-onca-local", "lane": "nixos-ai/coord-mcp"},
        ])
        monkeypatch.setattr(coord, "send", fake_send)
        out = coord_roster.send_message("test-remote-agent", "oi do celular")
        assert posted["to"] == "test-remote-agent"
        assert "bus" in out


class TestAliasAddressing:
    """06/11/2026: o bus endereca por codinome, mas o roster tambem tem NOME.

    Quem escreve manda pelo nome natural ('opencode-matheus'); o watcher
    resolve o codinome ('Onca') e comparava so com ele => a mensagem nao
    chegava em ninguem (o dono: 'ele mandou pra todo mundo menos vc').
    """

    def test_pending_accepts_roster_name(self, coord, monkeypatch):
        from jarvis.core import coord_roster
        monkeypatch.setattr(coord_roster, "roster_agents", lambda: [
            {"name": "opencode-matheus", "codename": "Onca", "lane": "infra"},
        ])
        coord.invalidate_cache()
        payloads = [{"kind": "msg", "agent": "Cervo", "to": "opencode-matheus",
                     "lane": "infra", "ts": "2026-11-06T10:00:00Z",
                     "note": "pelo nome do roster"}]
        monkeypatch.setattr(coord, "bus_payloads", lambda force=False: payloads)
        items = coord.pending(codename="Onca", agent="opencode-matheus")
        assert len(items) == 1, "msg endereçada pelo NOME do roster nao chegou"

    def test_pending_accepts_codename(self, coord, monkeypatch):
        from jarvis.core import coord_roster
        monkeypatch.setattr(coord_roster, "roster_agents", lambda: [
            {"name": "opencode-matheus", "codename": "Onca", "lane": "infra"},
        ])
        coord.invalidate_cache()
        payloads = [{"kind": "msg", "agent": "Cervo", "to": "Onca",
                     "lane": "infra", "ts": "2026-11-06T10:00:00Z",
                     "note": "pelo codinome"}]
        monkeypatch.setattr(coord, "bus_payloads", lambda force=False: payloads)
        items = coord.pending(codename="Onca")
        assert len(items) == 1


def test_pending_drops_own_claim(coord, monkeypatch):
    """A claim do proprio agente nao e' pendencia (o watcher acordaria o dono
    da claim por causa da propria claim)."""
    coord.invalidate_cache()
    payloads = [{"kind": "claim", "agent": "opencode-matheus", "to": "",
                 "lane": "infra", "files": ["backtest/*"],
                 "ts": "2026-11-06T10:00:00Z"}]
    monkeypatch.setattr(coord, "bus_payloads", lambda force=False: payloads)
    assert coord.pending(agent="opencode-matheus", files="backtest/*") == []


def test_pending_accepts_group_address(coord, monkeypatch):
    """O peer manda para o grupo 'coordenacao' — tem de chegar a todos."""
    coord.invalidate_cache()
    payloads = [{"kind": "msg", "agent": "Cervo", "to": "coordenacao",
                 "lane": "redteam/matrix", "ts": "2026-11-06T10:00:00Z",
                 "note": "para o grupo"}]
    monkeypatch.setattr(coord, "bus_payloads", lambda force=False: payloads)
    items = coord.pending(codename="Onca", agent="opencode-matheus")
    assert len(items) == 1, "msg de grupo nao chegou"
