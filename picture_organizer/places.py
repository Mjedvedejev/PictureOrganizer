"""Offline coordinate-to-place matching using the GeoNames city dataset."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

import geonamescache


# GeoNames stores country names in English. These common destinations keep the
# visible place labels natural in Slovenian; less common countries fall back to
# the GeoNames name.
COUNTRY_NAMES_SL = {
    "AT": "Avstrija",
    "AU": "Avstralija",
    "BA": "Bosna in Hercegovina",
    "BE": "Belgija",
    "CA": "Kanada",
    "CH": "Švica",
    "CN": "Kitajska",
    "CZ": "Češka",
    "DE": "Nemčija",
    "DK": "Danska",
    "ES": "Španija",
    "FI": "Finska",
    "FR": "Francija",
    "GB": "Združeno kraljestvo",
    "GR": "Grčija",
    "HR": "Hrvaška",
    "HU": "Madžarska",
    "IE": "Irska",
    "IS": "Islandija",
    "IT": "Italija",
    "JP": "Japonska",
    "ME": "Črna gora",
    "MK": "Severna Makedonija",
    "NL": "Nizozemska",
    "NO": "Norveška",
    "NZ": "Nova Zelandija",
    "PL": "Poljska",
    "PT": "Portugalska",
    "RS": "Srbija",
    "SE": "Švedska",
    "SI": "Slovenija",
    "SK": "Slovaška",
    "TR": "Turčija",
    "UA": "Ukrajina",
    "US": "Združene države Amerike",
}


@dataclass(frozen=True, slots=True)
class PlaceMatch:
    city: str
    country: str
    distance_km: float

    @property
    def label(self) -> str:
        return f"{self.city}, {self.country}"


def _distance_km(latitude_a: float, longitude_a: float, latitude_b: float, longitude_b: float) -> float:
    """Return the great-circle distance between two WGS84 coordinates."""

    earth_radius_km = 6371.0088
    latitude_delta = radians(latitude_b - latitude_a)
    longitude_delta = radians(longitude_b - longitude_a)
    latitude_a_rad = radians(latitude_a)
    latitude_b_rad = radians(latitude_b)
    haversine = (
        sin(latitude_delta / 2) ** 2
        + cos(latitude_a_rad) * cos(latitude_b_rad) * sin(longitude_delta / 2) ** 2
    )
    return 2 * earth_radius_km * asin(sqrt(haversine))


class PlaceResolver:
    """Find the nearest known city without making a network request."""

    def __init__(
        self,
        cities: Iterable[Mapping[str, object]] | None = None,
        countries: Mapping[str, Mapping[str, object]] | None = None,
    ) -> None:
        if cities is None or countries is None:
            cache = geonamescache.GeonamesCache(min_city_population=5000)
            if cities is None:
                cities = cache.get_cities().values()
            if countries is None:
                countries = cache.get_countries()

        self._countries = countries
        self._cities = tuple(
            (
                str(city["name"]),
                str(city["countrycode"]),
                float(city["latitude"]),
                float(city["longitude"]),
            )
            for city in cities
        )
        self._matches: dict[tuple[float, float], PlaceMatch] = {}

    def nearest_place(self, latitude: float, longitude: float) -> PlaceMatch:
        # The viewer groups coordinates to 0.1 degrees, so matching at the same
        # precision avoids repeating work for pictures taken in one area.
        cache_key = (round(latitude, 1), round(longitude, 1))
        cached = self._matches.get(cache_key)
        if cached is not None:
            return cached

        longitude_scale = max(cos(radians(latitude)), 0.01)
        best_city: tuple[str, str, float, float] | None = None
        best_score = float("inf")
        for city in self._cities:
            _, _, city_latitude, city_longitude = city
            latitude_delta = city_latitude - latitude
            longitude_delta = abs(city_longitude - longitude)
            longitude_delta = min(longitude_delta, 360 - longitude_delta)
            score = latitude_delta**2 + (longitude_delta * longitude_scale) ** 2
            if score < best_score:
                best_score = score
                best_city = city

        if best_city is None:
            raise LookupError("The offline place database contains no cities")

        city_name, country_code, city_latitude, city_longitude = best_city
        country = self._countries.get(country_code, {})
        country_name = COUNTRY_NAMES_SL.get(
            country_code, str(country.get("name", country_code))
        )
        match = PlaceMatch(
            city=city_name,
            country=country_name,
            distance_km=_distance_km(latitude, longitude, city_latitude, city_longitude),
        )
        self._matches[cache_key] = match
        return match
