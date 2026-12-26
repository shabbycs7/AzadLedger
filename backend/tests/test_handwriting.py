"""The reader of handwritten Urdu, and the clean words of the website."""
import re
from pathlib import Path

import pytest

from app import relabel
from app.ocr import engine, handwriting

HERE = Path(__file__).parent / "data"
READY = pytest.mark.skipif(not handwriting.available("ur"), reason="the models are not here")


def far(a: list, b: list) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (x != y))
    return row[-1]


@READY
@pytest.mark.parametrize("ticked", [True, False])
def test_a_photo_of_handwritten_urdu_on_ruled_paper(ticked):
    """Real handwriting. Seven lines are too few to promise an accuracy; this only keeps it from getting worse."""
    truth = (HERE / "urdu_handwriting.txt").read_text("utf-8").split()
    r = engine.run((HERE / "urdu_handwriting.jpg").read_bytes(), "image/jpeg", "ur", ticked)
    plain = lambda t: re.sub(r"[۔،:؟.,]", " ", t).split()  # noqa: E731
    assert far(plain(" ".join(truth)), plain(r.text)) / len(truth) < 0.45


@READY
def test_figures_that_are_not_certain_are_shown_as_such():
    assert {handwriting.LETTERS[k] for k in (45, 54, 56, 57, 70)} == {"؟"}


def test_no_words_of_a_trial_version_are_left():
    for old, new in relabel.WORDS:
        assert not re.search(r"\b(demo|synthetic|invented|example)\b", relabel.plain(old), re.I), old
        assert relabel.plain(new) == new, "running it twice changes nothing"
