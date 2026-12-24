#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
root="$(pwd)/dist/pkg"
rm -rf "$root"
mkdir -p "$root/DEBIAN" "$root/usr/lib/stickyflow" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/metainfo" "$root/usr/share/icons/hicolor/scalable/apps"
cp -r stickyflow "$root/usr/lib/stickyflow/"
find "$root/usr/lib/stickyflow" -type d -name __pycache__ -prune -exec rm -rf {} +
cp data/io.github.stickyflow.StickyFlow.desktop "$root/usr/share/applications/"
cp data/io.github.stickyflow.StickyFlow.metainfo.xml "$root/usr/share/metainfo/"
cp data/icons/io.github.stickyflow.StickyFlow.svg "$root/usr/share/icons/hicolor/scalable/apps/"
cat > "$root/usr/bin/stickyflow" <<'SCRIPT'
#!/bin/sh
export PYTHONPATH=/usr/lib/stickyflow${PYTHONPATH:+:$PYTHONPATH}
exec python3 -m stickyflow "$@"
SCRIPT
chmod +x "$root/usr/bin/stickyflow"
cat > "$root/DEBIAN/control" <<'CONTROL'
Package: stickyflow
Version: 0.2.0
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, python3-cairo, gir1.2-pango-1.0
Maintainer: Rashidul <MRashidul@users.noreply.github.com>
Description: Local-first sticky notes for GNOME
 Native GTK4 dashboard, floating notes, checklists and reminders.
CONTROL
dpkg-deb --root-owner-group --build "$root" dist/stickyflow_0.2.0_all.deb
