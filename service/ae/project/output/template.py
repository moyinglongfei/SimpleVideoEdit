"""AE 输出模块 RIFX 种子模板解析与动态参数改写。

利用预存的 `export_templates.aep`（RIFX Egg! 容器）：
- RenderQueue Item #1 (`LOm #1`): AfterCodecs .mp4
- RenderQueue Item #2 (`LOm #2`): Adobe H.264（内嵌明文 MediaCore XML 参数，可动态改写码率/编码模式/软硬编）
"""

from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

OUTPUT_TEMPLATES_AEP = Path(__file__).resolve().parent / "export_templates.aep"
_MAX_TEMPLATE_BYTES = 31
_ROOU_FOURCC_OFFSET = 26

# 需要额外校验本机插件名匹配的第三方 FourCC 前缀 -> Format 期望子串
_THIRD_PARTY_FOURCC_KEYWORDS: dict[str, str] = {
    "AFC": "aftercodecs",
}


def seed_template_name(output_format: str) -> str:
    """将 AE Format 名称生成不超过 31 UTF-8 字节的稳定模板名。"""
    cleaned = re.sub(r'["“”<>:/\\|?*\r\n\t]+', "", output_format).strip()
    cleaned = re.sub(r"\s+", " ", cleaned) or "Output"
    name = f"SVE {cleaned}"
    if len(name.encode("utf-8")) <= _MAX_TEMPLATE_BYTES:
        return name
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:6]
    budget = _MAX_TEMPLATE_BYTES - 7
    chars: list[str] = []
    used = 0
    for ch in name:
        ch_len = len(ch.encode("utf-8"))
        if used + ch_len > budget:
            break
        chars.append(ch)
        used += ch_len
    return f"{''.join(chars).rstrip()} {digest}"


def inspect_seed_aep(source_aep: Path = OUTPUT_TEMPLATES_AEP) -> list[dict[str, object]]:
    """解析种子 `.aep` 中的所有渲染队列输出模块，提取 1-based 索引、FourCC 与插件校验提示。"""
    raw = source_aep.read_bytes()
    if len(raw) < 12 or raw[:4] != b"RIFX" or raw[8:12] != b"Egg!":
        raise ValueError("无效的 AE 种子工程文件。")
    rifx_end = 8 + struct.unpack_from(">I", raw, 4)[0]
    roots = _parse_rifx(raw, 0, rifx_end)
    if len(roots) != 1:
        raise ValueError("无效的 AE 种子工程结构。")
    loms: list[_RifxNode] = []
    _find_lom_nodes(roots[0], loms)

    entries: list[dict[str, object]] = []
    for index, lom in enumerate(loms, start=1):
        roou = next((child.payload for child in lom.children if child.tag == b"Roou"), b"")
        ropt = next((child.payload for child in lom.children if child.tag == b"Ropt"), b"")
        roou_fourcc = (
            roou[_ROOU_FOURCC_OFFSET : _ROOU_FOURCC_OFFSET + 4].decode("latin1")
            if len(roou) >= _ROOU_FOURCC_OFFSET + 4
            else ""
        )
        ropt_fourcc = ropt[:4].decode("latin1") if len(ropt) >= 4 else ""
        expected_keyword = ""
        for prefix, keyword in _THIRD_PARTY_FOURCC_KEYWORDS.items():
            if roou_fourcc.upper().startswith(prefix) or ropt_fourcc.upper().startswith(prefix):
                expected_keyword = keyword
                break
        entries.append({
            "item_index": index,
            "fourcc": roou_fourcc,
            "ropt_fourcc": ropt_fourcc,
            "expected_keyword": expected_keyword,
        })
    return entries

BitrateMode = Literal["cbr", "vbr_1pass", "vbr_2pass"]
_BITRATE_MODE_VALUES: dict[BitrateMode, str] = {
    "cbr": "0",
    "vbr_1pass": "2",
    "vbr_2pass": "3",
}


