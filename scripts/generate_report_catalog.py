#!/usr/bin/env python3
"""Generate the public project-report catalog from tracked workspace files."""

from __future__ import annotations

import hashlib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_ROOT = PROJECT_ROOT / "项目报告"
CATALOG_PATH = REPORT_ROOT / "REPORT_CATALOG.md"
MACRO_DIRECTORY = "项目总览与计划"


def sha256_prefix(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest[:12].upper()


def ordered_categories() -> list[Path]:
    directories = [path for path in REPORT_ROOT.iterdir() if path.is_dir()]
    macro = [path for path in directories if path.name == MACRO_DIRECTORY]
    months = sorted(
        (path for path in directories if path.name != MACRO_DIRECTORY),
        key=lambda path: path.name,
        reverse=True,
    )
    return macro + months


def report_files(directory: Path) -> list[Path]:
    return sorted(
        (path for path in directory.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(REPORT_ROOT).as_posix(),
    )


def linked_name(path: Path) -> str:
    return path.name.replace("|", "\\|")


def build_catalog() -> tuple[str, int]:
    grouped = [(category, report_files(category)) for category in ordered_categories()]
    total = sum(len(files) for _, files in grouped)
    lines = [
        "# 项目报告全量目录",
        "",
        "> 生成方式：运行 `python scripts/generate_report_catalog.py`。",
        ">",
        "> 收录方式：收录 `项目报告/` 下各分类目录中的全部文件，不按名称、主题或格式筛选。",
        f"> 收录数量：{total} 份。保留策略：全部保留。",
        "",
        "## 分类统计",
        "",
        "| 分类 | 数量 | 保留数量 |",
        "|---|---:|---:|",
    ]
    for category, files in grouped:
        lines.append(f"| {category.name} | {len(files)} | {len(files)} |")

    for category, files in grouped:
        lines.extend(
            [
                "",
                f"## {category.name}",
                "",
                "| 报告 | 保留状态 | SHA256（前 12 位） |",
                "|---|---|---|",
            ]
        )
        for path in files:
            relative = path.relative_to(REPORT_ROOT).as_posix()
            lines.append(
                f"| [{linked_name(path)}](<{relative}>) | 保留 | {sha256_prefix(path)} |"
            )

    lines.append("")
    return "\n".join(lines), total


def main() -> None:
    catalog, total = build_catalog()
    CATALOG_PATH.write_text(catalog, encoding="utf-8", newline="\n")
    print(f"Wrote {CATALOG_PATH.relative_to(PROJECT_ROOT)} with {total} files")


if __name__ == "__main__":
    main()
