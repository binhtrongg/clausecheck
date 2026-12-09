"""PlaceholderTail: however the stream is cut, the user gets the text restored whole."""

import pytest

from agent.streaming import PlaceholderTail
from ports.input_guard import PlaceholderMap

TEXT = "Gọi [PHONE_1] hoặc [EMAIL_2], theo [Điều 5] và [ghi chú] [CCCD_10]. Hết [PHO"


def session() -> PlaceholderMap:
    placeholders = PlaceholderMap()
    placeholders.placeholder("PHONE", "0912345678", "0912 345 678")
    placeholders.placeholder("EMAIL", "a@b.vn", "a@b.vn")
    placeholders.placeholder("EMAIL", "c@d.vn", "c@d.vn")
    for number in range(10):
        placeholders.placeholder("CCCD", str(number), f"{number:012d}")
    return placeholders


def run(pieces: list[str]) -> list[str]:
    placeholders = session()
    tail = PlaceholderTail(placeholders.restore)
    out = [tail.feed(piece) for piece in pieces]
    return [*out, tail.flush()]


def expected() -> str:
    return session().restore(TEXT)


@pytest.mark.parametrize("cut", range(1, len(TEXT)))
def test_every_single_cut_gives_the_same_text(cut: int) -> None:
    assert "".join(run([TEXT[:cut], TEXT[cut:]])) == expected()


def test_one_character_at_a_time_gives_the_same_text() -> None:
    assert "".join(run(list(TEXT))) == expected()


@pytest.mark.parametrize("cut", range(1, len(TEXT)))
def test_no_piece_shows_half_a_placeholder(cut: int) -> None:
    for piece in run([TEXT[:cut], TEXT[cut:]])[:-1]:
        assert "[PHONE" not in piece and "[EMAIL" not in piece and not piece.endswith("[PHO")


def test_without_a_restore_nothing_is_held() -> None:
    tail = PlaceholderTail(None)
    assert tail.feed("a [PHO") == "a [PHO" and tail.flush() == ""


def test_a_literal_bracket_at_the_very_end_comes_out_on_flush() -> None:
    placeholders = session()
    tail = PlaceholderTail(placeholders.restore)
    assert tail.feed("fin [") == "fin "
    assert tail.flush() == "["
