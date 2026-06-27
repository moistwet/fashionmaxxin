"""Typed errors for the body-profile domain (specs/body-profile.md)."""

from __future__ import annotations


class BodyProfileError(Exception):
    """Base class for body-profile domain errors."""


class InvalidMeasurementInput(BodyProfileError):
    """Self-report or manual input failed validation (out of range / wrong type)."""


class BodyProfileNotFound(BodyProfileError):
    """No body profile exists for the user (correct a measurement after creating one)."""
