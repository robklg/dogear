"""The pictures that the evaluation of pages sends: a photo as the app sends it, turned or cut.

`sips` of macOS makes them, in a temporary directory outside the repository that
is removed again. A photo goes through BMP first: `sips` keeps the EXIF
orientation of a HEIC as a tag and leaves the pixels lying, and a BMP has the
pixels upright and no tag. A fault holds no file name and no path (EVAL-004).
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol, override

from evals.underlines import PhotosError

SIPS = "/usr/bin/sips"
# The values of `web/src/photo-scaler.ts`.
LONGEST_SIDE = 2048
QUALITY = 85

# Left, top, right and bottom as shares of the upright picture.
type Box = tuple[float, float, float, float]


class PictureError(Exception):
    """A photo of which no picture can be made."""


class Pictures(Protocol):
    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        """The photo as a JPEG as the app sends it, turned clockwise, or cut to a box."""
        ...


@dataclass(frozen=True)
class Crop:
    height: int
    width: int
    y: int
    x: int


def crop_of(box: Box, width: int, height: int) -> Crop:
    """The box in pixels of a picture of this size."""
    left, top, right, bottom = box
    x, y = round(left * width), round(top * height)
    wide, high = round(right * width) - x, round(bottom * height) - y
    # An offset of zero in both cuts the centre.
    if x == 0 and y == 0:
        x, y = 1, 1
        wide, high = min(wide, width - 1), min(high, height - 1)
    # An offset of zero from the left down to the bottom cuts nothing, with status 0.
    elif x == 0 and y + high >= height:
        x, wide = 1, min(wide, width - 1)
    return Crop(max(high, 1), max(wide, 1), y, x)


def bmp_arguments(photo: Path, bmp: Path) -> tuple[str, ...]:
    return ("-s", "format", "bmp", "-Z", str(LONGEST_SIDE), str(photo), "--out", str(bmp))


def jpeg_arguments(bmp: Path, jpeg: Path, degrees: int, crop: Crop | None) -> tuple[str, ...]:
    turned = ("-r", str(degrees)) if degrees else ()
    cut = (
        ("-c", str(crop.height), str(crop.width), "--cropOffset", str(crop.y), str(crop.x))
        if crop
        else ()
    )
    options = ("-s", "format", "jpeg", "-s", "formatOptions", str(QUALITY))
    return (*options, *turned, *cut, str(bmp), "--out", str(jpeg))


def _size_of(bmp: Path) -> tuple[int, int]:
    """The width and the height from the header of a BMP; the height is negative top down."""
    header = bmp.read_bytes()[18:26]
    width = int.from_bytes(header[:4], "little", signed=True)
    height = int.from_bytes(header[4:], "little", signed=True)
    return width, abs(height)


def _made(picture: Path) -> None:
    # `sips` can report a fault and still end with status 0.
    if not picture.is_file():
        raise PictureError


def _installed(command: str) -> None:
    if not Path(command).is_file():
        raise PhotosError("sips is missing, so no picture can be made: this set needs macOS.")


def _absolute(photo: Path) -> Path:
    # So that a name is never read as an option.
    return photo.absolute()


class Sips(Pictures):
    def __init__(self, command: str = SIPS) -> None:
        self._command: str = command

    @override
    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        _installed(self._command)
        with TemporaryDirectory(prefix="dogear-pages-") as directory:
            bmp, jpeg = Path(directory) / "a.bmp", Path(directory) / "a.jpg"
            await self._run(bmp_arguments(_absolute(photo), bmp), bmp)
            crop = None if box is None else crop_of(box, *_size_of(bmp))
            await self._run(jpeg_arguments(bmp, jpeg, degrees, crop), jpeg)
            return jpeg.read_bytes()

    async def _run(self, arguments: tuple[str, ...], made: Path) -> None:
        # Without a shell, and silent: `sips` prints the paths.
        process = await asyncio.create_subprocess_exec(
            self._command,
            *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if await process.wait() != 0:
            raise PictureError
        _made(made)
