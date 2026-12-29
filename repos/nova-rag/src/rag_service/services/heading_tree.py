# 2026-12-18
"""标题层级树 —— 把扁平的章节标题还原成父子关系，生成目录与章节路径。

为什么要这个模块：
    heading 切块只记录了"当前标题字符串"，不知道章节的层级关系（第一章下面有 1.1）。
    这里从标题文本解析层级，构建树结构，输出 TOC 与"章 > 节 > 小节"路径，
    让切块带上真实的层级语义，便于按目录导航和按章节过滤。

支持的标题写法：
    markdown:  "# 标题" / "## 标题"（# 数量即层级）
    中文:     "第一章 概述" / "1.2.3 详情"
    数字:     "2.1 系统设计"

Example:
    >>> tree = build_heading_tree(["第一章 调度", "1.1 概述", "第二章 匹配"])
    >>> generate_toc(tree)
    '  - 第一章 调度\\n    - 1.1 概述\\n  - 第二章 匹配'
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class HeadingNode:
    """标题树节点。

    Attributes:
        title: 标题文本（去掉编号前的标记，如去掉 ##）。
        level: 层级，从 1 开始。
        children: 子标题列表。
        parent: 父节点标题，根节点为 None。
        line_no: 在原文中的行号，便于溯源。
        chunk_indices: 归属于该章节的切块编号。
    """

    title: str
    level: int
    line_no: int = 0
    parent: Optional[str] = None
    children: list["HeadingNode"] = None  # type: ignore[assignment]
    chunk_indices: list[int] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.children is None:
            self.children = []
        if self.chunk_indices is None:
            self.chunk_indices = []

    def add_child(self, node: "HeadingNode") -> None:
        node.parent = self.title
        self.children.append(node)

    def is_leaf(self) -> bool:
        return not self.children

    def path(self) -> str:
        """返回从根到本节点的章节路径，如 '第一章 > 1.1 概述'。"""
        parts = [self.title]
        parent = self.parent
        seen = {self.title}
        while parent and parent not in seen:
            seen.add(parent)
            parts.append(parent)
            parent = None  # 简化：仅保留直接父（完整链见 section_paths）
        return " > ".join(reversed(parts))


# 标题层级识别正则，按顺序匹配
LEVEL_PATTERNS = [
    (re.compile(r"^(#{1,6})\s+(.+)$"), lambda m: len(m.group(1))),  # Markdown #
    (re.compile(r"^第[一二三四五六七八九十百零\d]+[章节篇部]\s*(.*)$"), lambda m: 1),  # 第一章
    (re.compile(r"^(\d+(?:\.\d+)*)\s+\D.{0,60}$"), lambda m: m.group(1).count(".") + 1),  # 1.2.3
]


def heading_level(line: str) -> int:
    """判断一行是第几级标题，非标题返回 0。

    Example:
        >>> heading_level("## 第二章 匹配")
        2
        >>> heading_level("普通正文")
        0
    """
    s = line.strip()
    if not s or len(s) > 120:
        return 0
    for pattern, level_fn in LEVEL_PATTERNS:
        m = pattern.match(s)
        if m:
            return level_fn(m)
    return 0


def build_heading_tree(lines: list[str]) -> list[HeadingNode]:
    """把标题行列表构建成层级树，返回根节点列表。

    用栈维护当前层级：遇到更深层标题就挂到栈顶节点下；遇到同层/更浅层就回退栈。

    Args:
        lines: 文档的原始行列表。

    Returns:
        根节点列表，每个节点的 children 递归包含子标题。
    """
    roots: list[HeadingNode] = []
    stack: list[HeadingNode] = []

    for idx, line in enumerate(lines):
        level = heading_level(line)
        if level == 0:
            continue
        node = HeadingNode(
            title=line.strip().lstrip("#").strip(),
            level=level,
            line_no=idx,
        )
        while stack and stack[-1].level >= level:
            stack.pop()
        if stack:
            stack[-1].add_child(node)
        else:
            roots.append(node)
        stack.append(node)
    return roots


def generate_toc(roots: Sequence[HeadingNode], max_depth: int = 6) -> str:
    """从标题树生成目录（Table of Contents）文本。

    Args:
        roots: build_heading_tree 返回的根节点列表。
        max_depth: 最大展示层级，超过的忽略。

    Returns:
        缩进的目录字符串，每行形如 "  - 标题"。
    """
    lines: list[str] = []

    def walk(nodes: Sequence[HeadingNode], depth: int) -> None:
        for node in nodes:
            if depth > max_depth:
                continue
            lines.append("  " * (depth - 1) + f"- {node.title}")
            walk(node.children, depth + 1)

    walk(roots, 1)
    return "\n".join(lines)


def flatten_tree(roots: Sequence[HeadingNode]) -> list[HeadingNode]:
    """把树拍平成列表（前序遍历），便于遍历所有章节。"""
    out: list[HeadingNode] = []

    def walk(nodes: Sequence[HeadingNode]) -> None:
        for node in nodes:
            out.append(node)
            walk(node.children)

    walk(roots)
    return out


def section_paths(roots: Sequence[HeadingNode]) -> Dict[str, str]:
    """生成每个标题的完整路径映射：标题 -> "父 > 子 > 孙"。

    用于切块的 section_path 元数据，让"第二章 > 2.1 调度"这种层级可检索。
    """
    paths: Dict[str, str] = {}

    def walk(nodes: Sequence[HeadingNode], prefix: str) -> None:
        for node in nodes:
            full = f"{prefix} > {node.title}" if prefix else node.title
            paths[node.title] = full
            walk(node.children, full)

    walk(roots, "")
    return paths
