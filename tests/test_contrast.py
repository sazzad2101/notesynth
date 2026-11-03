"""3 Nov: grey captions and the accent colour reach 4.5:1 contrast on every background, for every theme colour,
in light and dark mode."""
import pytest

from notesynth import design as DS
from notesynth.ui import look


def test_contrast_maths():
    assert round(look.contrast("#000000", "#ffffff"), 1) == 21.0
    assert round(look.contrast("#777777", "#ffffff"), 2) == 4.48          # the classic just-fails grey
    assert look.reach_contrast("#777777", ["#ffffff"], "#000000") != "#777777"
    assert look.contrast(look.reach_contrast("#777777", ["#ffffff"], "#000000"), "#ffffff") >= 4.5
    assert look.reach_contrast("#333333", ["#ffffff"], "#000000") == "#333333"     # already fine: unchanged


@pytest.mark.parametrize("accent", list(DS.ACCENTS))
@pytest.mark.parametrize("dark", [False, True])
def test_every_theme_reaches_4_5(accent, dark):
    t = look.tokens({"accent": accent, "dark": dark})
    for bg in (t["bg"], t["side"], t["surface"], t["chip"]):
        assert look.contrast(t["muted"], bg, t["bg"]) >= 4.5, (accent, dark, "muted", bg)
        assert look.contrast(t["accent"], bg, t["bg"]) >= 4.5, (accent, dark, "accent", bg)
        assert look.contrast(t["fg"], bg, t["bg"]) >= 7, (accent, dark, "text", bg)
