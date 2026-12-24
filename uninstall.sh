#!/bin/sh
set -eu
prefix="${PREFIX:-$HOME/.local}"
rm -rf "$prefix/lib/stickyflow/stickyflow" "$prefix/bin/stickyflow" "$prefix/share/applications/io.github.stickyflow.StickyFlow.desktop" "$prefix/share/metainfo/io.github.stickyflow.StickyFlow.metainfo.xml" "$prefix/share/icons/hicolor/scalable/apps/io.github.stickyflow.StickyFlow.svg"
printf 'Uninstalled StickyFlow. User data was kept.\n'
