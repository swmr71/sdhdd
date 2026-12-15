#!/usr/bin/env bash
# sdhdd の .deb を作る。使い方: packaging/build-deb.sh <バージョン> (例: 1.0.0 / v1.0.0)
set -euo pipefail

VERSION="${1:?usage: $0 <version>}"
VERSION="${VERSION#v}"
if ! [[ "$VERSION" =~ ^[0-9][0-9A-Za-z.+~-]*$ ]]; then
  echo "invalid version: $VERSION" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PKG=sdhdd
OUT="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
chmod 0755 "$STAGE"

install -d "$STAGE/DEBIAN" "$STAGE/usr/lib/$PKG" "$STAGE/usr/bin" \
  "$STAGE/etc/$PKG" "$STAGE/usr/share/doc/$PKG"

install -m 0644 "$ROOT"/{main,config,copier,detector,formatter,logger,ui,utils,verifier}.py \
  "$STAGE/usr/lib/$PKG/"
install -m 0644 "$ROOT/config.yaml" "$STAGE/etc/$PKG/config.yaml"
install -m 0644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/$PKG/copyright"
install -m 0644 "$ROOT/README.md" "$STAGE/usr/share/doc/$PKG/README.md"

cat > "$STAGE/usr/bin/$PKG" <<'WRAP'
#!/bin/sh
exec /usr/bin/python3 -B /usr/lib/sdhdd/main.py "$@"
WRAP
chmod 0755 "$STAGE/usr/bin/$PKG"

echo "/etc/$PKG/config.yaml" > "$STAGE/DEBIAN/conffiles"

SIZE="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<CTRL
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.12), python3-rich, python3-pyudev, python3-yaml, rsync, exfatprogs, dosfstools, udev
Maintainer: clusters-prj <noreply@clusters-prj.com>
Homepage: https://github.com/swmr71/sdhdd
Description: SD card auto backup and format tool
 Copies an inserted SD card to an HDD, verifies the copy by SHA-256
 checksums, and formats the card only after verification succeeds.
CTRL

mkdir -p "$OUT"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT/${PKG}_${VERSION}_all.deb" >/dev/null
echo "$OUT/${PKG}_${VERSION}_all.deb"
