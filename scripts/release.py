"""Проверка версии и подготовка файлов выпуска. Только стандартная библиотека."""

import argparse
import hashlib
import json
import re
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
EDITIONS = ("personal", "enterprise")


def release_metadata(root: Path, repository: str, tag: str | None = None) -> dict[str, str]:
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    version = project["version"]
    if project["name"] != "busyer" or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Проверь имя busyer и версию вида 2026.0.1 в pyproject.toml")
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Тег {tag} не совпадает с версией проекта: нужен v{version}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Репозиторий должен иметь вид owner/repository")
    notes = root / "docs" / "releases" / f"{version}.md"
    if not notes.is_file():
        raise ValueError(f"Добавь описание выпуска: {notes.relative_to(root)}")
    for edition in EDITIONS:
        for filename in ("compose.yaml", "compose.build.yaml"):
            path = root / "deployment" / edition / filename
            if f"${{BUSYER_VERSION:-{version}}}-{edition}" not in path.read_text():
                raise ValueError(f"Обнови версию по умолчанию в {path.relative_to(root)}")
    dockerfile = (root / "deployment" / "Dockerfile").read_text()
    if f'org.opencontainers.image.version="{version}"' not in dockerfile:
        raise ValueError("Обнови метку версии в deployment/Dockerfile")
    return {
        "version": version,
        "image": f"ghcr.io/{repository.lower()}",
        "notes": str(notes.relative_to(root)),
    }


def check_existing_releases(releases: list[dict], tag: str) -> bool:
    for release in releases:
        if release["tagName"] == tag:
            if not release["isDraft"]:
                raise ValueError("Версия уже опубликована. Для изменений выпусти новый номер.")
            return True
    return False


def build_assets(root: Path, output: Path, repository: str) -> list[Path]:
    metadata = release_metadata(root, repository)
    version = metadata["version"]
    artifacts = [
        output / f"busyer-{version}.tar.gz",
        output / f"busyer-{version}-py3-none-any.whl",
    ]
    if not all(path.is_file() for path in artifacts):
        raise ValueError("Сначала собери пакет: uv build --out-dir dist")
    for edition in EDITIONS:
        folder = root / "deployment" / edition
        archive = output / f"busyer-{version}-{edition}.zip"
        # Явный список: локальные .env, пароли и данные не попадут в установщик.
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            compose = (folder / "compose.yaml").read_text().replace(
                "ghcr.io/introspace/busyer", metadata["image"]
            )
            bundle.writestr("compose.yaml", compose)
            bundle.write(folder / "README.md", "README.md")
            bundle.write(root / "LICENSE", "LICENSE")
            bundle.write(root / "NOTICE", "NOTICE")
            if edition == "enterprise":
                bundle.write(folder / ".env.example", ".env.example")
        artifacts.append(archive)
    checksums = output / "SHA256SUMS"
    lines = []
    for path in sorted(artifacts):
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        lines.append(f"{digest}  {path.name}\n")
    checksums.write_text("".join(lines))
    return [*artifacts, checksums]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["metadata", "assets"])
    parser.add_argument("--repository", default="IntroSpace/busyer")
    parser.add_argument("--tag")
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--existing-releases", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        metadata = release_metadata(ROOT, args.repository, args.tag)
        if args.existing_releases:
            if not args.tag:
                parser.error("--existing-releases требует --tag")
            releases = json.loads(args.existing_releases.read_text())
            metadata["has_draft"] = str(check_existing_releases(releases, args.tag)).lower()
        if args.command == "metadata":
            print(json.dumps(metadata))
            if args.github_output:
                with args.github_output.open("a") as output:
                    for key, value in metadata.items():
                        output.write(f"{key}={value}\n")
        else:
            for artifact in build_assets(ROOT, args.output, args.repository):
                print(artifact)
    except (ValueError, FileNotFoundError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
