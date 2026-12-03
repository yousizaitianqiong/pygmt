"""
Test Figure.grdcontour.
"""

from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from pygmt import Figure
from pygmt.exceptions import GMTTypeError
from pygmt.helpers.testing import check_figures_equal, load_static_earth_relief

TEST_CONTOUR_FILE = Path(__file__).parent / "data" / "contours.txt"


@pytest.fixture(scope="module", name="grid")
def fixture_grid():
    """
    Load the grid data from the static_earth_relief file.
    """
    return load_static_earth_relief()


@pytest.mark.mpl_image_compare
def test_grdcontour(grid):
    """
    Plot a contour image using an xarray grid with fixed (different) contour and
    annotation intervals.
    """
    fig = Figure()
    fig.grdcontour(grid=grid, levels=50, annotation=200, projection="M10c", frame=True)
    return fig


@pytest.mark.mpl_image_compare
def test_grdcontour_one_level(grid):
    """
    Plot a contour image using an xarray grid with one contour level and one
    (different) annotation level.
    """
    fig = Figure()
    fig.grdcontour(
        grid=grid, levels=[400], annotation=[570], projection="M10c", frame=True
    )
    return fig


@pytest.mark.mpl_image_compare
def test_grdcontour_multiple_levels(grid):
    """
    Plot a contour image using an xarray grid with multiple (different) contour
    and annotation levels.
    """
    fig = Figure()
    fig.grdcontour(
        grid=grid,
        levels=[400, 450, 500],
        annotation=[400, 570],
        projection="M10c",
        frame=True,
    )
    return fig


@pytest.mark.benchmark
@pytest.mark.mpl_image_compare
def test_grdcontour_labels(grid):
    """
    Plot a contour image using a xarray grid with contour labels and alternate colors.
    """
    fig = Figure()
    fig.grdcontour(
        grid=grid,
        levels=50,
        annotation=200,
        projection="M10c",
        pen=["a1p,red", "c0.5p,black"],
        label_placement="d6c",
        frame=True,
    )
    return fig


@pytest.mark.mpl_image_compare
def test_grdcontour_slice(grid):
    """
    Plot an contour image using an xarray grid that has been sliced.
    """
    grid_ = grid.sel(lat=slice(-20, -10))

    fig = Figure()
    fig.grdcontour(grid=grid_, levels=100, projection="M10c", frame=True)
    return fig


@pytest.mark.mpl_image_compare
def test_grdcontour_interval_file_full_opts(grid):
    """
    Plot based on external contour level file.
    """
    fig = Figure()

    comargs = {
        "region": [-53, -49, -20, -17],
        "levels": TEST_CONTOUR_FILE,
        "grid": grid,
        "resample": 100,
        "projection": "M10c",
        "cut": 10,
    }
    # Plot contours below 650 in blue
    fig.grdcontour(
        **comargs, limit=(0, 649), pen=["a1p,blue", "c0.5p,blue"], frame=True
    )
    # Plot contours above 650 in black
    fig.grdcontour(**comargs, limit=(650, 1000), pen=["a1p,black", "c0.5p,black"])

    return fig


def test_grdcontour_fails():
    """
    Should fail for unrecognized input.
    """
    fig = Figure()
    with pytest.raises(GMTTypeError):
        fig.grdcontour(np.arange(20).reshape((4, 5)))


@pytest.mark.parametrize("mode", ["", "-"])
@check_figures_equal()
def test_grdcontour_extrema_labels(mode):
    """
    Typeset labels on closed contours surrounding a local extremum.
    """
    coords = np.linspace(-3, 3, 41)
    grid = xr.DataArray(
        coords[:, None] ** 2 + coords[None, :] ** 2,
        coords={"y": coords, "x": coords},
        dims=("y", "x"),
    )
    reference, actual = Figure(), Figure()
    for fig, label in ((reference, r"@~\160@~"), (actual, "π")):
        fig.grdcontour(
            grid=grid,
            projection="X7c",
            frame=True,
            levels=2,
            annotation="n",
            T=f"{mode}+a+l{label},{label}",
        )
    return reference, actual
