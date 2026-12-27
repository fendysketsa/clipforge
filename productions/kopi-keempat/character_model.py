"""Authored face silhouettes and palettes for the comic character renderer."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class FaceModel:
    # Paths use the same local eye line and Bezier format as actors.face.
    contour: Callable[[float], tuple[tuple[float, ...], ...]]
    skin: tuple[str, str, str]  # shade, midtone, light
    iris: str
    eyelid_arch: float
    outer_corner: float
    outline_width: float


def harun_contour(jaw):
    chin = 105 + jaw * 6
    return (
        (-79, 6),
        (-93, -72, -44, -106, 24, -96),
        (76, -93, 91, -52, 81, -6),
        (92, 32, 77, 55, 75, 69),
        (67, 85, 63, chin, 44, chin),
        (19, chin + 1, -23, 91, -47, 67),
        (-68, 48, -75, 33, -79, 6),
    )


def nisa_contour(jaw):
    chin = 99 + jaw * 5
    return (
        (-73, 1),
        (-83, -67, -46, -101, 21, -94),
        (70, -92, 89, -46, 80, -7),
        (88, 25, 76, 49, 69, 63),
        (62, 79, 53, chin, 38, chin),
        (14, chin-1, -20, 84, -44, 62),
        (-64, 44, -73, 24, -73, 1),
    )


HARUN_FACE = FaceModel(harun_contour, ("#ae5940", "#d98a58", "#efad78"), "#915138",
                       eyelid_arch=12, outer_corner=3, outline_width=3)
NISA_FACE = FaceModel(nisa_contour, ("#cf7250", "#f1ad78", "#ffcca0"), "#a8643f",
                      eyelid_arch=15, outer_corner=1, outline_width=2.65)
