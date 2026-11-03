"""Formatting is stripped before the pipeline; words, line count and personal-remark markers stay."""
import pytest

from notesynth.pipeline.normalise import plain


@pytest.mark.parametrize("src,expected", [
    ("# Week 3 - TCP", "Week 3 - TCP"),
    ("**TCP** is *reliable*", "TCP is reliable"),
    ("- [x] three-way handshake", "three-way handshake"),
    ("see [RFC 793](https://example.org)", "see RFC 793"),
    ("`127.0.0.1` is loopback", "127.0.0.1 is loopback"),
    ("> UDP is connectionless", "UDP is connectionless"),
    ("*(from lecture3.pdf)*", ""),
    ("2*3*4 = 24", "2*3*4 = 24"),                 # maths is not italics
    ("snake_case_name stays", "snake_case_name stays"),
    ("MAC addr = 48 bit #revise", "MAC addr = 48 bit #revise"),   # a hashtag is not a heading
    ("- bullet stays for segment", "- bullet stays for segment"),  # segment.py strips bullets itself
])
def test_plain(src, expected):
    assert plain(src) == expected


def test_line_numbers_kept():
    src = "# Title\n**a**\n\n*(from x.pdf)*\nlast"
    assert plain(src).count("\n") == src.count("\n")
