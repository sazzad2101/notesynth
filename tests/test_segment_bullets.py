"""Bullet stripping must not eat the start of numbers (final-evaluation bug, 17 Oct 2026)."""
from notesynth.pipeline.segment import _BULLET


def test_ip_address_kept():
    assert _BULLET.sub("", "127.0.0.1 -> loopback") == "127.0.0.1 -> loopback"
    assert _BULLET.sub("", "10.0.0.0/8 is private") == "10.0.0.0/8 is private"


def test_list_markers_removed():
    assert _BULLET.sub("", "1. Types of learning") == "Types of learning"
    assert _BULLET.sub("", "2) Data") == "Data"
    assert _BULLET.sub("", "• Switch") == "Switch"
    assert _BULLET.sub("", "-> connectionless") == "connectionless"