@dataclass(frozen=True)
class H264TemplateOptions:
    bitrate_mbps: float | None = None
    max_bitrate_mbps: float | None = None
    bitrate_mode: BitrateMode | None = None
    software_encoding: bool | None = None
    audio_bitrate_kbps: int | None = None

    @property
    def is_custom(self) -> bool:
        return any(
            value is not None
            for value in (
                self.bitrate_mbps,
                self.max_bitrate_mbps,
                self.bitrate_mode,
                self.software_encoding,
                self.audio_bitrate_kbps,
            )
        )

    def template_name(self) -> str:
        parts = ["SVE H264"]
        if self.software_encoding is True:
            parts.append("SW")
        elif self.software_encoding is False:
            parts.append("HW")
        if self.bitrate_mode:
            mode_tag = {"cbr": "CBR", "vbr_1pass": "VBR1", "vbr_2pass": "VBR2"}[self.bitrate_mode]
            parts.append(mode_tag)
        if self.bitrate_mbps is not None:
            parts.append(f"{self.bitrate_mbps:g}M")
        if self.max_bitrate_mbps is not None:
            parts.append(f"M{self.max_bitrate_mbps:g}")
        if self.audio_bitrate_kbps is not None:
            parts.append(f"A{self.audio_bitrate_kbps}")
        name = " ".join(parts)
        if len(name.encode("utf-8")) > _MAX_TEMPLATE_BYTES:
            digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:6]
            name = f"{name[: _MAX_TEMPLATE_BYTES - 7].rstrip()} {digest}"
        return name


@dataclass
class _RifxNode:
    tag: bytes
    form: bytes | None  # 仅 RIFX / LIST 存在 4 字节子类型
    payload: bytes
    children: list[_RifxNode]

    def serialize(self) -> bytes:
        if self.form is not None:
            body = self.form + b"".join(child.serialize() for child in self.children)
        else:
            body = self.payload
        header = self.tag + struct.pack(">I", len(body))
        pad = b"\x00" if (len(body) % 2 == 1 and self.tag != b"RIFX") else b""
        return header + body + pad


def _parse_rifx(buf: bytes, start: int = 0, end: int | None = None) -> list[_RifxNode]:
    if end is None:
        end = len(buf)
    nodes: list[_RifxNode] = []
    pos = start
    while pos + 8 <= end:
        tag = buf[pos : pos + 4]
        size = struct.unpack_from(">I", buf, pos + 4)[0]
        p_start = pos + 8
        p_end = p_start + size
        if p_end > end:
            raise ValueError(f"Truncated RIFX chunk {tag!r} at {pos}")
        if tag in (b"RIFX", b"LIST"):
            form = buf[p_start : p_start + 4]
            children = _parse_rifx(buf, p_start + 4, p_end)
            nodes.append(_RifxNode(tag=tag, form=form, payload=b"", children=children))
        else:
            nodes.append(_RifxNode(tag=tag, form=None, payload=buf[p_start:p_end], children=[]))
        pos = p_end + (size % 2)
    return nodes


def _find_lom_nodes(node: _RifxNode, out: list[_RifxNode]) -> None:
    if node.tag == b"LIST" and node.form == b"LOm ":
        out.append(node)
        return
    for child in node.children:
        _find_lom_nodes(child, out)


def _set_xml_param(xml_text: str, identifier: str, new_value: str) -> str:
    """在 Adobe MediaCore XML 中按 ParamIdentifier 精准更新或插入 <ParamValue>。"""
    pattern = re.compile(
        rf"(<ExporterParam\b[^>]*>(?:(?!</ExporterParam>).)*?<ParamIdentifier>{re.escape(identifier)}</ParamIdentifier>(?:(?!</ExporterParam>).)*?</ExporterParam>)",
        re.DOTALL,
    )
    match = pattern.search(xml_text)
    if not match:
        raise ValueError(f"H.264 XML 缺少参数 {identifier}")
    block = match.group(0)
    if "<ParamValue>" in block:
        updated_block = re.sub(
            r"<ParamValue>.*?</ParamValue>",
            f"<ParamValue>{new_value}</ParamValue>",
            block,
            count=1,
            flags=re.DOTALL,
        )
    else:
        updated_block = re.sub(
            r"(<ExporterParam\b[^>]*>\s*)",
            rf"\1<ParamValue>{new_value}</ParamValue>\n\t\t",
            block,
            count=1,
        )
    return xml_text[: match.start()] + updated_block + xml_text[match.end() :]


