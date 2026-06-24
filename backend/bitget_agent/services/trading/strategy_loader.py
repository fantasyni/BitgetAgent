"""Dynamic strategy script compilation and loading.

Compiles user-provided or LLM-generated Python strategy code into an
importable module, validates it against NautilusTrader's Strategy base class.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path
from typing import Any

import structlog

from bitget_agent.services.trading.types import StrategySpec

logger = structlog.get_logger(__name__)


class StrategyLoadError(Exception):
    """Raised when a strategy cannot be loaded or compiled."""


class StrategyLoader:
    """Dynamically loads strategy classes from Python source code.

    Usage:
        loader = StrategyLoader()
        strategy_class = loader.load(strategy_code, "MyStrategy")
        strategy_instance = strategy_class(config)
    """

    def __init__(self, cache_dir: Path | None = None) -> None:
        self._cache_dir = cache_dir or Path(tempfile.gettempdir()) / "bitgetagent_strategies"
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._loaded_modules: dict[str, Any] = {}

    def load(self, strategy_code: str, class_name: str) -> type:
        """Compile and load a strategy class from source code.

        Args:
            strategy_code: Complete Python source code for the strategy.
            class_name: Name of the Strategy subclass to extract.

        Returns:
            The strategy class (a subclass of nautilus_trader.trading.strategy.Strategy).

        Raises:
            StrategyLoadError: If compilation or import fails.
        """
        # Generate a unique module name based on code hash
        code_hash = hashlib.sha256(strategy_code.encode()).hexdigest()[:12]
        module_name = f"bitgetagent_strategy_{code_hash}"

        # Check cache
        if module_name in self._loaded_modules:
            return self._extract_class(self._loaded_modules[module_name], class_name)

        # Validate required imports
        if "nautilus_trader" not in strategy_code:
            raise StrategyLoadError("Strategy code must import from nautilus_trader")
        if "class " + class_name not in strategy_code:
            raise StrategyLoadError(
                f"Strategy class '{class_name}' not found in code"
            )

        try:
            # Write to a temp file
            file_path = self._cache_dir / f"{module_name}.py"
            file_path.write_text(strategy_code, encoding="utf-8")

            # Compile
            compiled = compile(strategy_code, str(file_path), "exec")
            if compiled is None:
                raise StrategyLoadError("Compilation returned None")

            # Create module
            spec = importlib.util.spec_from_loader(
                module_name,
                loader=None,
                origin=str(file_path),
            )
            if spec is None:
                raise StrategyLoadError("Could not create module spec")

            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module

            # Execute
            exec(compiled, module.__dict__)

            self._loaded_modules[module_name] = module
            logger.info("Strategy loaded", module=module_name, class_name=class_name)

            return self._extract_class(module, class_name)

        except (SyntaxError, ImportError) as e:
            raise StrategyLoadError(f"Strategy compilation failed: {e}") from e
        except Exception as e:
            raise StrategyLoadError(f"Unexpected error loading strategy: {e}") from e

    def _extract_class(self, module: Any, class_name: str) -> type:
        """Extract and validate a strategy class from a module."""
        strategy_class = getattr(module, class_name, None)
        if strategy_class is None:
            raise StrategyLoadError(
                f"Class '{class_name}' not found in loaded module"
            )
        if not isinstance(strategy_class, type):
            raise StrategyLoadError(
                f"'{class_name}' is not a class (got {type(strategy_class)})"
            )

        # Validate it has required NautilusTrader Strategy interface
        required_methods = ["on_start", "on_bar", "on_stop"]
        for method in required_methods:
            if not hasattr(strategy_class, method):
                raise StrategyLoadError(
                    f"Strategy class '{class_name}' missing required method: {method}"
                )

        return strategy_class

    def validate_dimensions(self, spec: StrategySpec) -> list[str]:
        """Validate that a StrategySpec has all required dimensions.

        Returns:
            List of missing dimension names (empty = complete).
        """
        missing: list[str] = []

        dims = spec.dimensions
        if not dims.perception:
            missing.append("perception")
        if not dims.decision:
            missing.append("decision")
        if not dims.execution:
            missing.append("execution")
        if not dims.risk:
            missing.append("risk")

        return missing

    def clear_cache(self) -> None:
        """Clear the loaded module cache."""
        self._loaded_modules.clear()
        # Optionally clean up temp files
        for f in self._cache_dir.glob("bitgetagent_strategy_*.py"):
            try:
                f.unlink()
            except OSError:
                pass
