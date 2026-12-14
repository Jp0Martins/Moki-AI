"""Qwen3 em CPU. Entrada fixa e verificada, adaptação para llama.cpp só em memória."""

from __future__ import annotations

import ctypes
import fcntl
import json
import os
from pathlib import Path
import struct

import gguf
from llama_cpp import llama_cpp as llama
import numpy as np

# Sem registros nativos que possam expor dados do contexto ou do ambiente.
_SILENT = llama.llama_log_callback(lambda *_: None)
_LAYERS = {
    "input_layernorm": "attn_norm",
    "post_attention_layernorm": "ffn_norm",
    "self_attn.q_norm": "attn_q_norm",
    "self_attn.k_norm": "attn_k_norm",
    "self_attn.q_proj": "attn_q",
    "self_attn.k_proj": "attn_k",
    "self_attn.v_proj": "attn_v",
    "self_attn.o_proj": "attn_output",
    "mlp.gate_proj": "ffn_gate",
    "mlp.up_proj": "ffn_up",
    "mlp.down_proj": "ffn_down",
}
_VOCAB = 151936


def _names():
    yield "model.embed_tokens", "token_embd.weight"
    yield "model.norm", "output_norm.weight"
    for i in range(36):
        for src, dst in _LAYERS.items():
            yield f"model.layers.{i}.{src}", f"blk.{i}.{dst}.weight"


def _bf16(values: np.ndarray) -> np.ndarray:
    return (values.astype(np.uint32) << 16).view(np.float32)


def _q4_1(weights: np.ndarray, scales: np.ndarray, biases: np.ndarray) -> np.ndarray:
    # O grupo afim de 64 pesos vira dois blocos de 32. Só a ordem dos nibbles
    # muda. Cada bloco recebe a mesma escala e a mesma origem em precisão FP16.
    source = weights.view(np.uint8).reshape(-1, 16)
    packed = np.empty((len(source), 20), np.uint8)
    affine = packed[:, :4].view(np.float16).reshape(-1, 2, 2)
    affine[:, :, 0] = _bf16(scales).reshape(-1, 1)
    affine[:, :, 1] = _bf16(biases).reshape(-1, 1)
    left, right = source[:, :8], source[:, 8:]
    packed[:, 4::2] = (left & 15) | (right << 4)
    packed[:, 5::2] = (left >> 4) | (right & 240)
    return packed


def _header(writer: gguf.GGUFWriter, root: Path) -> None:
    cfg = json.loads((root / "config.json").read_bytes())
    writer.add_name("Qwen3-4B-Instruct-2507")
    writer.add_context_length(cfg["max_position_embeddings"])
    writer.add_embedding_length(cfg["hidden_size"])
    writer.add_block_count(cfg["num_hidden_layers"])
    writer.add_feed_forward_length(cfg["intermediate_size"])
    writer.add_head_count(cfg["num_attention_heads"])
    writer.add_head_count_kv(cfg["num_key_value_heads"])
    writer.add_key_length(cfg["head_dim"])
    writer.add_value_length(cfg["head_dim"])
    writer.add_layer_norm_rms_eps(cfg["rms_norm_eps"])
    writer.add_rope_freq_base(cfg["rope_theta"])
    writer.add_vocab_size(_VOCAB)
    writer.add_quantization_version(2)
    tok = json.loads((root / "tokenizer.json").read_bytes())
    tokens = [f"[PAD{i}]" for i in range(_VOCAB)]
    kinds = [gguf.TokenType.UNUSED] * _VOCAB
    for word, i in tok["model"]["vocab"].items():
        tokens[i], kinds[i] = word, gguf.TokenType.NORMAL
    for item in tok["added_tokens"]:
        i = item["id"]
        tokens[i] = item["content"]
        kinds[i] = gguf.TokenType.CONTROL if item["special"] else gguf.TokenType.USER_DEFINED
    writer.add_tokenizer_model("gpt2")
    writer.add_tokenizer_pre("qwen2")
    writer.add_token_list(tokens)
    writer.add_token_types(kinds)
    writer.add_token_merges([" ".join(pair) for pair in tok["model"]["merges"]])
    writer.add_bos_token_id(cfg["bos_token_id"])
    writer.add_eos_token_id(cfg["eos_token_id"])
    writer.add_pad_token_id(cfg["bos_token_id"])
    writer.add_add_bos_token(False)
    writer.add_add_eos_token(False)