def _format_float(value: float) -> str:
    text = f"{value:.6f}".rstrip("0")
    return text if text.endswith(".") or "." in text else f"{text}."


def _patch_h264_ropt(ropt: bytes, options: H264TemplateOptions) -> bytes:
    if not ropt.startswith(b"H264"):
        raise ValueError("目标 LOm 的 Ropt 不是 H.264 MediaCore 格式。")
    xml_start = ropt.index(b"<?xml")
    if xml_start < 34:
        raise ValueError("未知的 H.264 Ropt 头部结构。")
    header = bytearray(ropt[:xml_start])
    trailing_nulls = len(ropt[xml_start:]) - len(ropt[xml_start:].rstrip(b"\x00"))
    xml_text = ropt[xml_start : len(ropt) - trailing_nulls].decode("utf-8")

    if options.bitrate_mbps is not None:
        target_str = _format_float(options.bitrate_mbps)
        xml_text = _set_xml_param(xml_text, "ADBEVideoTargetBitrate", target_str)
        max_val = options.max_bitrate_mbps if options.max_bitrate_mbps is not None else options.bitrate_mbps
        xml_text = _set_xml_param(xml_text, "ADBEVideoMaxBitrate", _format_float(max(max_val, options.bitrate_mbps)))
    elif options.max_bitrate_mbps is not None:
        xml_text = _set_xml_param(xml_text, "ADBEVideoMaxBitrate", _format_float(options.max_bitrate_mbps))

    if options.bitrate_mode is not None:
        xml_text = _set_xml_param(xml_text, "ADBEVideoBitrateEncoding", _BITRATE_MODE_VALUES[options.bitrate_mode])

    if options.software_encoding is not None:
        perf_val = "1" if options.software_encoding else "0"
        xml_text = _set_xml_param(xml_text, "ADBEMPEGVideoEncodingPerformanceParam", perf_val)
        xml_text = _set_xml_param(xml_text, "ADBEMPEGVideoEncodingPerformanceParamUserSelected", perf_val)

    if options.audio_bitrate_kbps is not None:
        xml_text = _set_xml_param(xml_text, "ADBEAudioBitrate", str(options.audio_bitrate_kbps))

    new_xml = xml_text.encode("utf-8")
    new_body = new_xml + (b"\x00" * max(trailing_nulls, 2))
    new_total = len(header) + len(new_body)
    struct.pack_into(">I", header, 6, new_total)
    struct.pack_into(">I", header, xml_start - 4, len(new_xml))
    return bytes(header) + new_body


def build_h264_seed_aep(
    destination: Path,
    options: H264TemplateOptions,
    *,
    source_aep: Path = OUTPUT_TEMPLATES_AEP,
) -> Path:
    """从种子 `.aep` 动态改写第 2 项 H.264 渲染队列输出模块并写出合法 RIFX 文件。"""
    raw = source_aep.read_bytes()
    if len(raw) < 12 or raw[:4] != b"RIFX" or raw[8:12] != b"Egg!":
        raise ValueError("无效的 AE 种子工程文件。")
    rifx_end = 8 + struct.unpack_from(">I", raw, 4)[0]
    trailer = raw[rifx_end:]
    roots = _parse_rifx(raw, 0, rifx_end)
    if len(roots) != 1:
        raise ValueError("无效的 AE 种子工程结构。")
    loms: list[_RifxNode] = []
    _find_lom_nodes(roots[0], loms)
    if len(loms) < 2:
        raise ValueError("种子工程缺少第 2 项 H.264 输出模块。")

    ropt_node = next((child for child in loms[1].children if child.tag == b"Ropt"), None)
    if ropt_node is None:
        raise ValueError("H.264 输出模块缺少 Ropt 块。")
    if options.is_custom:
        ropt_node.payload = _patch_h264_ropt(ropt_node.payload, options)

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(roots[0].serialize() + trailer)
    return destination
