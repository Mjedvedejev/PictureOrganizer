# Picture Organizer

A small, offline Windows photo viewer that reads image metadata and lets you browse
photos sorted or grouped by date and GPS location.

## Features

- Recursively scans a folder for JPEG, PNG, TIFF, WebP, BMP, and GIF images.
- Uses EXIF **Date Taken**, falling back to the file's modified time.
- Reads EXIF GPS coordinates without uploading photos or calling an online service.
- Converts GPS coordinates to a nearby city and country using an offline GeoNames
  dataset (for example, `Ljubljana, Slovenija`).
- Sorts by oldest date, newest date, or location followed by date.
- Groups by month, approximate GPS area, or month plus area.
- Corrects EXIF orientation and resizes large images to fit the window.
- Scans in the background so the interface stays responsive.

The location group starts as an approximate coordinate bucket and is then matched to
the nearest city in the bundled offline database. This keeps the program completely
offline. Images whose metadata has been stripped appear under `Nedefinirana lokacija`.
For remote areas, the displayed city is the nearest known populated place and may not
be the exact municipality.

## Run from source

Python 3.10 or newer is recommended.

```powershell
python -m pip install -r requirements.txt
python main.py
```

Use **Odpri mapo …**, then choose how to sort and group the pictures. The Left and
Right arrow keys move between pictures; `Ctrl+O` opens a folder and `F5` rescans it.

## Build the Windows executable

```powershell
python -m pip install -r requirements.txt
.\build.ps1
```

If Python is not on `PATH`, pass its full path:

```powershell
.\build.ps1 -PythonPath "C:\Path\To\python.exe"
```

The self-contained GUI executable is written to `dist\PictureOrganizer.exe`.
PyInstaller must build on Windows to produce a Windows `.exe`.

## Metadata and format notes

- GPS is commonly retained in original phone/camera JPEGs, but messaging apps and
  social networks often remove it.
- PNG, BMP, GIF, and edited/exported images often have no EXIF Date Taken or GPS.
- HEIC/HEIF is intentionally not included because Pillow needs an additional codec.
- The viewer never changes, moves, or deletes the selected pictures.

## Place-name data

Place names are derived offline from [GeoNames](https://www.geonames.org/), provided
under the [Creative Commons Attribution 4.0 license](https://creativecommons.org/licenses/by/4.0/).
The packaged dataset includes cities with a population of at least 5,000. No GPS
coordinates or photo information are sent over the internet.

## Windows File Explorer grouping

Explorer can sort or group a folder using metadata columns such as **Date taken**.
In a Pictures folder, right-click a blank area and use **Group by > Date taken**, or
switch to Details view, add the Date taken column, and sort it. The grouping choice
is a view setting; it does not create separate folders.

Location is less consistent. Explorer can expose GPS-related columns when the files
contain GPS EXIF metadata, but it does not provide a dependable, automatic
country/trip group such as "New Zealand" from raw coordinates. For a durable trip
group in Explorer, the practical options are:

1. Put the trip in its own folder (for example, `Pictures\Trips\New Zealand 2026`).
2. Add a tag such as `New Zealand` in file Properties > Details. Group by **Tags**
   and sort by **Date taken** inside the group, or search for
   `System.Keywords:"New Zealand"`. Metadata write support varies by image format.
3. Use a saved Explorer search for a date range and/or tag.

Folder names are the most portable choice. Tags preserve the original folder layout,
but they require metadata to be written to each compatible file.

Explorer supports one grouping property at a time, so the closest native equivalent
to nested location/date subsections is **Group by Tags**, then **Sort by Date taken**.
It does not reverse-geocode GPS coordinates into country names or automatically infer
trip boundaries. That conclusion follows from Microsoft's documented photo property
model: GPS is exposed as numeric latitude/longitude, while human labels are separate
keyword/tag metadata.

Microsoft references:

- [File Explorer in Windows](https://support.microsoft.com/en-us/windows/experience/fileexplorer/file-explorer-in-windows)
- [Windows image metadata](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/image-metadata)
- [GPS latitude photo property](https://learn.microsoft.com/en-us/uwp/api/windows.storage.fileproperties.imageproperties.latitude)
- [Tags (`System.Keywords`) property](https://learn.microsoft.com/en-us/windows/win32/properties/props-system-keywords)
- [JPEG/TIFF tag metadata policy](https://learn.microsoft.com/en-us/windows/win32/wic/-wic-photoprop-system-keywords)

## Tests

```powershell
python -m unittest discover -s tests -v
```
