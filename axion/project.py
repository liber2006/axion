"""Multi-file Axion project support.

A project is defined by a project.axion manifest file using INI/TOML-like syntax.
"""
from __future__ import annotations

import configparser
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .ast_nodes import AxModule, SpecModule, Ontology
from .ax_parser import parse_ax
from .spec_parser import parse_spec
from .ont_parser import parse_ont
from .transpiler import transpile
from .validator import validate


class ProjectError(Exception):
    pass


@dataclass
class ProjectManifest:
    name: str = "untitled"
    version: str = "0.1.0"
    entry: str = "main"
    std_ont: bool = True
    custom_onts: list[str] = field(default_factory=list)
    modules: dict[str, str] = field(default_factory=dict)   # name -> relative path
    specs: dict[str, str] = field(default_factory=dict)      # name -> relative path


def parse_manifest(source: str) -> ProjectManifest:
    """Parse a project.axion manifest file."""
    cp = configparser.ConfigParser()
    cp.read_string(source)

    m = ProjectManifest()

    if cp.has_section("project"):
        m.name = cp.get("project", "name", fallback=m.name)
        m.version = cp.get("project", "version", fallback=m.version)
        m.entry = cp.get("project", "entry", fallback=m.entry)

    if cp.has_section("ontology"):
        std_val = cp.get("ontology", "std", fallback="true")
        m.std_ont = std_val.lower() in ("true", "1", "yes")
        custom_val = cp.get("ontology", "custom", fallback="")
        if custom_val:
            # Parse list: ["a.ont", "b.ont"] or a.ont, b.ont
            custom_val = custom_val.strip().strip("[]")
            if custom_val:
                m.custom_onts = [
                    s.strip().strip('"').strip("'")
                    for s in custom_val.split(",")
                    if s.strip()
                ]

    if cp.has_section("modules"):
        for key, val in cp.items("modules"):
            m.modules[key] = val.strip().strip('"').strip("'")

    if cp.has_section("specs"):
        for key, val in cp.items("specs"):
            m.specs[key] = val.strip().strip('"').strip("'")

    return m


@dataclass
class ResolvedModule:
    name: str
    path: Path
    source: str = ""
    ast: Optional[AxModule] = None
    spec_path: Optional[Path] = None
    spec_source: str = ""
    spec_ast: Optional[SpecModule] = None


class Project:
    """Represents a loaded, multi-file Axion project."""

    def __init__(self, project_dir: str | Path):
        self.root = Path(project_dir).resolve()
        self.manifest_path = self.root / "project.axion"
        if not self.manifest_path.exists():
            raise ProjectError(f"No project.axion found in {self.root}")

        self.manifest = parse_manifest(self.manifest_path.read_text())
        self.modules: dict[str, ResolvedModule] = {}
        self.ontology: Ontology = Ontology()
        self.errors: list[str] = []

    def load(self) -> "Project":
        """Load and parse all project files."""
        self._load_ontologies()
        self._load_modules()
        return self

    def _load_ontologies(self):
        """Load standard and custom ontology files, merge into one."""
        if self.manifest.std_ont:
            std_path = Path(__file__).resolve().parent.parent / "stdlib" / "std.ont"
            if std_path.exists():
                std_ont = parse_ont(std_path.read_text())
                self.ontology.categories.update(std_ont.categories)

        for ont_rel in self.manifest.custom_onts:
            ont_path = self.root / ont_rel
            if not ont_path.exists():
                self.errors.append(f"Ontology file not found: {ont_path}")
                continue
            custom_ont = parse_ont(ont_path.read_text())
            # Merge: custom entries override std for same category.entry
            for cat_name, cat in custom_ont.categories.items():
                if cat_name not in self.ontology.categories:
                    self.ontology.categories[cat_name] = cat
                else:
                    self.ontology.categories[cat_name].entries.update(cat.entries)

    def _load_modules(self):
        """Load and parse all .ax module files and their specs."""
        for mod_name, mod_rel in self.manifest.modules.items():
            mod_path = self.root / mod_rel
            rm = ResolvedModule(name=mod_name, path=mod_path)

            if not mod_path.exists():
                self.errors.append(f"Module file not found: {mod_path}")
                self.modules[mod_name] = rm
                continue

            rm.source = mod_path.read_text()
            try:
                rm.ast = parse_ax(rm.source)
            except Exception as e:
                self.errors.append(f"Parse error in {mod_name} ({mod_path}): {e}")

            # Load matching spec if declared
            if mod_name in self.manifest.specs:
                spec_rel = self.manifest.specs[mod_name]
                spec_path = self.root / spec_rel
                rm.spec_path = spec_path
                if spec_path.exists():
                    rm.spec_source = spec_path.read_text()
                    try:
                        rm.spec_ast = parse_spec(rm.spec_source)
                    except Exception as e:
                        self.errors.append(f"Spec parse error in {mod_name}: {e}")
                else:
                    self.errors.append(f"Spec file not found: {spec_path}")

            self.modules[mod_name] = rm

    def validate(self) -> list[str]:
        """Validate all modules against their specs and ontology."""
        issues = list(self.errors)
        for mod_name, rm in self.modules.items():
            if rm.ast and rm.spec_ast:
                try:
                    result = validate(rm.ast, rm.spec_ast)
                    issues.extend(
                        f"[{mod_name}] ERROR: {e}" for e in result.errors
                    )
                    issues.extend(
                        f"[{mod_name}] WARN: {w}" for w in result.warnings
                    )
                except Exception as e:
                    issues.append(f"[{mod_name}] Validation error: {e}")
        return issues

    def transpile_single(self) -> str:
        """Transpile entire project into a single Python file."""
        parts: list[str] = []
        parts.append(f'"""Generated from Axion project: {self.manifest.name} v{self.manifest.version}"""')
        parts.append("")

        # Collect imports needed
        parts.append("import json, os, sys, time")
        parts.append("")

        # Transpile non-entry modules first
        entry = self.manifest.entry
        for mod_name, rm in self.modules.items():
            if mod_name == entry:
                continue
            if rm.ast:
                code = transpile(rm.ast, rm.spec_ast, self.ontology)
                parts.append(f"# ── module: {mod_name} ──")
                parts.append(code)
                parts.append("")

        # Transpile entry module last
        if entry in self.modules:
            rm = self.modules[entry]
            if rm.ast:
                code = transpile(rm.ast, rm.spec_ast, self.ontology)
                parts.append(f"# ── module: {entry} (entry) ──")
                parts.append(code)

        return "\n".join(parts)

    def transpile_multi(self, out_dir: str | Path) -> dict[str, Path]:
        """Transpile project into a directory of Python files."""
        out = Path(out_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        result: dict[str, Path] = {}

        for mod_name, rm in self.modules.items():
            if not rm.ast:
                continue
            code = transpile(rm.ast, rm.spec_ast, self.ontology)
            out_file = out / f"{mod_name}.py"
            out_file.write_text(code)
            result[mod_name] = out_file

        # Write __init__.py
        init_path = out / "__init__.py"
        init_path.write_text(
            f'"""Generated from Axion project: {self.manifest.name}"""\n'
        )
        result["__init__"] = init_path

        return result


def load_project(project_dir: str | Path) -> Project:
    """Convenience: load a project from a directory."""
    return Project(project_dir).load()
