"""A distribuição de fontes não carrega o estado da instalação."""

import pytest

from scripts import verificar


@pytest.mark.parametrize(
    "path",
    [
        ".data/moki.sqlite3",
        "server/.env.local",
        "web/dist/assets/main.js",
        "docs/backups/registro.bin",
        "scripts/sub/chave.pem",
        "tests/../arquivo",
        "/data",
        "images-1.jpg",
        ".local/keychain",
        "docs/arquivo.docx",
        "web/node_modules/a.js",
    ],
)
def test_private_paths(path):
    with pytest.raises(SystemExit):
        verificar.check(path, b"conteudo")


@pytest.mark.parametrize(
    "value",
    [
        b"sk-" + b"x" * 30,
        b"#token=" + b"z" * 43,
        b"-----BEGIN " + b"PRIVATE KEY-----",
    ],
)
def test_sensitive_content_never_printed(value):
    with pytest.raises(SystemExit) as exc:
        verificar.check("web/src/test.js", value)
    assert value.decode() not in str(exc.value)


def test_package_files_are_immutable(tmp_path):
    target = tmp_path / "package.sha256"
    verificar.publish(target, b"original")
    inode = target.stat().st_ino
    verificar.publish(target, b"original")
    assert target.stat().st_ino == inode
    with pytest.raises(SystemExit):
        verificar.publish(target, b"outro")
    assert target.read_bytes() == b"original"
    for f in (target, tmp_path / "absent"):
        link = tmp_path / ("link-" + f.name)
        link.symlink_to(f)
        with pytest.raises(SystemExit):
            verificar.publish(link, b"original")
    assert not (tmp_path / "absent").exists()
