"""
Test pygmt.select.
"""

from pathlib import Path

import numpy.testing as npt
import pandas as pd
import pytest
from pygmt import select
from pygmt.datasets import load_sample_data
from pygmt.helpers import GMTTempFile


@pytest.fixture(scope="module", name="dataframe")
def fixture_dataframe():
    """
    Load the table data from the sample bathymetry dataset.
    """
    return load_sample_data(name="bathymetry")


@pytest.mark.benchmark
def test_select_input_dataframe(dataframe):
    """
    Run select by passing in a pandas.DataFrame as input.
    """
    output = select(data=dataframe, region=[250, 251, 26, 27])
    assert isinstance(output, pd.DataFrame)
    assert all(dataframe.columns == output.columns)
    assert output.shape == (65, 3)
    npt.assert_allclose(output.median(), [250.31464, 26.33893, -270.0])


def test_select_incols_dataframe():
    """
    Select rows using the reordered coordinates and keep labels with their values.
    """
    data = pd.DataFrame({"depth": [-5.0, -9.0], "lat": [2.0, 3.0], "lon": [6.0, 8.0]})
    result = select(data=data, region=[5, 7, 1, 4], incols=[2, 1, 0])
    pd.testing.assert_frame_equal(result, data.iloc[:1, [2, 1, 0]])


@pytest.mark.parametrize(
    ("incols", "outcols", "expected"),
    [
        (None, 2, [2]),
        ((1, 0, 2), [2, 0], [2, 1]),
        ("1:2:3,0:1", "2,0:1", [0, 1, 3]),
        ("2,1,0,2,1", None, [2, 1, 0, 2, 1]),
        ("n", 1, [1]),
    ],
)
def test_select_dataframe_columns(incols, outcols, expected):
    """
    Output column numbers refer to positions after input selection.
    """
    data = pd.DataFrame([[1.0, 2.0, 3.0, 4.0]], columns=list("abcd"))
    result = select(data=data, region=[0, 5, 0, 5], incols=incols, outcols=outcols)
    pd.testing.assert_frame_equal(result, data.iloc[:, expected])


def test_select_dataframe_short_options():
    """
    Short options use the same labels as their long forms.
    """
    data = pd.DataFrame([[1.0, 2.0, 3.0]], columns=list("xyz"))
    with pytest.warns(SyntaxWarning, match="Short-form parameter"):
        result = select(data=data, region=[0, 5, 0, 5], i=["2,0"], o=["0"])
    pd.testing.assert_frame_equal(result, data[["z"]])


def test_select_dataframe_trailing_text():
    """
    The text column follows the selected numeric columns, including scaled values.
    """
    data = pd.DataFrame({"x": [2.0], "y": [3.0], "z": [4.0], "name": ["Point A"]})
    result = select(data=data, region=[0, 10, 0, 10], incols="2+s2,0,t")
    assert result.columns.to_list() == ["z", "x", "name"]
    assert result.iloc[0].to_list() == [8.0, 2.0, "Point A"]


@pytest.mark.parametrize("empty", [False, True])
def test_select_dataframe_object_columns(empty):
    """
    GMT treats ISO dates as numeric and keeps trailing text in a separate field.
    """
    data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
    data["date"] = pd.Series(["2000-01-02", "2000-01-03"], dtype=object)
    data["name"] = pd.Series(["Point A", None], dtype=object)
    region = [5, 6, 5, 6] if empty else [0, 5, 0, 5]
    result = select(data=data, region=region, outcols="2,0,t")
    assert result.empty == empty
    assert result.columns.to_list() == ["date", "x", "name"]


def test_select_input_table_matrix(dataframe):
    """
    Run select using table input that is not a pandas.DataFrame but still a matrix.

    Also testing the reverse (I) alias.
    """
    data = dataframe.to_numpy()
    output = select(data=data, region=[245.5, 254.5, 20.5, 29.5], reverse="r")
    assert isinstance(output, pd.DataFrame)
    assert output.shape == (9177, 3)
    npt.assert_allclose(output.median(), [247.235, 20.48624, -3241.0])


def test_select_input_filename():
    """
    Run select by passing in an ASCII text file as input.

    Also testing the z_subregion (Z) alias.
    """
    with GMTTempFile() as tmpfile:
        output = select(
            data="@tut_ship.xyz",
            region=[250, 251, 26, 27],
            z_subregion=["-/-630", "-120/0+a"],
            output_type="file",
            outfile=tmpfile.name,
        )
        assert output is None  # check that output is None since outfile is set
        assert Path(tmpfile.name).stat().st_size > 0
        output = pd.read_csv(tmpfile.name, sep="\t", header=None)
        assert output.shape == (5, 3)
        npt.assert_allclose(output.median(), [250.12149, 26.04296, -674.0])
