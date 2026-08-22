"""Image discovery and EXIF metadata extraction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from PIL import Image, UnidentifiedImageError


SUPPORTED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
    ".bmp",
    ".gif",
}

DATE_TIME_ORIGINAL = 36867
DATE_TIME_DIGITIZED = 36868
DATE_TIME = 306
GPS_INFO = 34853
UNKNOWN_LOCATION_LABEL = "Nedefinirana lokacija"


@dataclass(frozen=True, slots=True)
class PhotoInfo:
    """The metadata needed by the viewer for a single image."""

    path: Path
    taken_at: datetime
    date_source: str
    latitude: float | None = None
    longitude: float | None = None

    @property
    def has_location(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def location_label(self) -> str:
        if not self.has_location:
            return UNKNOWN_LOCATION_LABEL
        assert self.latitude is not None and self.longitude is not None
        return f"{self.latitude:.4f}°, {self.longitude:.4f}°"

    @property
    def location_group(self) -> str:
        """Return an offline, approximate area bucket (roughly 50-100 km)."""

        if not self.has_location:
            return UNKNOWN_LOCATION_LABEL
        assert self.latitude is not None and self.longitude is not None
        return f"{self.latitude:.1f}°, {self.longitude:.1f}°"


def iter_picture_paths(folder: Path) -> Iterable[Path]:
    """Yield supported image paths recursively in a deterministic order."""

    for path in sorted(folder.rglob("*"), key=lambda item: str(item).casefold()):
        if path.is_file() and path.suffix.casefold() in SUPPORTED_EXTENSIONS:
            yield path


def _parse_exif_datetime(value: object) -> datetime | None:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    if not isinstance(value, str):
        return None

    cleaned = value.strip().strip("\x00")
    # Cameras normally use the first form. The others make phone/exported
    # metadata a little more forgiving without adding another dependency.
    for date_format in (
        "%Y:%m:%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            return datetime.strptime(cleaned[:19], date_format)
        except ValueError:
            continue
    return None


def _as_float(value: object) -> float:
    if isinstance(value, tuple) and len(value) == 2:
        numerator, denominator = value
        return float(numerator) / float(denominator)
    return float(value)  # Pillow's IFDRational is float-compatible.


def _degrees_to_decimal(parts: Sequence[object], reference: object) -> float | None:
    if len(parts) != 3:
        return None
    try:
        degrees, minutes, seconds = (_as_float(part) for part in parts)
        coordinate = degrees + minutes / 60 + seconds / 3600
    except (TypeError, ValueError, ZeroDivisionError):
        return None

    if isinstance(reference, bytes):
        reference = reference.decode("ascii", errors="ignore")
    if str(reference).upper() in {"S", "W"}:
        coordinate *= -1
    return coordinate


def _extract_gps(gps: object) -> tuple[float | None, float | None]:
    if not isinstance(gps, Mapping):
        return None, None

    latitude_parts = gps.get(2)
    longitude_parts = gps.get(4)
    if not isinstance(latitude_parts, Sequence) or not isinstance(
        longitude_parts, Sequence
    ):
        return None, None

    latitude = _degrees_to_decimal(latitude_parts, gps.get(1, "N"))
    longitude = _degrees_to_decimal(longitude_parts, gps.get(3, "E"))
    return latitude, longitude


def read_photo_metadata(path: Path) -> PhotoInfo:
    """Read date and GPS EXIF data, safely falling back to file modified time."""

    file_date = datetime.fromtimestamp(path.stat().st_mtime)
    taken_at = file_date
    date_source = "File modified"
    latitude: float | None = None
    longitude: float | None = None

    try:
        with Image.open(path) as image:
            exif = image.getexif()
            if exif:
                for tag in (DATE_TIME_ORIGINAL, DATE_TIME_DIGITIZED, DATE_TIME):
                    parsed = _parse_exif_datetime(exif.get(tag))
                    if parsed is not None:
                        taken_at = parsed
                        date_source = "Date taken (EXIF)"
                        break

                try:
                    gps = exif.get_ifd(GPS_INFO)
                except (AttributeError, KeyError, TypeError):
                    gps = exif.get(GPS_INFO)
                latitude, longitude = _extract_gps(gps)
    except (OSError, UnidentifiedImageError, ValueError, SyntaxError):
        # A file with a supported extension can still be damaged or contain
        # unusual metadata. It remains visible using its file timestamp.
        pass

    return PhotoInfo(
        path=path,
        taken_at=taken_at,
        date_source=date_source,
        latitude=latitude,
        longitude=longitude,
    )


def scan_folder(folder: Path) -> list[PhotoInfo]:
    return [read_photo_metadata(path) for path in iter_picture_paths(folder)]


def sort_photos(photos: Iterable[PhotoInfo], mode: str) -> list[PhotoInfo]:
    items = list(photos)
    path_key = lambda photo: str(photo.path).casefold()

    if mode == "Datum (od najnovejšega)":
        return sorted(items, key=lambda photo: (photo.taken_at, path_key(photo)), reverse=True)
    if mode == "Lokacija, nato datum":
        return sorted(
            items,
            key=lambda photo: (
                not photo.has_location,
                photo.latitude if photo.latitude is not None else 999.0,
                photo.longitude if photo.longitude is not None else 999.0,
                photo.taken_at,
                path_key(photo),
            ),
        )
    return sorted(items, key=lambda photo: (photo.taken_at, path_key(photo)))


def group_label(photo: PhotoInfo, mode: str, resolved_location: str | None = None) -> str:
    location = resolved_location or photo.location_group
    if mode == "Lokacija":
        return location
    if mode == "Mesec + lokacija":
        return f"{photo.taken_at:%Y-%m} — {location}"
    return photo.taken_at.strftime("%Y-%m")
