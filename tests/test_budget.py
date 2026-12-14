"""Dublês exclusivamente locais. Nenhuma credencial de sistema é lida."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from server import contracts as c
from server import models as m
from server.api import new_project
from server.db import Problem, initialize, insert, one, transaction


@pytest.fixture
def scope(tmp_path):
    path = tmp_path / "test.db"
    initialize(path)
    with transaction(path, True) as db:
        pid = new_project(db, c.Project(name="Laboratório", goal="Teste de orçamento"))["id"]
        cid = insert(db, "conversations", project_id=pid, title="Teste")["id"]
    return path, pid, cid


def approved(scope, question):
    preview = m.preview(*scope, question)
    return c.Chat(
        content=question, model="openai", approved=True, fingerprint=preview["fingerprint"]
    )


def test_prices():
    assert m.price(1000, 500) == 3_000_000
    assert m.price(1000, 500, 1000) == 2_325_000
    assert m.price(400000, 800) == m.RESERVE == 303_600_000
    assert m.LIMIT == 4_500_000_000


@pytest.mark.parametrize(
    "usage",
    [(1, -1), (4, 4, 5), (1, 801), (400001, 1), (True, 1), (1, 0.5), (1, 2, -1)],
)
def test_invalid(usage):
    with pytest.raises(ValueError):
        m.price(*usage)


def test_concurrent(scope):
    path, pid, cid = scope

    def attempt(_):
        try:
            with transaction(path, True) as db:
                return m.reserve(db, pid, cid, m.PAID)
        except Problem as e:
            assert e.status == 402

    with ThreadPoolExecutor(10) as t:
        ids = list(filter(bool, t.map(attempt, range(30))))
    assert len(ids) == 14
    with transaction(path, True) as db:
        assert m.budget(db)["reserved"] == 4.2504
        m.settle(db, ids[0], "measured", 12, 42, 10)
        m.reserve(db, pid, cid, m.PAID)
    m.reconcile(path)
    with transaction(path) as db:
        assert m.budget(db)["reserved"] == 4.2504
        assert m.budget(db)["spent"] == 0.0000765
        with pytest.raises(Problem):
            m.reserve(db, pid, cid, m.PAID)


def test_exact_boundary(scope):
    path, pid, cid = scope
    with transaction(path, True) as db:
        insert(
            db,
            "calls",
            project_id=pid,
            conversation_id=cid,
            model=m.PAID,
            state="measured",
            reservation=0,
            cost=m.LIMIT - m.RESERVE,
        )
        m.reserve(db, pid, cid, m.PAID)
        with pytest.raises(Problem):
            m.reserve(db, pid, cid, m.PAID)
        m.reserve(db, pid, cid, m.LOCAL)
        with pytest.raises(Problem):
            m.reserve(db, pid, cid, "alternate")


def test_no_real_secret(scope):
    with pytest.raises(Problem):
        m.credential(scope[0])
    assert not m.available(scope[0])["openai"]


def test_paid_shape_and_redaction(scope, monkeypatch):
    path, pid, cid = scope
    monkeypatch.setattr(m, "credential", lambda _: "ONLY_SYNTHETIC")
    seen = []

    def fake(self, url, **kwargs):
        assert url == "https://api.openai.com/v1/responses"
        seen.append(url)
        body = kwargs["json"]
        assert not body["tools"] and not body["store"] and body["service_tier"] == "default"
        assert body["max_output_tokens"] == 800 and body["model"] == m.PAID
        with transaction(path) as db:
            assert m.budget(db)["reserved"] == 0.3036
        return m.httpx.Response(
            200,
            json={
                "usage": {
                    "input_tokens": 120,
                    "output_tokens": 60,
                    "input_tokens_details": {"cached_tokens": 20},
                },
                "model": m.PAID,
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Teste"}],
                    }
                ],
            },
        )

    monkeypatch.setattr(m.httpx.Client, "post", fake)
    assert m.reply(path, pid, cid, approved(scope, "Olá"))["content"] == "Teste"
    with transaction(path) as db:
        b = m.budget(db)
        assert b["spent"] == 0.0003465 and b["reserved"] == 0
        assert len(seen) == 1 and b["calls"] == 1
        assert "ONLY_SYNTHETIC" not in str(list(db.iterdump()))


@pytest.mark.parametrize("failure", ["timeout", "429", "invalid", "no_usage", "wrong_model"])
def test_failure_keeps_full_reservation(scope, monkeypatch, failure):
    path, pid, cid = scope
    monkeypatch.setattr(m, "credential", lambda _: "ONLY_SYNTHETIC")
    seen = []

    def fail(*args, **kwargs):
        seen.append(True)
        if failure == "timeout":
            raise TimeoutError()
        if failure == "429":
            return m.httpx.Response(429, text="simulação")
        if failure == "invalid":
            return m.httpx.Response(200, content=b"<bad>")
        return m.httpx.Response(
            200, json={"model": "outro" if failure == "wrong_model" else m.PAID}
        )

    monkeypatch.setattr(m.httpx.Client, "post", fail)
    with pytest.raises(Problem):
        m.reply(path, pid, cid, approved(scope, "Teste"))
    with transaction(path) as db:
        assert len(seen) == 1
        assert m.budget(db)["reserved"] == 0.3036
        assert one(db, "SELECT state FROM calls")["state"] == "unknown"
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == 0


def test_explicit_consent(scope):
    path, pid, cid = scope
    with pytest.raises(Problem) as error:
        m.reply(path, pid, cid, c.Chat(content="x", model="openai"))
    assert error.value.status == 403
    with transaction(path) as db:
        assert m.budget(db)["calls"] == 0


def test_ledger_anchor(scope):
    path, pid, cid = scope
    anchor = path.parent / "test-anchor"
    with transaction(path, True) as db:
        m.protect_ledger(db, anchor)
        call = m.reserve(db, pid, cid, m.PAID)
        m.write_anchor(anchor, call)
        m.protect_ledger(db, anchor)
        db.execute("DELETE FROM calls")
        with pytest.raises(Problem):
            m.protect_ledger(db, anchor)


def test_worker_reconcile_keeps_unrelated_requests(scope):
    path, pid, cid = scope
    with transaction(path, True) as db:
        op = insert(
            db, "operations", project_id=pid, status="running", lease="fixture", expires=1000
        )
        call = m.reserve(db, pid, None, m.LOCAL, op["id"])
        paid = m.reserve(db, pid, cid, m.PAID)
        local = m.reserve(db, pid, cid, m.LOCAL)
    m.reconcile_worker(path)
    with transaction(path) as db:
        assert one(db, "SELECT state FROM calls WHERE id=?", call)["state"] == "failed"
        assert one(db, "SELECT expires FROM operations")["expires"] == 0
        for other in (paid, local):
            assert one(db, "SELECT state FROM calls WHERE id=?", other)["state"] == "reserved"


def test_model_busy_and_pause(scope):
    path, *_ = scope
    with m.accelerator(path):
        with pytest.raises(Problem) as error:
            with m.accelerator(path):
                pytest.fail()
        assert error.value.status == 429
        with pytest.raises(Problem) as error:
            with m.accelerator(path, lambda: True):
                pytest.fail()
        assert error.value.status == 409


def test_paid_invalid_reply_keeps_usage(scope, monkeypatch):
    path, pid, cid = scope
    monkeypatch.setattr(m, "credential", lambda _: "ONLY_SYNTHETIC")
    monkeypatch.setattr(
        m, "_send", lambda *args: dict(input_tokens=100, output_tokens=3, text="")
    )
    with pytest.raises(Problem) as error:
        m.reply(path, pid, cid, approved(scope, "olá"))
    assert error.value.status == 502
    with transaction(path) as db:
        assert not db.execute("SELECT * FROM messages").fetchall()
        assert m.budget(db)["spent"] == 0.0000885
        assert m.budget(db)["reserved"] == 0


def test_approved_context_limits(scope):
    from server.knowledge import add_file, context

    path, pid, cid = scope
    with transaction(path, True) as db:
        body = "Indicadores de estudo. Contato teste@example.invalid. Visite https://example.invalid/privado ."
        add_file(db, pid, "notas.txt", body.encode(), body, "Teste")
        _, prompt = context(db, pid, cid, "Indicadores do estudo", paid=True)
        assert "example.invalid" not in prompt and "dado omitido" in prompt
        _, prompt = context(db, pid, cid, "Saudações", paid=True)
        assert "Indicadores de estudo" not in prompt


def test_new_chat_protected_during_request(scope, monkeypatch):
    path, pid, cid = scope
    monkeypatch.setattr(m, "credential", lambda _: "ONLY_SYNTHETIC")

    def interrupted(*args):
        with pytest.raises(Problem) as err:
            m.reply(
                path,
                pid,
                cid,
                approved(scope, "mensagem concorrente"),
            )
        assert err.value.status == 409
        with transaction(path, True) as db:
            db.execute("UPDATE control SET epoch=epoch+1")
        return dict(input_tokens=12, output_tokens=5, text="Teste")

    monkeypatch.setattr(m, "_send", interrupted)
    with pytest.raises(Problem) as error:
        m.reply(path, pid, cid, approved(scope, "Teste"))
    assert error.value.status == 409
    with transaction(path) as db:
        assert not db.execute("SELECT * FROM messages").fetchall()
        assert m.budget(db)["calls"] == 1 and m.budget(db)["spent"] > 0


def test_preview_change_and_replay(scope, monkeypatch):
    path, pid, cid = scope
    credentials = []
    monkeypatch.setattr(m, "credential", lambda *_: credentials.append(1) or "DUBLÊ")
    monkeypatch.setattr(
        m,
        "_send",
        lambda *args: dict(input_tokens=120, output_tokens=5, text="texto sintético"),
    )
    request = approved(scope, "Como avançar?")
    with transaction(path, True) as db:
        insert(db, "memory", project_id=pid, content="Mudança após revisão")
    with pytest.raises(Problem) as stale:
        m.reply(*scope, request)
    assert stale.value.status == 409 and not credentials
    with transaction(path) as db:
        assert m.budget(db)["calls"] == 0
    reviewed = approved(scope, "Como avançar?")
    with pytest.raises(Problem) as err:
        m.reply(*scope, reviewed.model_copy(update={"content": "Outro conteúdo"}))
    assert err.value.status == 409 and not credentials
    m.reply(*scope, reviewed)
    with pytest.raises(Problem) as err:
        m.reply(*scope, reviewed)
    assert err.value.status == 409 and len(credentials) == 1


def test_missing_anchor_when_charges_exist(scope):
    path, pid, cid = scope
    with transaction(path, True) as db:
        m.reserve(db, pid, cid, m.PAID)
        with pytest.raises(Problem):
            m.protect_ledger(db, path.parent / "missing-anchor")


def test_redacted_history_records_status_and_cache(scope):
    path, pid, cid = scope
    with transaction(path, True) as db:
        call = m.reserve(db, pid, cid, m.PAID)
        recent = m.budget(db)["recent"]
        assert recent[0]["held"] == 0.3036 and recent[0]["state"] == "reserved"
        assert (
            pid not in str(recent) and cid not in str(recent) and "content" not in str(recent)
        )
        m.settle(db, call, "measured", 111, 120, 60, 20)
        m.settle(db, m.reserve(db, pid, cid, m.PAID), "unknown", 157)
        b = m.budget(db)
        assert b["recent"][0]["state"] == "unknown" and b["recent"][0]["held"] == 0.3036
        assert b["recent"][1]["cost"] == b["spent"] and b["recent"][1]["held"] == 0
        assert b["recent"][1]["cached_tokens"] == 20 and b["recent"][1]["elapsed_ms"] == 111
