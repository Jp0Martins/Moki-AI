"""Adaptador local do Moki. Sem HTTP, estado de conversa ou ferramentas do modelo."""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import sys
import unicodedata
import threading
import time

MODULE = Path(__file__).resolve().parent
BASE = MODULE.parent.parent / ".local" / "model"
WEIGHTS = BASE / "weights"
MANIFEST = json.loads((MODULE / "weights.json").read_bytes())
MAX_JSON = 200_000  # inclui escapes, p.ex. ensure_ascii=True
MAX_BYTES = 32_768
MAX_TOKENS = 1_024
CONTEXT = 8_192
START, END = 151644, 151645  # marcadores de turno de Qwen3-4B-Instruct-2507
CONTROL = re.compile(r"<(?=\||/?(?:think|tool_call|tool_response)>)")


def valid_file(path: Path, meta: dict) -> bool:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != meta["size"]:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == meta["sha256"]


def verify_weights(directory: Path) -> None:
    # Recusar arquivos extras evita que o loader adote adaptadores ou pesos locais
    # que não pertencem à revisão homologada.
    if directory.is_symlink() or {f.name for f in directory.iterdir()} != MANIFEST.keys():
        raise RuntimeError("manifest")
    for name, meta in MANIFEST.items():
        if not valid_file(directory / name, meta):
            raise RuntimeError("integrity")


def _object(pairs: list[tuple]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate")
    return obj


def read_request(raw: bytes) -> tuple[list[dict[str, str]], int]:
    if len(raw) > MAX_JSON:
        raise ValueError("request size")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    if type(obj) is not dict or obj.keys() != {"system", "user", "max_tokens"}:
        raise ValueError("schema")
    cap = obj["max_tokens"]
    if type(cap) is not int or not 1 <= cap <= MAX_TOKENS:
        raise ValueError("token limit")
    messages = []
    total = 0
    for role in ("system", "user"):
        text = obj[role]
        if not isinstance(text, str) or not text.strip() or "\x00" in text:
            raise ValueError("message")
        total += len(text.encode("utf-8"))
        if total > MAX_BYTES:
            raise ValueError("input size")
        # Dados nunca podem criar um turno do sistema ou uma chamada de ferramenta.
        content = CONTROL.sub("‹", unicodedata.normalize("NFC", text))
        messages.append({"role": role, "content": content})
    return messages, cap


def encode(tokenizer, messages: list[dict[str, str]], cap: int) -> list[int]:
    prompt = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True
    )
    if len(prompt) + cap > CONTEXT:
        raise ValueError("context")
    if [i for i in prompt if i >= 151643] != [START, END, START, END, START]:
        raise ValueError("template")
    return prompt


def open_model():
    import mlx.core as mx
    from mlx_lm import load

    if not mx.metal.is_available():
        raise RuntimeError("metal")
    mx.set_memory_limit(5 * 2**30)  # Orientação ao alocador, não uma quota rígida.
    mx.set_cache_limit(128 * 2**20)
    return load(
        str(WEIGHTS),
        tokenizer_config={"local_files_only": True, "trust_remote_code": False},
        trust_remote_code=False,
    )


@contextmanager
def provider():
    if sys.platform == "linux":
        # Disponível só na imagem do serviço de modelo, isolado da API.
        from moki_linux_cpu import CpuModel

        with CpuModel(WEIGHTS) as cpu:
            yield cpu, cpu, "llama.cpp CPU"
    else:
        model, tokenizer = open_model()
        yield model, tokenizer, "Metal"


def infer(model, tokenizer, messages: list[dict[str, str]], cap: int) -> dict:
    if sys.platform == "linux":
        return model.infer(encode(tokenizer, messages, cap), cap)
    from mlx_lm import stream_generate
    from mlx_lm.sample_utils import make_logits_processors

    prompt = encode(tokenizer, messages, cap)
    chunks = []
    for result in stream_generate(
        model, tokenizer, prompt=prompt, max_tokens=cap, prefill_step_size=512,
        logits_processors=make_logits_processors(repetition_penalty=1.05),
    ):
        chunks.append(result.text)
    text = "".join(chunks).strip()
    if not text or not 0 < result.generation_tokens <= cap:
        raise RuntimeError("response")
    if result.finish_reason == "length":
        text += "\n\n[Resposta interrompida no limite de geração local.]"
    return {"text": text, "input_tokens": result.prompt_tokens,
            "output_tokens": result.generation_tokens}


def supervise_parent():
    # Um processo de inferência não deve sobreviver ao iniciador.
    parent=os.getppid()
    def watch():
        while parent!=1 and os.getppid()==parent:
            time.sleep(.3)
        os._exit(3)
    threading.Thread(target=watch,daemon=True).start()


def main() -> int:
    # O watchdog do chamador ainda deve impor um prazo para o subprocesso.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    linux = sys.platform == "linux"
    signal.alarm(145 if linux else 130)
    os.umask(0o077)
    if sys.argv[1:] not in (["--run"], ["--verify"]):
        return 2
    check = sys.argv[1] == "--verify"
    if not check:
        # Se o peer é PID 1 no namespace, o kernel encerra os filhos com ele.
        if not linux or os.getppid() > 1:
            supervise_parent()
        try:
            messages, cap = read_request(sys.stdin.buffer.read(MAX_JSON + 1))
        except (ValueError, RecursionError):
            return 2
    lock_path = Path("/tmp/moki-model.lock") if linux else BASE / "tmp" / "metal.lock"
    fd = os.open(lock_path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 4
        verify_weights(WEIGHTS)
        with provider() as (model, tokenizer, engine):
            if check:
                encode(tokenizer, [{"role": "system", "content": "Moki"},
                                   {"role": "user", "content": "Verificação"}], 1)
                print(f"Qwen3-4B-Instruct-2507 · MLX 4-bit · {engine} e SHA-256 verificados.")
            else:
                try:
                    response = infer(model, tokenizer, messages, cap)
                except ValueError:
                    return 2
                print(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        status = main()
    except Exception:
        # Não registrar conteúdo, caminho do usuário ou rastreamento da exceção.
        status = 3
    if status:
        print({2: "Entrada ou contexto inválido.", 4: "Modelo ocupado."}.get(
            status, "Falha na inferência local. Verifique a instalação."
        ), file=sys.stderr)
    raise SystemExit(status)
