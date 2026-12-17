#!/bin/bash
# Build a binary package without installing anything on the host.
set -euo pipefail
cd "$(dirname "$0")"

version=${1:-}
if [[ $# != 1 || ! $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
    echo "Usage: $0 MAJOR.MINOR.PATCH" >&2
    exit 2
fi

package=gnome-firefox-history
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" dist
sed "s/@VERSION@/$version/" packaging/control.in > "$root/DEBIAN/control"
chmod 644 "$root/DEBIAN/control"

install -Dm755 "src/$package" "$root/usr/bin/$package"
install -Dm644 packaging/local.FirefoxHistory.desktop -t "$root/usr/share/applications"
install -Dm644 packaging/local.FirefoxHistory.service -t "$root/usr/share/dbus-1/services"
install -Dm644 packaging/local.FirefoxHistory.ini -t "$root/usr/share/gnome-shell/search-providers"
install -Dm644 README.md -t "$root/usr/share/doc/$package"

chmod 755 "$root" "$root/DEBIAN"
dpkg-deb --root-owner-group --build "$root" "dist/${package}_${version}_all.deb"
