#!/bin/sh
# Install the prebuilt Linux bundle and update the desktop shortcut.
set -eu

bundle=${1:?Specify the DrawER Studio bundle directory}
version=${2:?Specify the bundle version}
case "$version" in
    *[!0-9.]*|.*|*.) printf 'Invalid version: %s\n' "$version" >&2; exit 1 ;;
esac
test -x "$bundle/DrawER Studio"
test -d "$bundle/_internal"

install_root="$HOME/.local/opt/DrawER Studio"
desktop_dir=$(xdg-user-dir DESKTOP)
launcher="$desktop_dir/DrawER Studio.desktop"
if [ -e "$launcher" ] && ! grep -qx 'X-DrawER-Managed=true' "$launcher"; then
    printf 'A different shortcut already exists: %s\n' "$launcher" >&2
    exit 1
fi

mkdir -p "$install_root/versions"
version_dir="$install_root/versions/$version"
if [ ! -e "$version_dir" ]; then
    staged=$(mktemp -d "$install_root/versions/.install.XXXXXX")
    cp -a "$bundle/." "$staged/"
    mv -T "$staged" "$version_dir"
fi
test -x "$version_dir/DrawER Studio"
staged=$(mktemp -d "$install_root/.link.XXXXXX")
ln -s "versions/$version" "$staged/current"
mv -Tf "$staged/current" "$install_root/current"
rmdir "$staged"

cat > "$launcher" <<DESKTOP
[Desktop Entry]
Type=Application
Name=DrawER Studio
Comment=Entity–Relationship diagram editor
Exec="$install_root/current/DrawER Studio" %f
Icon=applications-graphics
Terminal=false
Categories=Graphics;Education;
X-DrawER-Managed=true
DESKTOP
chmod +x "$launcher"
if command -v gio >/dev/null 2>&1; then
    gio set "$launcher" metadata::trusted true 2>/dev/null || true
fi
printf '%s\n' "$launcher"
