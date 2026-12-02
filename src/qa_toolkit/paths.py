"""运行时路径的单一来源。

源码检出运行时，``PROJECT_ROOT`` 是仓库根目录；但用 ``pip install .`` 把包装进
site-packages 后，``SRC_DIR.parent`` 会指向解释器目录（例如
``/usr/local/lib/python3.12``），那里对非 root 用户只读，且 assets / workspace
本来也不该落在解释器目录里。容器里通过 ``QA_TOOLKIT_ROOT`` 显式指向可写的
``/app``，其余场景保持原有推导不变。
"""
from __future__ import annotations

import os
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent

# QA_TOOLKIT_ROOT 让「包安装位置」与「运行时数据位置」解耦。容器镜像用它指向
# /app（COPY --chown 后对 app 用户可写）；不设置时行为与旧版完全一致。
_ENV_ROOT = os.environ.get("QA_TOOLKIT_ROOT", "").strip()
PROJECT_ROOT = Path(_ENV_ROOT).resolve() if _ENV_ROOT else SRC_DIR.parent

ASSETS_DIR = PROJECT_ROOT / "assets"
BIN_DIR = ASSETS_DIR / "bin"
FONTS_DIR = ASSETS_DIR / "fonts"
IMAGES_DIR = ASSETS_DIR / "images"

EXAMPLES_DIR = PROJECT_ROOT / "examples"
WORKSPACE_DIR = PROJECT_ROOT / "workspace"
UPLOADS_DIR = WORKSPACE_DIR / "uploads"
API_CASES_DIR = WORKSPACE_DIR / "api_cases"
REPORTS_DIR = WORKSPACE_DIR / "reports"
FEEDBACK_DIR = WORKSPACE_DIR / "feedback"
FEEDBACK_DB_PATH = FEEDBACK_DIR / "feedback.sqlite3"

# 只保存常量名，不冻结值：ensure_directories() 每次从 globals() 动态取，
# 这样 monkeypatch.setattr(paths, "XXX_DIR", ...) 仍然生效（现有回归测试依赖）。
_RUNTIME_DIR_NAMES = (
    "ASSETS_DIR",
    "BIN_DIR",
    "FONTS_DIR",
    "IMAGES_DIR",
    "EXAMPLES_DIR",
    "WORKSPACE_DIR",
    "UPLOADS_DIR",
    "API_CASES_DIR",
    "REPORTS_DIR",
    "FEEDBACK_DIR",
)


def ensure_directories() -> None:
    """尽力创建运行时目录；只读文件系统不阻断导入。

    包被装进只读的 site-packages 时，import 阶段不能因为 mkdir 失败就让整个
    CLI 崩掉——真正需要写文件的命令会在写入时给出明确错误。需要落盘的场景
    （容器 / 只读安装）请设置 ``QA_TOOLKIT_ROOT`` 指向可写目录。
    """
    namespace = globals()
    for name in _RUNTIME_DIR_NAMES:
        directory = namespace.get(name)
        if not isinstance(directory, Path):
            continue
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            # 目录不存在且不可创建：保留常量，交由具体写入方报错。
            continue


# 任何模块导入 paths 时即完成目录初始化；但初始化是「尽力而为」，只读环境
# 不再导致 ImportError / PermissionError。
ensure_directories()
