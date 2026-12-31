#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="0.1.10"
PKG_NAME="clashap_${VERSION}_arm64.deb"
STAGE="${ROOT_DIR}/build_pkg_stage"

rm -rf "${STAGE}"
mkdir -p "${STAGE}/DEBIAN"
mkdir -p "${STAGE}/etc/clashap"
mkdir -p "${STAGE}/usr/lib/systemd/system"
mkdir -p "${STAGE}/usr/bin"
mkdir -p "${STAGE}/usr/lib/clashap/clashap"
mkdir -p "${STAGE}/usr/share/clashap/fonts"
mkdir -p "${STAGE}/usr/share/APPLaunch/applications"
mkdir -p "${STAGE}/usr/share/APPLaunch/bin"
mkdir -p "${STAGE}/usr/share/APPLaunch/share/images"

cp "${ROOT_DIR}/packaging/DEBIAN/control" "${STAGE}/DEBIAN/control"
cp "${ROOT_DIR}/packaging/DEBIAN/preinst" "${STAGE}/DEBIAN/preinst"
cp "${ROOT_DIR}/packaging/DEBIAN/postinst" "${STAGE}/DEBIAN/postinst"
cp "${ROOT_DIR}/packaging/DEBIAN/prerm" "${STAGE}/DEBIAN/prerm"
cp "${ROOT_DIR}/packaging/DEBIAN/postrm" "${STAGE}/DEBIAN/postrm"
chmod 0755 "${STAGE}/DEBIAN/preinst" "${STAGE}/DEBIAN/postinst" "${STAGE}/DEBIAN/prerm" "${STAGE}/DEBIAN/postrm"

# Mark settings.json as conffile so upgrades preserve user's SSID/sub_url
cat > "${STAGE}/DEBIAN/conffiles" <<EOF
/etc/clashap/settings.json
EOF

cp "${ROOT_DIR}/packaging/etc/clashap/settings.json" "${STAGE}/etc/clashap/settings.json"
chmod 0660 "${STAGE}/etc/clashap/settings.json"

cp "${ROOT_DIR}/packaging/lib/systemd/system/clashap-mihomo.service" "${STAGE}/usr/lib/systemd/system/"
cp "${ROOT_DIR}/packaging/lib/systemd/system/clashap-web.service" "${STAGE}/usr/lib/systemd/system/"

cp "${ROOT_DIR}/packaging/usr/bin/clashap-ctl" "${STAGE}/usr/bin/clashap-ctl"
cp "${ROOT_DIR}/packaging/usr/bin/clashap-ui" "${STAGE}/usr/bin/clashap-ui"
cp "${ROOT_DIR}/packaging/usr/bin/clashap-web" "${STAGE}/usr/bin/clashap-web"
chmod 0755 "${STAGE}/usr/bin/clashap-ctl" "${STAGE}/usr/bin/clashap-ui" "${STAGE}/usr/bin/clashap-web"

cp "${ROOT_DIR}/clashap/"*.py "${STAGE}/usr/lib/clashap/clashap/"
cp "${ROOT_DIR}/vendor/mihomo" "${STAGE}/usr/lib/clashap/mihomo"
chmod 0755 "${STAGE}/usr/lib/clashap/mihomo"
mkdir -p "${STAGE}/usr/share/clashap/geodata"
cp "${ROOT_DIR}/vendor/geodata/geoip.metadb" "${ROOT_DIR}/vendor/geodata/geosite.dat" "${STAGE}/usr/share/clashap/geodata/"

cp "${ROOT_DIR}/assets/fonts/DroidSansFallbackFull.ttf" "${STAGE}/usr/share/clashap/fonts/"
cp "${ROOT_DIR}/assets/clashap.png" "${STAGE}/usr/share/APPLaunch/share/images/clashap.png"
cp "${ROOT_DIR}/packaging/usr/share/APPLaunch/applications/clashap.desktop" "${STAGE}/usr/share/APPLaunch/applications/clashap.desktop"
cp "${ROOT_DIR}/packaging/usr/share/APPLaunch/bin/ClashAP" "${STAGE}/usr/share/APPLaunch/bin/ClashAP"
chmod 0755 "${STAGE}/usr/share/APPLaunch/bin/ClashAP"

cp "$ROOT_DIR/packaging/49-clashap.rules" "$STAGE/usr/share/clashap/49-clashap.rules"
chmod 0644 "$STAGE/usr/share/clashap/49-clashap.rules"

dpkg-deb --build --root-owner-group "${STAGE}" "${ROOT_DIR}/${PKG_NAME}"
python3 "$ROOT_DIR/scripts/check-store.py" "$ROOT_DIR/$PKG_NAME"
sha256sum "${ROOT_DIR}/${PKG_NAME}" > "${ROOT_DIR}/${PKG_NAME}.sha256"
rm -rf "${STAGE}"
echo "Built ${ROOT_DIR}/${PKG_NAME}"
