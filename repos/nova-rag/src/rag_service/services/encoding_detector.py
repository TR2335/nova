# 2026-12-18
"""编码检测与统一解码 —— 解析分块前把任意编码的文本文件读成 str。

为什么要这个模块：
    中文文档常见 UTF-8 / UTF-8-BOM / GBK / GB18030 混用，直接按 UTF-8 打开会乱码，
    乱码进切块就污染向量。这里用「BOM 优先 → UTF-8 严格校验 → GB18030 回退」的
    确定性规则，不依赖第三方 chardet，结果稳定可预期。

设计原则：
    1. 确定性：同样的字节永远得到同样的编码，不用概率猜测。
    2. 保守性：UTF-8 能严格解码就认定 UTF-8；失败才回退 GB18030（GBK 超集）。
    3. 可解释：返回 EncodingResult 记录依据，方便排查"为什么这么解"。

Example:
    >>> info = detect_encoding("你好".encode("utf-8"))
    >>> info.encoding
    'utf-8'
    >>> detect_encoding(b"\\xef\\xbb\\xbf\\xe4\\xbd\\xa0").has_bom
    True
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from ..logging_config import get_logger

logger = get_logger(__name__)

# BOM 签名表：字节前缀 -> 编码名。BOM 存在时编码是确定的，优先级最高。
BOM_SIGNATURES = [
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe\x00\x00", "utf-32-le"),
    (b"\x00\x00\xfe\xff", "utf-32-be"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
]

# 无 BOM 时的回退候选，按优先级排列。GB18030 是 GBK 超集，覆盖 GB2312/GBK。
FALLBACK_ENCODINGS = ["utf-8", "gb18030", "big5", "latin-1"]


@dataclass
class EncodingTrace:
    name: str
    before: int
    after: int
    duration: float
    reason:str


@dataclass(frozen=True)
class EncodingResult:
    """编码检测结果。

    Attributes:
        encoding: 最终采用的编码名（Python codecs 名称）。
        has_bom: 是否检测到 BOM。
        confidence: 置信度（BOM=1.0，UTF-8 严格通过=0.95，回退=0.7）。
        reason: 判定依据的可读说明。
    """

    encoding: str
    has_bom: bool
    confidence: float
    reason: str

    def as_dict(self) -> Dict[str, object]:
        """转成字典，便于写进日志或元数据。"""
        return {
            "encoding": self.encoding,
            "has_bom": self.has_bom,
            "confidence": self.confidence,
            "reason": self.reason,
        }


def detect_encoding(data: bytes) -> EncodingResult:
    """
    检测字节流的编码。

    Args:
        data: 待检测的原始字节。不能为空。

    Returns:
        EncodingResult，含编码名、是否 BOM、置信度与判定依据。

    Note:
        空字节返回 latin-1 + 低置信度，避免调用方拿到 None。
    """
    if not data:
        return EncodingResult("latin-1", False, 0.0, "empty input")

    # 第一步：BOM 是确定性信号，直接返回
    for bom, enc in BOM_SIGNATURES:
        if data.startswith(bom):
            return EncodingResult(enc, True, 1.0, f"BOM {bom.hex()}")

    # 第二步：UTF-8 严格解码，通过则用 utf-8
    try:
        data.decode("utf-8")
        return EncodingResult("utf-8", False, 0.95, "strict UTF-8 decode passed")
    except UnicodeDecodeError:
        pass

    # 第三步：按候选顺序回退，取第一个能解的
    for enc in FALLBACK_ENCODINGS[1:]:
        try:
            data.decode(enc)
            return EncodingResult(enc, False, 0.7, f"fallback to {enc}")
        except (UnicodeDecodeError, LookupError):
            continue

    # 理论上到不了（latin-1 能解任意字节），兜底
    return EncodingResult("latin-1", False, 0.3, "last-resort latin-1")


def decode_bytes(data: bytes, override: Optional[str] = None) -> tuple[str, EncodingResult]:
    """按检测结果解码字节流。

    Args:
        data: 原始字节。
        override: 手动指定编码，跳过自动检测（用于用户明确知道编码的场景）。

    Returns:
        (解码后的文本, 编码检测结果)。

    Raises:
        LookupError: override 指定的编码不存在。
    """
    info = detect_encoding(data)
    enc = override or info.encoding
    try:
        text = data.decode(enc)
    except (UnicodeDecodeError, LookupError) as exc:
        logger.warning(f"decode failed with {enc}, fallback utf-8 errors=ignore: {exc}")
        text = data.decode("utf-8", errors="ignore")
    return text, info


def read_text_file(path: str) -> tuple[str, EncodingResult]:
    """读文本文件并统一解码为 str。

    Args:
        path: 文件路径。

    Returns:
        (文本, 编码检测结果)。

    Raises:
        OSError: 文件不存在或无法读取时向上抛。
    """
    with open(path, "rb") as fh:
        data = fh.read()
    text, info = decode_bytes(data)
    logger.debug(f"read {path}: {info.as_dict()}")
    return text, info
