"""Validate that an AxModule satisfies a SpecModule."""
from __future__ import annotations

from dataclasses import dataclass, field

from .ast_nodes import AxModule, SpecModule, expand_type


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def summary(self) -> str:
        lines: list[str] = []
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            for e in self.errors:
                lines.append(f"  - {e}")
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            for w in self.warnings:
                lines.append(f"  - {w}")
        if self.ok and not self.warnings:
            lines.append("Validation passed: all spec requirements satisfied.")
        elif self.ok:
            lines.append("Validation passed with warnings.")
        else:
            lines.append(f"Validation failed: {len(self.errors)} error(s).")
        return "\n".join(lines)


# Mapping from spec type names to compact type equivalents
_SPEC_TYPE_NORMALIZE = {
    "str": "str",
    "string": "str",
    "int": "int",
    "i64": "int",
    "i32": "int",
    "float": "float",
    "f64": "float",
    "f32": "float",
    "bool": "bool",
    "void": "None",
    "none": "None",
    "dict": "dict",
    "list": "list",
}


def _normalize_type(t: str) -> str:
    """Normalize a type name for comparison."""
    return _SPEC_TYPE_NORMALIZE.get(t.lower(), t.lower())


def validate(ax: AxModule, spec: SpecModule) -> ValidationResult:
    """Validate an AxModule against a SpecModule."""
    result = ValidationResult()

    # Check all spec functions have implementations
    for ref, spec_fn in spec.functions.items():
        if ref not in ax.functions:
            result.errors.append(
                f"@{ref}: spec declares '{spec_fn.name}' but no implementation found in .ax"
            )
            continue

        ax_fn = ax.functions[ref]

        # Check parameter count
        spec_count = len(spec_fn.params)
        ax_count = len(ax_fn.param_types)
        if spec_count != ax_count:
            result.errors.append(
                f"@{ref}: spec declares {spec_count} param(s) "
                f"but .ax has {ax_count}"
            )

        # Check parameter types where both exist
        for i, spec_param in enumerate(spec_fn.params):
            if i >= ax_count:
                break
            ax_type = _normalize_type(expand_type(ax_fn.param_types[i]))
            spec_type = _normalize_type(spec_param.type)
            if ax_type != spec_type:
                result.warnings.append(
                    f"@{ref}: param '{spec_param.name}' type mismatch: "
                    f"spec={spec_param.type}, ax={expand_type(ax_fn.param_types[i])}"
                )

        # Check return type
        ax_ret = _normalize_type(expand_type(ax_fn.return_type))
        spec_ret = _normalize_type(spec_fn.return_type)
        if ax_ret != spec_ret:
            result.warnings.append(
                f"@{ref}: return type mismatch: "
                f"spec={spec_fn.return_type}, ax={expand_type(ax_fn.return_type)}"
            )

    # Check for extra implementations not in spec
    for ref in ax.functions:
        if ref not in spec.functions:
            result.warnings.append(
                f"@{ref}: implementation exists but not declared in spec"
            )

    # Validate struct field counts against spec struct defs (if spec has them)
    # Validate imports resolve to known modules
    for imp in ax.imports:
        try:
            __import__(imp.module)
        except ImportError:
            result.warnings.append(
                f"import '{imp.module}': module not found (may be available at runtime)"
            )

    return result
