"""
Keep text to be typeset separate from literal GMT option values.
"""

import re
from collections.abc import Sequence


class _TextArgument(str):
    """
    A formatted option with its literal and typeset parts in their original order.
    """

    parts: list[tuple[str, bool]]

    def __new__(cls, parts: list[tuple[str, bool]]):
        value = super().__new__(cls, "".join(part for part, _ in parts))
        value.parts = parts
        return value

    @classmethod
    def from_text(cls, text: str):
        """
        Mark a whole value as plot text.
        """
        return cls([(text, True)])

    @classmethod
    def concatenate(cls, values: Sequence[str]) -> str:
        """
        Preserve text boundaries when prefixing an option or combining aliases.
        """
        if not any(isinstance(value, cls) for value in values):
            return "".join(values)
        parts = []
        for value in values:
            parts.extend(value.parts if isinstance(value, cls) else [(value, False)])
        return cls(parts)


def _mark_modifiers(value, *, modifiers, text, leading=False, once=False):
    """
    Mark the payloads of text modifiers in an already formatted GMT option.
    """
    if not isinstance(value, str) or isinstance(value, _TextArgument):
        return value
    parts = []
    start = 0
    typeset = leading
    seen = set()
    # GMT protects @+ (superscript) in -B. Other options also allow quoted or
    # backslash-escaped plus signs in a modifier's argument.
    pattern = (
        rf"(?<!@)\+([{modifiers}])" if once else rf'"[^"]*"|(?<![@\\])\+([{modifiers}])'
    )
    for match in re.finditer(pattern, value):
        code = match[1]
        if code is None or (once and code in seen):
            continue
        seen.add(code)
        parts.extend([(value[start : match.start()], typeset), (match[0], False)])
        typeset = code in text
        start = match.end()
    parts.append((value[start:], typeset))
    return _TextArgument(parts) if any(flag and part for part, flag in parts) else value


def _frame_text(value):
    """
    Mark modern -B titles and axis labels, leaving fills and custom intervals literal.
    """
    if not isinstance(value, str) or isinstance(value, _TextArgument):
        return value
    # Frame and axis settings have separate modifier alphabets. For example, +l
    # inside a frame fill is not an axis label. GMT uses each -B modifier only once.
    head = value.partition("+")[0]
    if re.fullmatch(r"[WESNZwesnzlrbtu1-4]*", head) and re.search(
        r"(?<!@)\+[bginotwxyz]", value
    ):
        return _mark_modifiers(value, modifiers="bginostwxyz", text="st", once=True)
    return _mark_modifiers(value, modifiers="aefLlpsSu", text="LlpsSu", once=True)


def _contour_text(value):
    """
    Mark contour label text, units and affixes. The +t modifier names a file.
    """
    return _mark_modifiers(value, modifiers="a-zA-Z=", text="lux=")


def _symbol_text(value):
    """
    Mark letter symbols and the label specifications of quoted lines.
    """
    if value.startswith("l"):
        return _mark_modifiers(value, modifiers="aAfjt", text="t")
    if value.startswith("q"):
        placement, separator, labels = value.partition(":+")
        if separator:
            return _TextArgument.concatenate(
                [placement, ":", _contour_text(f"+{labels}")]
            )
    return value


def _legend_text(value):
    """
    Mark the -l entry, heading and subheading, leaving legend styles literal.
    """
    return _mark_modifiers(value, modifiers="DGHLNSVfgjopws", text="HL", leading=True)
