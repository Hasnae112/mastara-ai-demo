"""API locale OCR M3."""
from .reader import analyze, analyze_batch
from .text import classify, normalize

__all__ = ["analyze", "analyze_batch", "classify", "normalize"]
