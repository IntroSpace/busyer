import hashlib
import runpy
import shutil
import tomllib
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).parents[1]
TOOLS = runpy.run_path(str(ROOT / "scripts" / "release.py"))


@pytest.fixture
def release_project(tmp_path):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    files = ["pyproject.toml", "LICENSE", "NOTICE", "deployment/Dockerfile"]
    files.append(f"docs/releases/{version}.md")
    for edition in ("personal", "enterprise"):
        files.extend(
            f"deployment/{edition}/{name}"
            for name in ("compose.yaml", "compose.build.yaml", "README.md")
        )
    files.append("deployment/enterprise/.env.example")
    for name in files:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    return tmp_path, version


def test_release_tag_and_image_address(release_project):
    root, version = release_project
    metadata = TOOLS["release_metadata"](root, "IntroSpace/busyer", f"v{version}")
    assert metadata["version"] == version
    assert metadata["image"] == "ghcr.io/introspace/busyer"
    with pytest.raises(ValueError, match="не совпадает"):
        TOOLS["release_metadata"](root, "IntroSpace/busyer", "v9999.0.0")
    with pytest.raises(ValueError, match="owner/repository"):
        TOOLS["release_metadata"](root, "invalid\nrepository")


def test_published_release_cannot_be_replaced():
    check = TOOLS["check_existing_releases"]
    with pytest.raises(ValueError, match="уже опубликована"):
        check([{"tagName": "v2026.0.1", "isDraft": False}], "v2026.0.1")
    assert check([{"tagName": "v2026.0.1", "isDraft": True}], "v2026.0.1")
    assert not check([], "v2026.0.1")


def test_installation_bundles_exclude_local_files_and_have_valid_checksums(release_project):
    root, version = release_project
    (root / "deployment" / "enterprise" / ".env").write_text("POSTGRES_PASSWORD=local-only")
    output = root / "dist"
    output.mkdir()
    # Содержимое Python-пакетов собирает uv; здесь проверяем упаковку и контрольные суммы.
    (output / f"busyer-{version}.tar.gz").write_bytes(b"source-distribution")
    (output / f"busyer-{version}-py3-none-any.whl").write_bytes(b"wheel")
    artifacts = TOOLS["build_assets"](root, output, "Example/Busyer")
    for edition in ("personal", "enterprise"):
        with ZipFile(output / f"busyer-{version}-{edition}.zip") as archive:
            assert ".env" not in archive.namelist()
            assert "compose.build.yaml" not in archive.namelist()
            assert "ghcr.io/example/busyer" in archive.read("compose.yaml").decode()
            assert "build:" not in archive.read("compose.yaml").decode()
            assert archive.read("LICENSE") == (root / "LICENSE").read_bytes()
            assert archive.read("NOTICE") == (root / "NOTICE").read_bytes()
            assert (".env.example" in archive.namelist()) == (edition == "enterprise")
    lines = (output / "SHA256SUMS").read_text().splitlines()
    assert len(artifacts) == 5 and len(lines) == 4
    for line in lines:
        digest, name = line.split("  ")
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
