# StickyFlow

**Capture Ideas. Stay Organised.** A local-first GTK 4 and Libadwaita notes app for Ubuntu GNOME, by **Rashidul**.

## Features

- Dashboard with visible navigation labels, grid/list views, colour and category filters, search, pinning, favorites, archive, trash, and custom ordering controls.
- Floating note windows with autosaved titles and content, pastel colours, note size persistence, persistent inline formatting, categories, tags, and individual export.
- Interactive checklists with completion, reorder, remove, duplicate, and clear-completed actions.
- One-time, daily, and weekly reminders through GNOME notifications while the application runs.
- SQLite storage, versioned migration, JSON backup/restore, scheduled local backups, and configurable Trash retention.
- Light, dark, and system themes. Data stays on the computer; there is no account, telemetry, or network sync.

## Install

Ubuntu 24.04 or newer is recommended. Dependencies: `python3`, `python3-gi`, `python3-cairo`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, and `gir1.2-pango-1.0`. The app relies on GTK/Libadwaita APIs that may be unavailable on Ubuntu 22.04.

```sh
sudo apt install python3 python3-gi python3-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-pango-1.0
sh install.sh
~/.local/bin/stickyflow
```

Build and install the Debian package:

```sh
sh packaging/debian/build-deb.sh
sudo apt install ./dist/stickyflow_0.2.0_all.deb
```

The Flatpak manifest is `packaging/flatpak/io.github.stickyflow.StickyFlow.yml`. It requires Flatpak Builder and the GNOME 47 runtime and SDK. Those tools were unavailable in the development environment, so the manifest has not been validated with a Flatpak build.

Uninstall a source install with `sh uninstall.sh`; your notes are retained. Uninstall the Debian package with `sudo apt remove stickyflow`.

## User guide

Use **New note** or Ctrl+N to create a note. The checklist button creates a to-do note. Click a card to open its independent window. The sidebar switches sections; the search box searches titles, text, tags, and categories. Right-click a card for actions including duplicate, archive, trash, and order changes. In a note window, use the colour button or menu for categories, tags, reminders, and export. Select text, then use the formatting toolbar or Ctrl+B/I/U for bold, italic, and underline. The editor also supports strikethrough, highlight, lists, undo, and redo. Formatting is stored with each note. Ctrl+Z and Ctrl+Shift+Z undo and redo. Exports support `.txt`, `.md`, and `.pdf`. The application menu imports `.json`, `.txt`, and `.md`; it also exports all notes as JSON and creates or restores a full SQLite backup.

Reminders use local `YYYY-MM-DD HH:MM` time. The app checks while running and checks again when relaunched, so overdue reminders are shown after launch. There is no background daemon when StickyFlow is closed. Automatic backups are made when the app starts or during its hourly housekeeping check. Preferences control backup frequency and Trash retention.

## Data and privacy

Data is stored in `$XDG_DATA_HOME/stickyflow/notes.db`, normally `~/.local/share/stickyflow/notes.db`. The app sets the data directory to mode `0700` and database to `0600`. Backups are stored in a private `backups` subdirectory by default. Keep JSON exports in a private location if they contain sensitive notes.

## Development

Run from source with `python3 -m stickyflow`. Run automated tests with `python3 -m unittest discover -s tests -v`. `stickyflow/store.py` manages SQLite and migrations; `stickyflow/app.py` manages GTK windows; `stickyflow/reminders.py` handles repeat scheduling; `stickyflow/transfer.py` handles per-note file export. `meson.build` provides a source build layout. Migrations use SQLite `PRAGMA user_version`; version 2 adds a full-text index and triggers; version 3 stores rich-text spans.

## Performance check

A local SQLite benchmark with 5,000 short notes took 1.30 seconds to insert and 1.72 ms to search for one title on this development machine. This measures storage operations only; dashboard rendering at that scale has not been benchmarked.

## Known limits

Hyperlinks and automatic link detection are not implemented. Card ordering uses menu actions, rather than drag-and-drop. On Wayland, window placement and always-on-top are controlled by the compositor and are not offered here. Global shortcuts and notifications while the app is closed require desktop services that are not included. GUI behavior on Wayland/X11, Flatpak installation, and Ubuntu 22.04 have not been verified in this sandbox.
