from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class StrategyCodeValidationResult:
    """Validation result for generated strategy source code."""

    valid: bool
    syntax_ok: bool
    required_structure_ok: bool
    errors: list[str] = field(default_factory=list)


class StrategyCodeValidator:
    """Validate that generated strategy code is complete enough to persist."""

    REQUIRED_METHODS = {"on_start", "on_bar", "on_stop"}

    _CODE_FENCE_RE = re.compile(r"^```(?:python)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)

    def normalize(self, code: str) -> str:
        """Return plain Python source with surrounding markdown fences removed."""
        text = (code or "").strip()
        if not text:
            return ""
        match = self._CODE_FENCE_RE.match(text)
        if match:
            return match.group(1).strip()
        return text

    def validate(self, code: str) -> StrategyCodeValidationResult:
        text = self.normalize(code)
        if not text:
            return StrategyCodeValidationResult(
                valid=False,
                syntax_ok=False,
                required_structure_ok=False,
                errors=["strategy code is empty"],
            )

        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            location = f"line {exc.lineno}" if exc.lineno is not None else "unknown line"
            return StrategyCodeValidationResult(
                valid=False,
                syntax_ok=False,
                required_structure_ok=False,
                errors=[f"syntax error at {location}: {exc.msg}"],
            )

        config_classes: set[str] = set()
        strategy_methods: set[str] = set()
        strategy_class_found = False

        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue

            base_names = {self._base_name(base) for base in node.bases}
            if "StrategyConfig" in base_names:
                config_classes.add(node.name)

            if "Strategy" in base_names:
                strategy_class_found = True
                strategy_methods.update(
                    child.name
                    for child in node.body
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                )

        errors: list[str] = []
        if not config_classes:
            errors.append("missing StrategyConfig subclass")
        if not strategy_class_found:
            errors.append("missing Strategy subclass")
        else:
            missing_methods = sorted(self.REQUIRED_METHODS - strategy_methods)
            for method_name in missing_methods:
                errors.append(f"missing required method: {method_name}")

        required_structure_ok = not errors
        return StrategyCodeValidationResult(
            valid=required_structure_ok,
            syntax_ok=True,
            required_structure_ok=required_structure_ok,
            errors=errors,
        )

    @staticmethod
    def _base_name(base: ast.expr) -> str:
        if isinstance(base, ast.Name):
            return base.id
        if isinstance(base, ast.Attribute):
            return base.attr
        return ""