def _pack(root: Path, output: Path) -> None:
    """Uso exclusivo após a verificação SHA-256 integral no runtime."""
    source = root / "model.safetensors"
    with source.open("rb") as src:
        size, = struct.unpack("<Q", src.read(8))
        if not 0 < size < 2**20:
            raise RuntimeError("header")
        info = json.loads(src.read(size))

    def read(name, dtype):
        meta = info[name]
        if meta["dtype"] != dtype:
            raise RuntimeError("dtype")
        return np.memmap(
            source, mode="r", dtype="<u4" if dtype == "U32" else "<u2",
            offset=8 + size + meta["data_offsets"][0], shape=tuple(meta["shape"]),
        )

    writer = gguf.GGUFWriter(output, "qwen3")
    _header(writer, root)
    for src, dst in _names():
        dims = info[src + ".weight"]["shape"]
        if len(dims) == 1:
            writer.add_tensor_info(dst, dims, np.float32, dims[0] * 4)
        else:
            rows, cols = dims
            writer.add_tensor_info(
                dst, (rows, 5 * cols), np.uint8, rows * cols * 5,
                raw_dtype=gguf.GGMLQuantizationType.Q4_1,
            )
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    try:
        for src, _ in _names():
            weight = src + ".weight"
            if len(info[weight]["shape"]) == 1:
                writer.write_tensor_data(_bf16(read(weight, "BF16")))
            else:
                writer.write_tensor_data(_q4_1(
                    read(weight, "U32"), read(src + ".scales", "BF16"), read(src + ".biases", "BF16")
                ))
    finally:
        writer.close()


class CpuModel:
    def __init__(self, root: Path):
        self.root = root

    def __enter__(self):
        llama.llama_log_set(_SILENT, None)
        self.fd = os.memfd_create("moki-qwen3", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        path = Path(f"/proc/self/fd/{self.fd}")
        try:
            _pack(self.root, path)
            fcntl.fcntl(
                self.fd, fcntl.F_ADD_SEALS,
                fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
            )
            llama.llama_backend_init()
            params = llama.llama_model_default_params()
            params.n_gpu_layers = 0
            params.load_mode = llama.LLAMA_LOAD_MODE_MMAP
            params.use_extra_bufts = False
            self.model = llama.llama_model_load_from_file(os.fsencode(path), params)
            if not self.model:
                raise RuntimeError("model")
            self.vocab = llama.llama_model_get_vocab(self.model)
            return self
        except Exception:
            os.close(self.fd)
            raise

    def __exit__(self, *args):
        llama.llama_model_free(self.model)
        llama.llama_backend_free()
        os.close(self.fd)

    def apply_chat_template(self, messages: list[dict], *, tokenize: bool, add_generation_prompt: bool):
        # Os dois turnos permitidos pelo contrato reproduzem o template verificado.
        if not tokenize or not add_generation_prompt or [x["role"] for x in messages] != ["system", "user"]:
            raise ValueError("template")
        raw = "".join(
            f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages
        ) + "<|im_start|>assistant\n"
        data = raw.encode()
        ids = (llama.llama_token * len(data))()
        count = llama.llama_tokenize(self.vocab, data, len(data), ids, len(ids), False, True)
        if count < 1:
            raise ValueError("tokenization")
        return ids[:count]

    def infer(self, prompt: list[int], cap: int) -> dict:
        params = llama.llama_context_default_params()
        params.n_ctx = (len(prompt) + cap + 255) // 256 * 256
        params.n_batch = params.n_ubatch = 256
        params.n_threads = params.n_threads_batch = 4
        context = llama.llama_init_from_model(self.model, params)
        if not context:
            raise RuntimeError("context")
        sampler = llama.llama_sampler_chain_init(llama.llama_sampler_chain_default_params())
        try:
            llama.llama_sampler_chain_add(
                sampler, llama.llama_sampler_init_penalties(_VOCAB, 64, 1.05, 0.0, 0.0)
            )
            llama.llama_sampler_chain_add(sampler, llama.llama_sampler_init_greedy())

            def evaluate(ids):
                tokens = (llama.llama_token * len(ids))(*ids)
                if llama.llama_decode(context, llama.llama_batch_get_one(tokens, len(ids))) != 0:
                    raise RuntimeError("decode")

            for start in range(0, len(prompt), params.n_batch):
                evaluate(prompt[start:start + params.n_batch])
            answer = []
            for _ in range(cap):
                token = llama.llama_sampler_sample(sampler, context, -1)
                if token >= 151643 or llama.llama_vocab_is_eog(self.vocab, token):
                    break
                answer.append(token)
                if len(answer) < cap:
                    evaluate([token])
            if not answer:
                raise RuntimeError("empty")
            buf = ctypes.create_string_buffer(131072)
            tokens = (llama.llama_token * len(answer))(*answer)
            count = llama.llama_detokenize(self.vocab, tokens, len(answer), buf, len(buf), True, False)
            if count <= 0:
                raise RuntimeError("output")
            text = buf.raw[:count].decode("utf-8", errors="replace").strip()
            if not text:
                raise RuntimeError("empty")
            if len(answer) == cap:
                text += "\n\n[Resposta interrompida no limite de geração local.]"
            return {"text": text, "input_tokens": len(prompt), "output_tokens": len(answer)}
        finally:
            llama.llama_sampler_free(sampler)
            llama.llama_free(context)
