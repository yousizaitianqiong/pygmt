"""
Keep text to be typeset separate from literal GMT option values.
"""

import re
from collections.abc import Sequence
from functools import partial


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


def _split_modifiers(value, modifiers, *, once=False, terminal=None):
    """
    Yield (modifier, payload) pairs, including the option's leading argument.
    """
    start = 0
    modifier = ""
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
        yield modifier, value[start : match.start()]
        modifier, start = match[0], match.end()
        if modifier == terminal:
            break
    yield modifier, value[start:]


def _mark_modifiers(value, *, modifiers, text, leading=False, once=False):
    """
    Mark the payloads of text modifiers in an already formatted GMT option.
    """
    if not isinstance(value, str) or isinstance(value, _TextArgument):
        return value
    parts = []
    for modifier, payload in _split_modifiers(value, modifiers, once=once):
        typeset = modifier[1:] in text if modifier else leading
        parts.extend([(modifier, False), (payload, typeset)])
    return _TextArgument(parts) if any(flag and part for part, flag in parts) else value


def _modifier_fields(value, *, text, escaped=True):
    """
    Yield the leading argument and +fields, keeping quoted plus signs in their field.
    """
    start = payload = 0
    quote = None
    typeset = "" in text
    for i, char in enumerate(value):
        # A text field may itself be quoted. An apostrophe inside its text is a
        # printable glyph, while a quote in a literal filename reaches GMT as typed.
        if char == '"' or (
            char == "'" and (not typeset or i == payload or quote == "'")
        ):
            quote = None if quote else char
        elif char == "+" and not quote and not (escaped and i and value[i - 1] == "\\"):
            yield value[start:i]
            start, payload = i, i + 2
            typeset = value[start:payload] in text
    yield value[start:]


def _cpt_label_text(value):
    """
    Mark an explicit list of categorical labels in makecpt and grd2cpt -F.
    """
    model, *fields = _modifier_fields(value, text=("+c",), escaped=False)
    if model not in {"", "R", "r", "c", "g", "h", "x"}:
        return value
    # GMT reads the first +c. Without a comma its argument controls label generation.
    # +k may be either a lookup-key list or a filename.
    for i, field in enumerate(fields):
        if field.startswith("+c"):
            if "," in field:
                fields[i] = _TextArgument([("+c", False), (field[2:], True)])
            break
    return _TextArgument.concatenate([model, *fields])


class _PrintfLiteral(str):
    """
    Text inserted into a GMT printf format, where a literal percent sign is doubled.
    """


def _text_format(value):
    """
    Mark text in pstext -F. GMT treats everything after +t as fixed text, even +j.
    """
    if not isinstance(value, str) or isinstance(value, _TextArgument):
        return value
    parts = []
    for modifier, payload in _split_modifiers(value, "Aafjclhrtz", terminal="+t"):
        parts.append((modifier, False))
        if modifier == "+z":
            # The z column supplies a floating-point value. Preserve its conversion
            # directive (GMT unescapes \+ before printf) and existing %% escapes.
            fields = re.split(
                r"(%(?:%|(?:\d+\$)?(?:[-#0 ']|\\?\+)*\d*(?:\.\d*)?l?[aAeEfFgG]))",
                payload,
            )
            for i, field in enumerate(fields):
                parts.append((field, False) if i % 2 else (_PrintfLiteral(field), True))
        else:
            parts.append((payload, modifier == "+t"))
    return _TextArgument(parts)


def _map_rose_text(value):
    """
    Mark cardinal labels and the label after +d<declination>/.
    """
    parts = []
    for modifier, payload in _split_modifiers(value, "dfFijloptw"):
        if modifier == "+d":
            angle, slash, label = payload.partition("/")
            parts.extend([(modifier + angle + slash, False), (label, True)])
        else:
            parts.extend([(modifier, False), (payload, modifier == "+l")])
    return _TextArgument(parts)


def _map_scale_text(value):
    """
    Mark the scale label. Without +w, GMT uses the older slash-separated syntax.
    """
    modifiers = "acfjlouwv" if "+w" in value else "fgjlpu"
    return _mark_modifiers(value, modifiers=modifiers, text="l")


