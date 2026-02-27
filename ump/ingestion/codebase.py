from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ump.core.memory_store import MemoryStore
from ump.core.models import MemoryEntry
from ump.core.structured_store import StructuredStore

_LANGUAGE_MARKERS: list[tuple[str, str]] = [
    ("pyproject.toml", "Python"),
    ("setup.py", "Python"),
    ("setup.cfg", "Python"),
    ("requirements.txt", "Python"),
    ("package.json", "JavaScript/TypeScript"),
    ("Cargo.toml", "Rust"),
    ("go.mod", "Go"),
    ("pom.xml", "Java"),
    ("build.gradle", "Java"),
    ("build.gradle.kts", "Kotlin"),
    ("*.csproj", "C#"),
    ("*.fsproj", "F#"),
    ("Gemfile", "Ruby"),
    ("composer.json", "PHP"),
    ("mix.exs", "Elixir"),
    ("pubspec.yaml", "Dart"),
]

_FRAMEWORK_SIGNALS: list[tuple[str, str, str]] = [
    # (file, key_pattern, framework_name)
    ("pyproject.toml", r"fastapi", "FastAPI"),
    ("pyproject.toml", r"django", "Django"),
    ("pyproject.toml", r"flask", "Flask"),
    ("pyproject.toml", r"starlette", "Starlette"),
    ("pyproject.toml", r"litestar", "Litestar"),
    ("requirements.txt", r"fastapi", "FastAPI"),
    ("requirements.txt", r"django", "Django"),
    ("requirements.txt", r"flask", "Flask"),
    ("package.json", r'"next"', "Next.js"),
    ("package.json", r'"react"', "React"),
    ("package.json", r'"vue"', "Vue"),
    ("package.json", r'"svelte"', "Svelte"),
    ("package.json", r'"express"', "Express"),
    ("package.json", r'"nuxt"', "Nuxt"),
    ("package.json", r'"astro"', "Astro"),
    ("Cargo.toml", r"actix-web", "Actix Web"),
    ("Cargo.toml", r"axum", "Axum"),
    ("Cargo.toml", r"rocket", "Rocket"),
]

_CONFIG_FILES = [
    ".env.example",
    ".env.sample",
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    ".dockerignore",
    "Makefile",
    ".github/workflows",
    "k8s",
    "helm",
    "terraform",
    ".pre-commit-config.yaml",
    "pyproject.toml",
    "eslint.config.js",
    ".eslintrc.json",
    "tsconfig.json",
]


