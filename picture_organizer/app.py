"""Tkinter photo viewer application."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk, UnidentifiedImageError

from .metadata import (
    PhotoInfo,
    group_label,
    iter_picture_paths,
    read_photo_metadata,
    sort_photos,
    UNKNOWN_LOCATION_LABEL,
)
from .places import PlaceResolver


APP_NAME = "Organizator slik"
SORT_OPTIONS = (
    "Datum (od najstarejšega)",
    "Datum (od najnovejšega)",
    "Lokacija, nato datum",
)
GROUP_OPTIONS = ("Mesec", "Lokacija", "Mesec + lokacija")
ALL_PHOTOS_KEY = "All photos"
ALL_PHOTOS_LABEL = "Vse slike"
LIGHT_BLUE = "#eaf6ff"
BUTTON_BLUE = "#c9e8f7"
BUTTON_BLUE_ACTIVE = "#9ed5ee"
TEXT_BLUE = "#163247"


class PictureOrganizerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1100x720")
        self.root.minsize(760, 500)

        self.photos: list[PhotoInfo] = []
        self.visible_photos: list[PhotoInfo] = []
        self.current_index = 0
        self.current_tk_image: ImageTk.PhotoImage | None = None
        self.current_pil_image: Image.Image | None = None
        self.current_group = ALL_PHOTOS_KEY
        self.location_names: dict[str, str] = {}
        self.place_resolver: PlaceResolver | None = None
        self.scan_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.scan_generation = 0
        self.resize_job: str | None = None
        self.loading_popup: tk.Toplevel | None = None
        self.loading_label: tk.Label | None = None
        self.loading_progress: ttk.Progressbar | None = None

        self.sort_var = tk.StringVar(value=SORT_OPTIONS[0])
        self.group_var = tk.StringVar(value=GROUP_OPTIONS[0])
        self.status_var = tk.StringVar(value="Izberite mapo za začetek")
        self.title_var = tk.StringVar(value="Slika ni izbrana")
        self.date_var = tk.StringVar(value="")
        self.location_var = tk.StringVar(value="")

        self._configure_style()
        self._build_ui()
        self._bind_shortcuts()
        self.root.after(100, self._poll_scan_queue)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        self.root.configure(background=LIGHT_BLUE)
        style.configure("TFrame", background=LIGHT_BLUE)
        style.configure("TLabel", background=LIGHT_BLUE, foreground=TEXT_BLUE)
        style.configure("Title.TLabel", background=LIGHT_BLUE, foreground=TEXT_BLUE,
                        font=("Segoe UI", 12, "bold"))
        style.configure("Metadata.TLabel", background=LIGHT_BLUE, foreground=TEXT_BLUE,
                        font=("Segoe UI", 16, "bold"))
        style.configure("Muted.TLabel", background=LIGHT_BLUE, foreground="#456273")
        style.configure("Action.TButton", background=BUTTON_BLUE, foreground=TEXT_BLUE,
                        font=("Segoe UI", 10, "bold"), padding=(14, 9), borderwidth=1)
        style.map("Action.TButton", background=[("active", BUTTON_BLUE_ACTIVE),
                                                   ("pressed", BUTTON_BLUE_ACTIVE)])
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("TCombobox", fieldbackground="#ffffff", foreground=TEXT_BLUE)

    def _build_ui(self) -> None:
        toolbar = ttk.Frame(self.root, padding=(10, 10, 10, 8))
        toolbar.pack(fill=tk.X)

        ttk.Button(toolbar, text="Odpri mapo …", style="Action.TButton",
                   command=self.choose_folder).pack(side=tk.LEFT)
        ttk.Label(toolbar, text="Razvrsti:", padding=(18, 0, 5, 0)).pack(side=tk.LEFT)
        sort_box = ttk.Combobox(
            toolbar,
            textvariable=self.sort_var,
            values=SORT_OPTIONS,
            state="readonly",
            width=21,
        )
        sort_box.pack(side=tk.LEFT)
        sort_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_groups())

        ttk.Label(toolbar, text="Združi po:", padding=(18, 0, 5, 0)).pack(side=tk.LEFT)
        group_box = ttk.Combobox(
            toolbar,
            textvariable=self.group_var,
            values=GROUP_OPTIONS,
            state="readonly",
            width=18,
        )
        group_box.pack(side=tk.LEFT)
        group_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_groups())

        content = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        content.pack(fill=tk.BOTH, expand=True, padx=10)

        sidebar = ttk.Frame(content, width=260)
        content.add(sidebar, weight=0)
        ttk.Label(sidebar, text="Skupine", style="Title.TLabel", padding=(4, 4, 4, 8)).pack(
            anchor=tk.W
        )

        list_frame = ttk.Frame(sidebar)
        list_frame.pack(fill=tk.BOTH, expand=True)
        self.group_list = tk.Listbox(
            list_frame,
            activestyle="none",
            borderwidth=0,
            highlightthickness=1,
            exportselection=False,
            font=("Segoe UI", 10),
        )
        group_scroll = ttk.Scrollbar(list_frame, command=self.group_list.yview)
        self.group_list.configure(yscrollcommand=group_scroll.set)
        self.group_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        group_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.group_list.bind("<<ListboxSelect>>", self._on_group_selected)

        viewer = ttk.Frame(content)
        content.add(viewer, weight=1)

        self.image_panel = tk.Label(
            viewer,
            text="Odprite mapo s slikami",
            background="#202124",
            foreground="#dddddd",
            font=("Segoe UI", 14),
            compound=tk.CENTER,
            anchor=tk.CENTER,
        )
        self.image_panel.pack(fill=tk.BOTH, expand=True)
        self.image_panel.bind("<Configure>", self._schedule_image_resize)

        information = ttk.Frame(viewer, padding=(6, 9, 6, 5))
        information.pack(fill=tk.X)
        ttk.Label(information, textvariable=self.title_var, style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(information, textvariable=self.date_var, style="Metadata.TLabel").pack(
            anchor=tk.W, pady=(6, 0)
        )
        ttk.Label(information, textvariable=self.location_var, style="Metadata.TLabel").pack(
            anchor=tk.W, pady=(2, 0)
        )

        navigation = ttk.Frame(viewer, padding=(6, 2, 6, 8))
        navigation.pack(fill=tk.X)
        self.previous_button = ttk.Button(navigation, text="← Prejšnja", style="Action.TButton",
                                          command=self.previous_photo)
        self.previous_button.pack(side=tk.LEFT)
        self.counter_label = ttk.Label(navigation, text="0 / 0", anchor=tk.CENTER)
        self.counter_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.next_button = ttk.Button(navigation, text="Naslednja →", style="Action.TButton",
                                      command=self.next_photo)
        self.next_button.pack(side=tk.RIGHT)

        status_bar = ttk.Frame(self.root, relief=tk.SUNKEN, padding=(8, 4))
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        status = ttk.Label(
            status_bar,
            textvariable=self.status_var,
            anchor=tk.W,
        )
        status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(status_bar, text="Podatki o krajih: GeoNames, CC BY 4.0").pack(side=tk.RIGHT)
        self._update_navigation()

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Left>", lambda _event: self.previous_photo())
        self.root.bind("<Right>", lambda _event: self.next_photo())
        self.root.bind("<Control-o>", lambda _event: self.choose_folder())
        self.root.bind("<F5>", lambda _event: self._reload_current_folder())

    def choose_folder(self) -> None:
        selected = filedialog.askdirectory(title="Izberite mapo s slikami")
        if selected:
            self.load_folder(Path(selected))

    def _reload_current_folder(self) -> None:
        current = getattr(self, "current_folder", None)
        if current is not None:
            self.load_folder(current)

    def load_folder(self, folder: Path) -> None:
        self.current_folder = folder
        self.scan_generation += 1
        generation = self.scan_generation
        self.photos = []
        self.visible_photos = []
        self.current_index = 0
        self.group_list.delete(0, tk.END)
        self.image_panel.configure(image="", text="Nalagam slike …")
        self.title_var.set(folder.name)
        self.date_var.set("")
        self.location_var.set("")
        self.status_var.set(f"Nalagam slike iz mape {folder} …")
        self._show_loading_popup()
        self._update_navigation()

        worker = threading.Thread(
            target=self._scan_worker,
            args=(folder, generation),
            daemon=True,
            name="picture-scanner",
        )
        worker.start()

    def _scan_worker(self, folder: Path, generation: int) -> None:
        try:
            paths = list(iter_picture_paths(folder))
            total = len(paths)
            self.scan_queue.put(("scan_started", (generation, total)))
            photos: list[PhotoInfo] = []
            for number, path in enumerate(paths, start=1):
                photos.append(read_photo_metadata(path))
                if number == total or number % 20 == 0:
                    self.scan_queue.put(("progress", (generation, number, total)))
            self.scan_queue.put(("complete", (generation, photos)))
        except (OSError, PermissionError) as error:
            self.scan_queue.put(("error", (generation, str(error))))

    def _poll_scan_queue(self) -> None:
        try:
            while True:
                event, payload = self.scan_queue.get_nowait()
                generation = payload[0]  # type: ignore[index]
                if generation != self.scan_generation:
                    continue
                if event == "scan_started":
                    _, total = payload  # type: ignore[misc]
                    self._update_loading_popup(0, total)
                elif event == "progress":
                    _, number, total = payload  # type: ignore[misc]
                    self._update_loading_popup(number, total)
                    self.status_var.set(f"Nalagam slike … {number} / {total}")
                elif event == "complete":
                    _, photos = payload  # type: ignore[misc]
                    self._hide_loading_popup()
                    self.photos = photos
                    self._refresh_groups()
                    self.status_var.set(f"Naloženih slik: {len(photos)} · {self.current_folder}")
                    self._start_place_resolution(generation)
                elif event == "places_progress":
                    _, number, total = payload  # type: ignore[misc]
                    self.status_var.set(f"Določam imena krajev … {number} / {total}")
                elif event == "places_complete":
                    _, location_names = payload  # type: ignore[misc]
                    self.location_names.update(location_names)
                    self._refresh_groups()
                    self.status_var.set(
                        f"Naloženih slik: {len(self.photos)} · {self.current_folder}"
                    )
                elif event == "places_error":
                    _, error_message = payload  # type: ignore[misc]
                    self.status_var.set(f"Imen krajev ni mogoče določiti: {error_message}")
                elif event == "error":
                    _, error_message = payload  # type: ignore[misc]
                    self._hide_loading_popup()
                    self.status_var.set("Mape ni mogoče prebrati")
                    messagebox.showerror(APP_NAME, str(error_message))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_scan_queue)

    def _show_loading_popup(self) -> None:
        self._hide_loading_popup()
        popup = tk.Toplevel(self.root)
        popup.title("Nalagam slike")
        popup.transient(self.root)
        popup.resizable(False, False)
        popup.protocol("WM_DELETE_WINDOW", lambda: None)

        body = ttk.Frame(popup, padding=(24, 18, 24, 18))
        body.pack(fill=tk.BOTH, expand=True)
        self.loading_label = tk.Label(
            body,
            text="Nalagam slike\n0 / ?",
            font=("Segoe UI", 14, "bold"),
            justify=tk.CENTER,
        )
        self.loading_label.pack(pady=(0, 12))
        self.loading_progress = ttk.Progressbar(body, mode="determinate", length=280)
        self.loading_progress.pack(fill=tk.X)

        self.loading_popup = popup
        self.root.update_idletasks()
        popup.update_idletasks()
        x = self.root.winfo_rootx() + max((self.root.winfo_width() - popup.winfo_width()) // 2, 0)
        y = self.root.winfo_rooty() + max((self.root.winfo_height() - popup.winfo_height()) // 2, 0)
        popup.geometry(f"+{x}+{y}")
        popup.grab_set()

    def _update_loading_popup(self, number: int, total: int) -> None:
        if self.loading_popup is None or self.loading_label is None or self.loading_progress is None:
            return
        shown_total = f"{total:,}".replace(",", ".")
        shown_number = f"{number:,}".replace(",", ".")
        self.loading_label.configure(text=f"Nalagam slike\n{shown_number} / {shown_total}")
        self.loading_progress.configure(maximum=max(total, 1), value=number)
        self.loading_popup.update_idletasks()

    def _hide_loading_popup(self) -> None:
        if self.loading_popup is not None:
            try:
                if self.loading_popup.grab_current() == self.loading_popup:
                    self.loading_popup.grab_release()
            except tk.TclError:
                pass
            self.loading_popup.destroy()
        self.loading_popup = None
        self.loading_label = None
        self.loading_progress = None

    def _start_place_resolution(self, generation: int) -> None:
        locations: dict[str, tuple[float, float]] = {}
        for photo in self.photos:
            if (
                photo.has_location
                and photo.location_group not in self.location_names
                and photo.latitude is not None
                and photo.longitude is not None
            ):
                locations.setdefault(photo.location_group, (photo.latitude, photo.longitude))
        if not locations:
            return

        worker = threading.Thread(
            target=self._place_worker,
            args=(locations, generation),
            daemon=True,
            name="place-resolver",
        )
        worker.start()

    def _place_worker(
        self, locations: dict[str, tuple[float, float]], generation: int
    ) -> None:
        try:
            resolver = self.place_resolver or PlaceResolver()
            self.place_resolver = resolver
            resolved: dict[str, str] = {}
            total = len(locations)
            for number, (group, coordinates) in enumerate(locations.items(), start=1):
                match = resolver.nearest_place(*coordinates)
                resolved[group] = match.label
                if number == total or number % 10 == 0:
                    self.scan_queue.put(("places_progress", (generation, number, total)))
            self.scan_queue.put(("places_complete", (generation, resolved)))
        except (LookupError, OSError, TypeError, ValueError) as error:
            self.scan_queue.put(("places_error", (generation, str(error))))

    def _refresh_groups(self) -> None:
        sorted_photos = sort_photos(self.photos, self.sort_var.get())
        grouped: dict[str, list[PhotoInfo]] = {}
        for photo in sorted_photos:
            resolved_location = self.location_names.get(photo.location_group)
            grouped.setdefault(
                group_label(photo, self.group_var.get(), resolved_location), []
            ).append(photo)

        self.grouped_photos = {ALL_PHOTOS_KEY: sorted_photos, **grouped}
        selected_group = (
            self.current_group
            if self.current_group in self.grouped_photos
            else ALL_PHOTOS_KEY
        )

        self.group_list.delete(0, tk.END)
        for label, photos in self.grouped_photos.items():
            display_label = ALL_PHOTOS_LABEL if label == ALL_PHOTOS_KEY else label
            self.group_list.insert(tk.END, f"{display_label}  ({len(photos)} slik)")
        selected_index = list(self.grouped_photos).index(selected_group)
        self.group_list.selection_set(selected_index)
        self.group_list.activate(selected_index)
        self.group_list.see(selected_index)
        self._select_group(selected_group)

    def _on_group_selected(self, _event: tk.Event[tk.Misc]) -> None:
        selection = self.group_list.curselection()
        if not selection:
            return
        group_name = list(self.grouped_photos)[selection[0]]
        self._select_group(group_name)

    def _select_group(self, group_name: str) -> None:
        self.current_group = group_name
        self.visible_photos = self.grouped_photos.get(group_name, [])
        self.current_index = 0
        self.show_current_photo()

    def previous_photo(self) -> None:
        if self.visible_photos:
            self.current_index = (self.current_index - 1) % len(self.visible_photos)
            self.show_current_photo()

    def next_photo(self) -> None:
        if self.visible_photos:
            self.current_index = (self.current_index + 1) % len(self.visible_photos)
            self.show_current_photo()

    def show_current_photo(self) -> None:
        if not self.visible_photos:
            self.current_pil_image = None
            self.current_tk_image = None
            self.image_panel.configure(image="", text="Ni najdenih podprtih slik")
            self.title_var.set("Slika ni izbrana")
            self.date_var.set("")
            self.location_var.set("")
            self._update_navigation()
            return

        photo = self.visible_photos[self.current_index]
        try:
            with Image.open(photo.path) as source:
                prepared = ImageOps.exif_transpose(source)
                if getattr(prepared, "n_frames", 1) > 1:
                    prepared.seek(0)
                self.current_pil_image = prepared.convert("RGBA")
            self._render_current_image()
        except (OSError, UnidentifiedImageError, ValueError) as error:
            self.current_pil_image = None
            self.current_tk_image = None
            self.image_panel.configure(
                image="", text=f"Slike ni mogoče prikazati\n{error}"
            )

        self.title_var.set(photo.path.name)
        resolved_location = self.location_names.get(photo.location_group)
        self.date_var.set(f"{photo.taken_at:%d. %m. %Y}")
        self.location_var.set(resolved_location or UNKNOWN_LOCATION_LABEL)
        self.status_var.set(str(photo.path))
        self._update_navigation()

    def _schedule_image_resize(self, _event: tk.Event[tk.Misc]) -> None:
        if self.resize_job is not None:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(100, self._render_current_image)

    def _render_current_image(self) -> None:
        self.resize_job = None
        if self.current_pil_image is None:
            return
        width = max(self.image_panel.winfo_width() - 24, 100)
        height = max(self.image_panel.winfo_height() - 24, 100)
        display = self.current_pil_image.copy()
        display.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.current_tk_image = ImageTk.PhotoImage(display)
        self.image_panel.configure(image=self.current_tk_image, text="")

    def _update_navigation(self) -> None:
        count = len(self.visible_photos)
        current = self.current_index + 1 if count else 0
        self.counter_label.configure(text=f"{current} / {count}")
        state = tk.NORMAL if count > 1 else tk.DISABLED
        self.previous_button.configure(state=state)
        self.next_button.configure(state=state)


def main() -> None:
    root = tk.Tk()
    PictureOrganizerApp(root)
    root.mainloop()
