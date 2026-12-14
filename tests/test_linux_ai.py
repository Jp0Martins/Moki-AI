"""Contrato do runtime. Os testes Docker requerem imagem e pesos já conferidos."""

import json
import os
from pathlib import Path
import subprocess
import sys
import types
from uuid import uuid4

import pytest

from server.local_model import runtime

ROOT = Path(__file__).resolve().parents[1]
CLI = "/app/server/local_model/runtime.py"
IMAGE = "moki-v2-model:local"
REAL = os.getenv("MOKI_TEST_LINUX_AI") == "1"
LONG = os.getenv("MOKI_TEST_LINUX_LONG") == "1"


def test_provider_metal_retains_original_engine(monkeypatch):
    model, tokenizer = object(), object()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(runtime, "open_model", lambda: (model, tokenizer))
    with runtime.provider() as value:
        assert value == (model, tokenizer, "Metal")


def test_linux_dispatch_keeps_template_and_cap(monkeypatch):
    turns = [{"role": "system", "content": "Moki"}, {"role": "user", "content": "Olá."}]
    ids = [runtime.START, runtime.END, runtime.START, runtime.END, runtime.START]
    closed = []

    class CpuStub:
        def __init__(self, root):
            assert root == runtime.WEIGHTS

        def __enter__(self):
            return self

        def __exit__(self, *args):
            closed.append(True)

        def apply_chat_template(self, messages, **kwargs):
            assert messages == turns
            return ids

        def infer(self, prompt, cap):
            assert prompt == ids and cap == 7
            return {"text": "Amostra", "input_tokens": 5, "output_tokens": 2}

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "moki_linux_cpu", types.SimpleNamespace(CpuModel=CpuStub))
    with runtime.provider() as (model, tokenizer, name):
        assert name == "llama.cpp CPU" and tokenizer is model
        assert runtime.infer(model, tokenizer, turns, 7)["output_tokens"] == 2
        ids.append(runtime.START)
        with pytest.raises(ValueError, match="template"):
            runtime.infer(model, tokenizer, turns, 7)
    assert closed == [True]


def _container(*args, data=b"", timeout=155):
    # Somente daemon local, imagem já construída e montagem dos nove pesos em leitura.
    name = "moki-test-cpu-" + uuid4().hex
    host = os.environ.get("DOCKER_HOST") or subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        text=True, timeout=5,
    ).strip()
    assert host.startswith("unix://")
    weights = ROOT / ".local/model/weights"
    assert weights.is_dir() and weights == weights.resolve()
    command = [
        "docker", "--host", host, "run", "--rm", "--init", "-i", "--name", name,
        "--pull", "never", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--memory", "5632m", "--memory-swap", "5632m",
        "--cpus", "4", "--pids-limit", "128",
        "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,mode=1777,size=64m",
        "--mount", f"type=bind,source={weights},target=/app/.local/model/weights,readonly",
        IMAGE, "python", "-IB", *args,
    ]
    try:
        return subprocess.run(command, input=data, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "--host", host, "container", "kill", name],
            capture_output=True, timeout=5,
        )
        raise


def _ask(system, user, limit):
    payload = json.dumps({"system": system, "user": user, "max_tokens": limit}).encode()
    run = _container(CLI, "--run", data=payload)
    assert run.returncode == 0 and run.stderr == b""
    result = json.loads(run.stdout)
    assert result.keys() == {"text", "input_tokens", "output_tokens"}
    assert result["text"] and 0 < result["output_tokens"] <= limit
    assert 0 < result["input_tokens"] <= runtime.CONTEXT - limit
    return result


@pytest.mark.skipif(not REAL, reason="requer Docker local com imagem e pesos")
def test_linux_readonly_isolation_and_q4_packing():
    code = """
from importlib.util import find_spec
import os
from pathlib import Path
import gguf
import numpy as np
from moki_linux_cpu import _q4_1

assert os.getuid() == os.getgid() == 10001
assert os.statvfs('/app').f_flag & os.ST_RDONLY
assert os.statvfs('/app/.local/model/weights').f_flag & os.ST_RDONLY
assert (Path('/run/moki').stat().st_mode & 0o777) == 0o700
# O kernel do Docker Desktop também registra interfaces virtuais inativas.
assert not any(int((n/'flags').read_text(),16) & 1 for n in Path('/sys/class/net').iterdir()
               if n.is_dir() and n.name != 'lo')
assert not any(find_spec(name) for name in ('diskcache','openai','mlx'))
assert not any(key.startswith(('OPENAI_','AWS_')) for key in os.environ)
flags = dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert int(flags['CapEff'],16) == 0 and int(flags['NoNewPrivs']) == 1

# Todos os códigos de 4 bits, duas escalas diferentes e vieses de sinais opostos.
values = np.random.default_rng(11).integers(0, 16, size=(2, 128), dtype=np.uint8)
words = (values[:,::2] | (values[:,1::2] << 4)).copy().view('<u4')
scales = np.array([[.125, -.25], [.5, -.0625]], dtype='<f4')
biases = np.array([[-.5, 1.5], [-1., 2.]], dtype='<f4')
def bf16(x):
    return (x.view('<u4') >> 16).astype('<u2')
packed = _q4_1(words, bf16(scales), bf16(biases))
recovered = gguf.dequantize(packed, gguf.GGMLQuantizationType.Q4_1).reshape(2,128)
expected = scales.repeat(64,axis=1) * values + biases.repeat(64,axis=1)
np.testing.assert_array_equal(recovered,expected)
"""
    run = _container("-c", code, timeout=15)
    assert run.returncode == 0, run.stderr.decode(errors="replace")


@pytest.mark.skipif(not REAL, reason="requer Docker local com imagem e pesos")
def test_linux_verify():
    run = _container(CLI, "--verify", timeout=60)
    assert run.returncode == 0 and not run.stderr
    assert b"llama.cpp CPU" in run.stdout and b"SHA-256" in run.stdout


@pytest.mark.skipif(not REAL, reason="requer Docker local com imagem e pesos")
def test_linux_rejects_invalid_request_without_echo():
    run = _container(CLI, "--run", data=b'{"user":"EXEMPLO-PRIVADO","max_tokens":false}', timeout=15)
    assert run.returncode == 2 and not run.stdout and b"EXEMPLO-PRIVADO" not in run.stderr


@pytest.mark.skipif(not REAL, reason="requer Docker local com imagem e pesos")
def test_linux_isolated_generations():
    system = ("Responda em português, somente com o identificador do lote. "
              "Se o dado não estiver presente responda exatamente 'Não informado'.")
    first = _ask(system, "Identificador do lote de fibras: BROMELIA-723. Qual é o identificador?", 40)
    second = _ask(system, "O lote contém embalagens. Qual é o identificador?", 40)
    assert "BROMELIA-723" in first["text"]
    assert "BROMELIA" not in second["text"] and "não informado" in second["text"].lower()


@pytest.mark.skipif(not (REAL and LONG), reason="ensaio longo opcional de 800 tokens")
def test_linux_eight_hundred_tokens():
    result = _ask(
        "Responda em português brasileiro, com uma frase por atividade.",
        "Liste 80 atividades educativas sobre astronomia para um museu fictício. Numere cada uma.",
        800,
    )
    assert result["output_tokens"] == 800
    assert result["text"].endswith("[Resposta interrompida no limite de geração local.]")