class CodebaseScanner:
    def __init__(self, memory_store: MemoryStore, structured_store: StructuredStore) -> None:
        self._memory = memory_store
        self._structured = structured_store

    def scan(self, project_path: str, project_id: str) -> dict[str, Any]:
        root = Path(project_path)
        ignored = self._load_gitignore(project_path)

        languages = self._detect_languages(project_path)
        frameworks = self._detect_frameworks(project_path)
        description = self._read_readme(project_path)
        dependencies = self._extract_dependencies(project_path)

        conventions = self._collect_config_conventions(root, ignored)

        self._structured.update_project(
            project_id,
            languages=languages,
            frameworks=frameworks,
            description=description,
            conventions=conventions,
        )

        memories_created = 0

        if languages or frameworks:
            content_parts = []
            if languages:
                content_parts.append(f"Languages: {', '.join(languages)}.")
            if frameworks:
                content_parts.append(f"Frameworks: {', '.join(frameworks)}.")
            if description:
                content_parts.append(f"Description: {description}")

            self._memory.add(MemoryEntry(
                content=" ".join(content_parts),
                entry_type="convention",
                project_id=project_id,
                source="codebase_scan",
                tags=["scan", "stack"],
            ))
            memories_created += 1

        if dependencies:
            self._memory.add(MemoryEntry(
                content=f"Project dependencies: {', '.join(dependencies[:50])}.",
                entry_type="convention",
                project_id=project_id,
                source="codebase_scan",
                tags=["scan", "dependencies"],
            ))
            memories_created += 1

        for label, files in conventions.items():
            detail = files if isinstance(files, str) else ", ".join(files)
            self._memory.add(MemoryEntry(
                content=f"Config convention — {label}: {detail}",
                entry_type="convention",
                project_id=project_id,
                source="codebase_scan",
                tags=["scan", "config"],
            ))
            memories_created += 1

        return {
            "languages": languages,
            "frameworks": frameworks,
            "dependencies_count": len(dependencies),
            "memories_created": memories_created,
        }

    def _detect_languages(self, project_path: str) -> list[str]:
        root = Path(project_path)
        found: list[str] = []
        seen: set[str] = set()

        for marker, language in _LANGUAGE_MARKERS:
            if language in seen:
                continue
            if "*" in marker:
                if any(root.rglob(marker)):
                    found.append(language)
                    seen.add(language)
            else:
                if (root / marker).exists():
                    found.append(language)
                    seen.add(language)

        return found

    def _detect_frameworks(self, project_path: str) -> list[str]:
        root = Path(project_path)
        found: list[str] = []
        seen: set[str] = set()

        for filename, pattern, framework in _FRAMEWORK_SIGNALS:
            if framework in seen:
                continue
            candidate = root / filename
            if not candidate.exists():
                continue
            try:
                text = candidate.read_text(encoding="utf-8", errors="ignore").lower()
            except OSError:
                continue
            if re.search(pattern.lower(), text):
                found.append(framework)
                seen.add(framework)

        return found

    def _read_readme(self, project_path: str) -> str:
        root = Path(project_path)
        for name in ("README.md", "README.rst", "README.txt", "README"):
            candidate = root / name
            if candidate.exists():
                try:
                    return candidate.read_text(encoding="utf-8", errors="ignore")[:500].strip()
                except OSError:
                    continue
        return ""

    def _extract_dependencies(self, project_path: str) -> list[str]:
        root = Path(project_path)
        deps: list[str] = []

        pyproject = root / "pyproject.toml"
        if pyproject.exists():
            deps.extend(_parse_pyproject_deps(pyproject))
            if deps:
                return deps

        requirements = root / "requirements.txt"
        if requirements.exists():
            deps.extend(_parse_requirements(requirements))
            if deps:
                return deps

        package_json = root / "package.json"
        if package_json.exists():
            deps.extend(_parse_package_json_deps(package_json))

        cargo_toml = root / "Cargo.toml"
        if cargo_toml.exists() and not deps:
            deps.extend(_parse_cargo_deps(cargo_toml))

        return deps

    def _load_gitignore(self, project_path: str) -> set[str]:
        root = Path(project_path)
        gitignore = root / ".gitignore"
        patterns: set[str] = set()

        if not gitignore.exists():
            return patterns

        try:
            text = gitignore.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return patterns

        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.add(line.lstrip("/"))

        return patterns

    def _collect_config_conventions(
        self, root: Path, ignored: set[str]
    ) -> dict[str, Any]:
        conventions: dict[str, Any] = {}
        present: list[str] = []

        for name in _CONFIG_FILES:
            candidate = root / name
            if candidate.exists() and name not in ignored:
                present.append(name)

        if present:
            conventions["config_files"] = present

        return conventions


# ---------------------------------------------------------------------------
# File-format specific parsers
# ---------------------------------------------------------------------------

def _parse_pyproject_deps(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    # Grab the [project] dependencies array via simple regex (avoids tomllib
    # version constraints for Python < 3.11 compatibility with tomllib stdlib)
    deps: list[str] = []
    in_deps = False
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^\[project\]", stripped):
            in_deps = False
        if re.match(r"^dependencies\s*=\s*\[", stripped):
            in_deps = True
            # Same-line entries
            inline = re.findall(r'"([^"]+)"', stripped)
            deps.extend(_normalize_dep(d) for d in inline)
            if "]" in stripped:
                in_deps = False
            continue
        if in_deps:
            if "]" in stripped:
                in_deps = False
                break
            match = re.search(r'"([^"]+)"', stripped)
            if match:
                deps.append(_normalize_dep(match.group(1)))

    return [d for d in deps if d]


def _parse_requirements(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []

    deps: list[str] = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        name = re.split(r"[>=<!;\[@ ]", line)[0].strip()
        if name:
            deps.append(name)
    return deps


def _parse_package_json_deps(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, json.JSONDecodeError):
        return []

    deps: list[str] = []
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        deps.extend(data.get(section, {}).keys())
    return deps


def _parse_cargo_deps(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    in_deps = False
    deps: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^\[dependencies\]", stripped):
            in_deps = True
            continue
        if in_deps:
            if stripped.startswith("["):
                break
            match = re.match(r'^(\w[\w-]*)\s*=', stripped)
            if match:
                deps.append(match.group(1))
    return deps


def _normalize_dep(dep: str) -> str:
    return re.split(r"[>=<!;\[@ ]", dep)[0].strip()
