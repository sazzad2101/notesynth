"""
Business rules, with no web code in them. The API (api/) and the tests call these.

Every rule from the spec lives here, in one place, so it can be tested directly:
who may join a class, who may see what (lecturers never read notes), what happens
when someone is removed, when a week's class notes are rebuilt.
"""


class NotAllowed(Exception):
    """The user may not do this (HTTP 403)."""


class NotFound(Exception):
    """No such thing - or the user may not know it exists (HTTP 404)."""


class Invalid(Exception):
    """The request itself is wrong (HTTP 400)."""
