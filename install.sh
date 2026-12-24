#!/bin/sh
set -eu
prefix="${PREFIX:-$HOME/.local}"
mkdir -p "$prefix/lib/stickyflow" "$prefix/bin" "$prefix/share/applications" "$prefix/share/metainfo" "$prefix/share/icons/hicolor/scalable/apps"
cp -r stickyflow "$prefix/lib/stickyflow/"
cp data/io.github.stickyflow.StickyFlow.desktop "$prefix/share/applications/"
cp data/io.github.stickyflow.StickyFlow.metainfo.xml "$prefix/share/metainfo/"
cp data/icons/io.github.stickyflow.StickyFlow.svg "$prefix/share/icons/hicolor/scalable/apps/"
cat > "$prefix/bin/stickyflow" <<END
#!/bin/sh
export PYTHONPATH="$prefix/lib/stickyflow\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m stickyflow "\$@"
END
chmod +x "$prefix/bin/stickyflow"
printf 'Installed StickyFlow to %s\n' "$prefix"
