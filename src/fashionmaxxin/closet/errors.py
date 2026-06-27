"""Typed errors for the digital-closet domain (specs/digital-closet.md)."""

from __future__ import annotations


class ClosetError(Exception):
    """Base class for closet domain errors."""


class InvalidClosetInput(ClosetError):
    """Item input failed validation (bad category / empty required field)."""


class ClosetItemNotFound(ClosetError):
    """No closet item with that id exists for this user (or it belongs to another user)."""
