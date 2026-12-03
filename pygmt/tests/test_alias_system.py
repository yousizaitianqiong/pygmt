"""
Tests for the alias system.
"""

import pytest
from pygmt.alias import Alias, AliasSystem
from pygmt.exceptions import GMTParameterError
from pygmt.helpers import build_arg_list
from pygmt.params import Axis, Frame


def func(
    projection=None,
    region=None,
    frame=None,
    label=None,
    text=None,
    offset=None,
    verbose=None,
    panel=False,
    **kwargs,
):
    """
    A simple function to test the alias system.
    """
    aliasdict = AliasSystem(
        U=[
            Alias(label, name="label"),
            Alias(text, name="text", prefix="+t"),
            Alias(offset, name="offset", prefix="+o", sep="/"),
        ],
    ).add_common(
        B=frame,
        J=projection,
        R=region,
        V=verbose,
        c=panel,
    )
    aliasdict.merge(kwargs)
    return build_arg_list(aliasdict)


def test_alias_system_long_form():
    """
    Test that the alias system works with long-form parameters.
    """
    # One parameter
    assert func(projection="X10c") == ["-JX10c"]
    # Multiple parameters.
    assert func(projection="H10c", region=[0, 10, 0, 20]) == ["-JH10c", "-R0/10/0/20"]
    # Repeatable parameters.
    assert func(frame=["WSen", "xaf", "yaf"]) == ["-BWSen", "-Bxaf", "-Byaf"]
    # Multiple long-form parameters.
    assert func(label="abcd", text="efg", offset=(12, 12)) == ["-Uabcd+tefg+o12/12"]
    assert func(
        projection="H10c",
        region=[0, 10, 0, 20],
        label="abcd",
        text="efg",
        offset=(12, 12),
        frame=["WSen", "xaf", "yaf"],
    ) == ["-BWSen", "-Bxaf", "-Byaf", "-JH10c", "-R0/10/0/20", "-Uabcd+tefg+o12/12"]


def test_alias_system_one_alias_short_form():
    """
    Test that the alias system works when short-form parameters coexist.
    """
    _msg_conflict = "Conflicting parameters: 'J' cannot be used with 'projection'."
    _msg_reason = r"Short-form parameter 'J' is not recommended. Use long-form parameter\(s\) 'projection' instead."
    # Long-form does not exist.
    assert func(A="abc") == ["-Aabc"]

    # Long-form exists but is not given, and short-form is given.
    with pytest.warns(SyntaxWarning, match=_msg_reason):
        assert func(J="X10c") == ["-JX10c"]

    # Coexistence of long-form and short-form parameters.
    with pytest.raises(GMTParameterError, match=rf"{_msg_conflict} {_msg_reason}"):
        func(projection="X10c", J="H10c")


def test_alias_system_multiple_aliases_short_form():
    """
    Test that the alias system works with multiple aliases when short-form parameters
    are used.
    """
    _msg_conflict = (
        "Conflicting parameters: 'U' cannot be used with 'label', 'text', 'offset'."
    )
    _msg_reason = r"Short-form parameter 'U' is not recommended. Use long-form parameter\(s\) 'label', 'text' \(\+t\), 'offset' \(\+o\) instead."
    # Long-form exists but is not given, and short-form is given.
    with pytest.warns(SyntaxWarning, match=_msg_reason):
        assert func(U="abcd+tefg") == ["-Uabcd+tefg"]

    # Coexistence of long-form and short-form parameters.
    with pytest.raises(GMTParameterError, match=rf"{_msg_conflict} {_msg_reason}"):
        func(label="abcd", U="efg")

    with pytest.raises(GMTParameterError, match=rf"{_msg_conflict} {_msg_reason}"):
        func(text="efg", U="efg")


def test_alias_system_common_parameter_frame():
    """
    Test that the alias system works with the 'frame' parameter.
    """
    assert func(frame="WSen") == ["-BWSen"]
    assert func(frame=["WSen", "xaf", "yaf"]) == ["-BWSen", "-Bxaf", "-Byaf"]
    assert func(frame="none") == ["-B+n"]


@pytest.mark.parametrize("config", [None, {"PS_CHAR_ENCODING": "ISO-8859-5"}])
def test_alias_system_typeset_options(config):
    """
    A custom tick filename must not influence the encoding of the axis text.
    """
    filename = "Œ's +7 ticks"
    options = AliasSystem(C=Alias(filename)).add_common(B=[f"pxc{filename}+lā", "y+uβ"])
    encoding = "ISO-8859-4" if config is None else config["PS_CHAR_ENCODING"]
    assert build_arg_list(options, confdict=config) == [
        rf"-Bpxc{filename}+l\340",
        r"-By+u@~\142@~",
        f"-C{filename}",
        f"--PS_CHAR_ENCODING={encoding}",
    ]


def test_alias_system_legend_text():
    """
    Encode the entry, heading and subheading, preserving the legend's pattern fill.
    """
    options = AliasSystem().add_common(l='"ā +g ā"+Hā+LC/ā+gpŒ\'s.png')
    assert build_arg_list(options) == [
        r"""-l"\340 +g \340"+H\340+LC/\340+gpŒ's.png""",
        "--PS_CHAR_ENCODING=ISO-8859-4",
    ]


def test_legend_label_with_literal_plus():
    """
    A plus that does not introduce a modifier keeps the rest of the label as text.
    """
    options = AliasSystem().add_common(l="2+2+gain π")
    assert build_arg_list(options) == [
        r"-l2+2+gain @~\160@~",
        "--PS_CHAR_ENCODING=ISOLatin1+",
    ]


def test_alias_system_common_parameter_verbose():
    """
    Test that the alias system works with the 'verbose' parameter.
    """
    # Test the verbose parameter.
    assert func(verbose="quiet") == ["-Vq"]
    assert func(verbose="error") == ["-Ve"]
    assert func(verbose="warning") == ["-Vw"]
    assert func(verbose="timing") == ["-Vt"]
    assert func(verbose="info") == ["-Vi"]
    assert func(verbose="compat") == ["-Vc"]
    assert func(verbose=True) == ["-V"]
    assert func(verbose="debug") == ["-Vd"]


def test_alias_system_common_parameter_panel():
    """
    Test that the alias system works with the panel parameter.
    """
    assert func(panel=True) == ["-c"]
    assert func(panel=False) == []
    assert func(panel=(1, 2)) == ["-c1,2"]
    assert func(panel=1) == ["-c1"]
    assert func(panel="1,2") == ["-c1,2"]


@pytest.mark.parametrize("frame", [Axis(label="π"), Frame(axes="WSen", title="π")])
def test_alias_system_structured_frame_short(frame):
    """
    The raw -B alias and the frame parameter preserve the same typeset fields.
    """
    long_form = AliasSystem().add_common(B=frame)
    with pytest.warns(SyntaxWarning, match="Short-form parameter 'B'"):
        short_form = AliasSystem().add_common(B=None).merge({"B": frame})
    assert build_arg_list(short_form) == build_arg_list(long_form)
