"""终端界面小工具：分隔线、标题、配色、中英文混排对齐、英文自动换行。

控制台颜色属于"锦上添花"的功能：Windows 旧版控制台不支持 ANSI 转义时，
_enable_ansi() 会失败并被 try/except 吞掉，此时 color() 原样返回文本，
程序照常运行，不会因为终端差异崩溃。
"""

import os
import textwrap
import unicodedata

from constants import LINE_WIDTH

_COLOR_ENABLED = None

_CODES = {
    "bold": "1",
    "grey": "90",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "cyan": "36",
}


def _enable_ansi():
    """探测并开启 ANSI 颜色支持，结果缓存，只探测一次。"""
    global _COLOR_ENABLED
    if _COLOR_ENABLED is not None:
        return _COLOR_ENABLED
    _COLOR_ENABLED = False
    try:
        if os.name == "nt":
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return _COLOR_ENABLED
            enable_vt = 0x0004  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
            kernel32.SetConsoleMode(handle, mode.value | enable_vt)
        _COLOR_ENABLED = True
    except Exception:
        _COLOR_ENABLED = False
    return _COLOR_ENABLED


def color(text, code):
    """按语义名给文本上色，不支持时原样返回。"""
    if not _enable_ansi():
        return text
    return "\033[{}m{}\033[0m".format(_CODES.get(code, "0"), text)


def hr(char="─", width=LINE_WIDTH):
    """打印一条分隔线。"""
    print(char * width)


def title(text, char="="):
    """打印带上下框的标题。"""
    hr(char)
    print(" " + color(text, "bold"))
    hr(char)


def wrap(text, indent="   ", width=LINE_WIDTH):
    """把较长的英文句子按宽度折行，避免终端里挤成一团。"""
    body_width = max(20, width - len(indent))
    return textwrap.fill(
        text,
        width=body_width,
        initial_indent=indent,
        subsequent_indent=indent,
        break_long_words=False,
    )


def display_width(text):
    """计算显示宽度：中文/全角字符占 2 格，英文占 1 格。"""
    width = 0
    for char in text:
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def pad(text, width):
    """按显示宽度右侧补空格，让中英文混排的表格能对齐。"""
    return text + " " * max(0, width - display_width(text))