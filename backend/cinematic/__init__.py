"""Local-first cinematic animation engine for ClipForge.

Topic -> understanding -> storyboard -> articulated animation -> cinematic
camera -> audio -> ffmpeg -> validated MP4. No paid API is required.
"""
from .pipeline import generate, generate_from_storyboard

__all__ = ['generate', 'generate_from_storyboard']
