"""QA Toolkit package."""

from __future__ import annotations

# 版本单一来源：与 pyproject.toml 的 [project] version 保持一致（#589）。
# tests/test_versioning.py 断言两者相等，防止漂移。
__version__ = "1.7.5"

__all__ = ["__version__"]
