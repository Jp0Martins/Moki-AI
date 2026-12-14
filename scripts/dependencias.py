"""Inventário de distribuições a partir dos ambientes instalados, sem acessar a rede."""

from importlib import metadata
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = [
    "# Licenças e dependências",
    "",
    "Inventário dos ambientes locais e do lock da interface. O lock inclui pacotes opcionais para outras plataformas. Os termos dos fornecedores prevalecem. Antes de redistribuir, confira avisos, direitos da arte e componentes dos binários na plataforma de destino.",
    "",
]
for title, folder in [("API e testes", ".venv"), ("Inferência MLX", ".local/model/venv")]:
    path = root / folder / "lib/python3.12/site-packages"
    if not path.exists():
        raise SystemExit("Instale o ambiente primeiro.")
    out.extend(
        ["## " + title, "", "| Distribuição | Versão | Licença declarada |", "|---|---|---|"]
    )
    for dist in sorted(
        metadata.distributions(path=[str(path)]), key=lambda x: x.name.casefold()
    ):
        item = dist.metadata
        license_ = (
            item.get("License-Expression")
            or item.get("License")
            or next(
                (
                    s.split(" :: ")[-1]
                    for s in item.get_all("Classifier", [])
                    if s.startswith("License ::") and not s.endswith("Approved")
                ),
                "Consultar pacote",
            )
        )
        license_ = license_.splitlines()[0].replace("|", "/")[:96]
        out.append(
            f"| [{dist.name}](https://pypi.org/project/{dist.name}/{dist.version}/) | {dist.version} | {license_} |"
        )
    out.append("")
out.extend(
    [
        "## Interface e validação em navegador",
        "",
        "| Pacote | Versão | Licença declarada |",
        "|---|---|---|",
    ]
)
for key, item in json.loads((root / "web/package-lock.json").read_text())["packages"].items():
    if key:
        name = key.split("node_modules/")[-1]
        out.append(
            f"| [{name}](https://www.npmjs.com/package/{name}) | {item['version']} | {item.get('license', 'Consultar pacote')} |"
        )
(root / "docs/research/dependencias.md").write_text("\n".join(out) + "\n")
