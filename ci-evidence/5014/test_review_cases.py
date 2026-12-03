"""审查复现。用普通 Figure 入口与等价的手工文字逐像素比较。"""
from pygmt import Figure
from pygmt.helpers.testing import check_figures_equal


@check_figures_equal()
def test_escaped_positive_format(tmp_path):
    coordinates = tmp_path / 'coords.txt'
    coordinates.write_text('4 2 8.5\n', encoding='ascii')
    options = dict(region=[0, 10, 0, 4], projection='X8c/4c', frame='WSen')
    reference, actual = Figure(), Figure()
    reference.text(x=4, y=2, text=r'+8.5@~\160@~', **options)
    actual.text(textfiles=coordinates, F=r'+z%\+.1fπ', **options)
    return reference, actual


@check_figures_equal()
def test_literal_legend_plus():
    reference, actual = Figure(), Figure()
    for fig, glyph in ((reference, r'@~\160@~'), (actual, 'π')):
        fig.basemap(region=[0, 10, 0, 4], projection='X8c/4c', frame='WSen')
        fig.plot(x=[1, 9], y=[1, 1], pen='1p,blue', label='2+2+gain ' + glyph)
        fig.legend(position='MC')
    return reference, actual


@check_figures_equal()
def test_raw_secondary_curve_label():
    reference, actual = Figure(), Figure()
    for fig, glyph in ((reference, r'@~\160@~'), (actual, 'π')):
        fig.basemap(region=[0, 2, -1.4, 1.4], projection='X8c/4c', frame='af')
        fig.plot(x=[0, 1, 2], y=[-1, 1, -1], fill='lightblue', label='primary', M='c+gred+l' + glyph + '+y0')
        fig.legend(position='MC')
    return reference, actual