_colorbar_position_text = partial(_mark_modifiers, modifiers="ehjmnNorvw", text="nN")
_colorbar_annotation_text = partial(_mark_modifiers, modifiers="acnrsxy", text="xy")
_subplot_axis_text = partial(_mark_modifiers, modifiers="lspt", text="ls")
_subplot_tag_text = partial(
    _mark_modifiers, modifiers="cgjJoprsRv", text="", leading=True
)


def _timestamp_text(value):
    """
    Mark the timestamp label and +t text, preserving its positioning arguments.
    """
    # GMT allows literal plus signs in a label, e.g. "A+constant". Only a valid
    # justification, offset, +c switch or +t starts the modifier list.
    first = re.search(r"\+(?:c(?=\+|$)|j[LCRBMT]{2}|o(?=[-+.0-9])|t)", value)
    if first:
        label = _TextArgument.from_text(value[: first.start()])
        options = _mark_modifiers(value[first.start() :], modifiers="cjot", text="t")
        return _TextArgument.concatenate([label, options])
    # Also accept the old [just]/dx/dy[/label] form.
    position = re.match(
        r"(?:[TMB][LCR]|[LCR][TMB])?/[^/]*/[^/]*(?:/|$)", value, re.IGNORECASE
    )
    if position:
        return _TextArgument([(position[0], False), (value[position.end() :], True)])
    return _TextArgument.from_text(value)


def _compass_text(value):
    """
    Mark declination and cardinal labels in the older position/size[/dec/label] syntax.
    """
    geometry, plus, intervals = value.partition("+")
    fields = geometry.split("/", maxsplit=4)
    if "+w" in value or len(fields) not in {3, 5}:
        return _map_rose_text(value)
    # The last field is a size or a declination label, optionally followed by :W,E,S,N:.
    tail = fields.pop()
    parts = [("/".join(fields) + "/", False)]
    if tail.endswith(":") and ":" in tail[:-1]:
        tail, labels = tail[:-1].rsplit(":", maxsplit=1)
        parts.extend(
            [(tail, len(fields) == 4), (":", False), (labels, True), (":", False)]
        )
    else:
        parts.append((tail, len(fields) == 4))
    parts.append((plus + intervals, False))
    return _TextArgument(parts)


def _map_rose_option(value):
    """
    Both basemap and coast accept -Td for a directional rose and -Tm for a compass.
    """
    if value.startswith("m"):
        return _TextArgument.concatenate(["m", _compass_text(value[1:])])
    return _map_rose_text(value) if value.startswith("d") else value


def _subplot_layout_text(value):
    """
    GMT accepts C/c for a column and R/r for a row in the combined -S argument.
    """
    return (
        _subplot_axis_text(value) if value.startswith(("C", "c", "R", "r")) else value
    )


def _contour_ticks_text(value):
    """
    Mark +l labels in -T[h|l][+a][+d<gap>/<length>][+l<labels>].
    """
    # In contour's GMT 4 syntax, -T can also name a triangulation index file.
    if value.partition("+")[0] in {"", "-", "h", "l"}:
        return _mark_modifiers(value, modifiers="adl", text="l")
    return value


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


def _mark_fields(head, fields, text):
    """
    Keep the option and modifier codes literal and mark only their text arguments.
    """
    parts = [(head, "" in text)]
    for field in fields:
        parts.extend([(field[:2], False), (field[2:], field[:2] in text)])
    return _TextArgument(parts)


def _secondary_curve_text(value):
    """
    Mark the second curve's legend label in plot -M, preserving fills and pens.
    """
    text = ("+l",)
    mode, *fields = _modifier_fields(value, text=text)
    if mode not in {"", "c", "s"}:
        return value
    return _mark_fields(mode, fields, text)


def _legend_text(value):
    """
    Mark the -l entry, heading and subheading, leaving legend styles literal.
    """
    text = ("", "+H", "+L")
    entry, *fields = _modifier_fields(value, text=text)
    # GMT decides whether there are any modifiers from the first unprotected plus.
    if not fields or len(fields[0]) < 2 or fields[0][1] not in "DGHLNSVfgjopws":
        return _TextArgument.from_text(value)
    return _mark_fields(entry, fields, text)
