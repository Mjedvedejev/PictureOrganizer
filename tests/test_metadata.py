from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image

from picture_organizer.metadata import (
    PhotoInfo,
    _degrees_to_decimal,
    _extract_gps,
    _parse_exif_datetime,
    group_label,
    iter_picture_paths,
    read_photo_metadata,
    sort_photos,
)
from picture_organizer.places import PlaceResolver, _distance_km


class MetadataTests(unittest.TestCase):
    def test_parse_standard_exif_date(self) -> None:
        self.assertEqual(
            _parse_exif_datetime("2024:02:03 10:11:12"),
            datetime(2024, 2, 3, 10, 11, 12),
        )

    def test_convert_southern_coordinate(self) -> None:
        coordinate = _degrees_to_decimal(((41, 1), (17, 1), (30, 1)), "S")
        self.assertAlmostEqual(coordinate or 0, -41.2916667, places=5)

    def test_extract_gps(self) -> None:
        latitude, longitude = _extract_gps(
            {
                1: "S",
                2: ((41, 1), (17, 1), (30, 1)),
                3: "E",
                4: ((174, 1), (46, 1), (0, 1)),
            }
        )
        self.assertAlmostEqual(latitude or 0, -41.2916667, places=5)
        self.assertAlmostEqual(longitude or 0, 174.7666667, places=5)

    def test_read_date_taken_from_jpeg(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            path = Path(temporary_folder) / "dated.jpg"
            exif = Image.Exif()
            exif[36867] = "2023:12:31 23:59:58"
            Image.new("RGB", (4, 4), "red").save(path, exif=exif)

            photo = read_photo_metadata(path)

            self.assertEqual(photo.taken_at, datetime(2023, 12, 31, 23, 59, 58))
            self.assertEqual(photo.date_source, "Date taken (EXIF)")

    def test_read_gps_from_jpeg(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            path = Path(temporary_folder) / "gps.jpg"
            exif = Image.Exif()
            exif[34853] = {
                1: "S",
                2: (41.0, 17.0, 30.0),
                3: "E",
                4: (174.0, 46.0, 0.0),
            }
            Image.new("RGB", (4, 4), "blue").save(path, exif=exif)

            photo = read_photo_metadata(path)

            self.assertAlmostEqual(photo.latitude or 0, -41.2916667, places=5)
            self.assertAlmostEqual(photo.longitude or 0, 174.7666667, places=5)

    def test_discovery_is_recursive_and_filters_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            folder = Path(temporary_folder)
            nested = folder / "nested"
            nested.mkdir()
            (folder / "notes.txt").write_text("not a picture", encoding="utf-8")
            Image.new("RGB", (2, 2)).save(folder / "one.JPG")
            Image.new("RGB", (2, 2)).save(nested / "two.png")

            discovered = list(iter_picture_paths(folder))

            self.assertEqual({path.name for path in discovered}, {"one.JPG", "two.png"})

    def test_sort_and_group(self) -> None:
        early = PhotoInfo(Path("early.jpg"), datetime(2020, 1, 1), "EXIF")
        late = PhotoInfo(Path("late.jpg"), datetime(2021, 2, 1), "EXIF", -41.2, 174.7)

        self.assertEqual(
            sort_photos([late, early], "Datum (od najstarejšega)"), [early, late]
        )
        self.assertEqual(group_label(late, "Mesec + lokacija"), "2021-02 — -41.2°, 174.7°")

    def test_resolved_location_is_used_for_group(self) -> None:
        photo = PhotoInfo(Path("ljubljana.jpg"), datetime(2026, 8, 1), "EXIF", 46.05, 14.51)
        self.assertEqual(
            group_label(photo, "Lokacija", "Ljubljana, Slovenija"),
            "Ljubljana, Slovenija",
        )

    def test_offline_place_resolver_finds_nearest_city(self) -> None:
        resolver = PlaceResolver(
            cities=(
                {"name": "Ljubljana", "countrycode": "SI", "latitude": 46.0569, "longitude": 14.5058},
                {"name": "Maribor", "countrycode": "SI", "latitude": 46.5547, "longitude": 15.6459},
            ),
            countries={"SI": {"name": "Slovenia"}},
        )

        match = resolver.nearest_place(46.0511, 14.5051)

        self.assertEqual(match.label, "Ljubljana, Slovenija")
        self.assertLess(match.distance_km, 1)

    def test_distance_between_ljubljana_and_maribor(self) -> None:
        distance = _distance_km(46.0569, 14.5058, 46.5547, 15.6459)
        self.assertAlmostEqual(distance, 104, delta=3)


if __name__ == "__main__":
    unittest.main()
