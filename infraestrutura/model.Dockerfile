FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS base

FROM base AS bindings
COPY server/local_model/linux-bindings.lock /build/linux-bindings.lock
RUN python -m pip download --disable-pip-version-check --only-binary=:all: --no-deps \
        --no-cache-dir --require-hashes -r /build/linux-bindings.lock -d /build
# Somente a API C, suas bibliotecas e a licença. Sem servidor ou cache de objetos.
RUN --network=none python -IB - <<'PY'
from pathlib import Path
from zipfile import ZipFile

wheel, = Path("/build").glob("*.whl")
with ZipFile(wheel) as archive:
    for name in archive.namelist():
        if name in {
            "llama_cpp/_ctypes_extensions.py",
            "llama_cpp/llama_cpp.py",
            "llama_cpp/lib/libllama.so",
            "llama_cpp/lib/libggml-base.so.1",
            "llama_cpp/lib/libggml.so.1",
            "llama_cpp/lib/libggml-cpu.so.1",
        } or name.startswith("llama_cpp_python.libs/"):
            archive.extract(name, "/bindings")
    Path("/bindings/llama_cpp/LICENSE.md").write_bytes(
        archive.read("llama_cpp_python-0.3.38.dist-info/licenses/LICENSE.md")
    )
PY

FROM base
WORKDIR /app
COPY server/local_model/linux.lock /app/server/local_model/linux.lock
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: \
        --require-hashes -r /app/server/local_model/linux.lock \
    && python -m pip check \
    && install -d -m 0700 -o 10001 -g 10001 /run/moki \
    && install -d -m 0755 /app/.local/model/weights
COPY --from=bindings /bindings/ /usr/local/lib/python3.12/site-packages/
RUN --network=none python -IB -c "from llama_cpp import llama_cpp as lib; import gguf; lib.llama_backend_init(); lib.llama_backend_free()"
ENV HOME=/tmp TMPDIR=/tmp OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
COPY --chmod=0444 server/local_model/linux_cpu.py /usr/local/lib/python3.12/site-packages/moki_linux_cpu.py
COPY --chmod=0444 server/local_model/runtime.py server/local_model/weights.json /app/server/local_model/
RUN install -d -m 0755 /app/infraestrutura
COPY --chmod=0444 infraestrutura/peer.py /app/infraestrutura/peer.py
USER 10001:10001
RUN --network=none test -r /app/infraestrutura/peer.py && test -r /app/server/local_model/runtime.py
CMD ["python","-IB","/app/infraestrutura/peer.py","model"]
