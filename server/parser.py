"""Filho sem rede. Uma entrada por processo, sem acesso ao banco ou Chaves."""

import base64
import json
import resource
import sys

resource.setrlimit(resource.RLIMIT_CPU, (7, 8))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
sys.path.insert(0, sys.argv[1])
from capabilities.extractors import extract
from capabilities.policy import Invalid


def run():
    request = json.loads(sys.stdin.buffer.read(6_000_000))
    if request["action"] == "extract":
        return extract(request["name"], base64.b64decode(request["data"], validate=True))
    if request["action"] == "page":
        from capabilities.page import article

        return article(
            base64.b64decode(request["data"], validate=True),
            request["mime"],
            request["charset"],
        )
    if request["action"] == "compare":
        from capabilities.compare import compare

        return compare(request["records"])
    if request["action"] == "hygiene":
        from capabilities.hygiene import hygiene

        return hygiene(request["name"], base64.b64decode(request["data"], validate=True))
    if request["action"] == "analyze":
        from capabilities import analyze

        return analyze(request["kind"], request["name"], request["text"], request["goal"])
    raise Invalid("Ação desconhecida.")


try:
    print(json.dumps({"result": run()}, ensure_ascii=False))
except Invalid as e:
    print(json.dumps({"error": str(e)}))
except Exception:
    print(json.dumps({"error": "Não foi possível processar o documento com segurança."}))
