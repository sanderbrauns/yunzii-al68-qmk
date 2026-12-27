#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/al68-ha-bridge"
CONFIG_DIR="${HOME}/.config/al68-ha-bridge"
SERVICE_DIR="${HOME}/.config/systemd/user"

echo "==> Creating Python venv at ${INSTALL_DIR}/venv"
mkdir -p "${INSTALL_DIR}" "${CONFIG_DIR}" "${SERVICE_DIR}"
python3 -m venv "${INSTALL_DIR}/venv"
"${INSTALL_DIR}/venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/venv/bin/pip" install "${SCRIPT_DIR}"

if [[ ! -f "${CONFIG_DIR}/config.yaml" ]]; then
    cp "${SCRIPT_DIR}/config.example.yaml" "${CONFIG_DIR}/config.yaml"
    chmod 600 "${CONFIG_DIR}/config.yaml"
    echo "==> Created ${CONFIG_DIR}/config.yaml (edit your HA URL & Long-Lived Access Token!)"
else
    echo "==> Keeping existing ${CONFIG_DIR}/config.yaml"
fi

cp "${SCRIPT_DIR}/al68-ha-bridge.service" "${SERVICE_DIR}/al68-ha-bridge.service"
systemctl --user daemon-reload

if ! id -nG "$USER" | tr ' ' '\n' | grep -qx input; then
    echo ""
    echo "NOTE: Your user ($USER) is not in the 'input' group (needed for evdev hotkey listening across USB/2.4G/BT)."
    echo "Run once and then log out/back in:"
    echo "  sudo usermod -aG input $USER"
fi

echo ""
echo "Next steps:"
echo "  1. Edit ${CONFIG_DIR}/config.yaml with your Home Assistant URL and Long-Lived Access Token."
echo "  2. Enable and start the background service:"
echo "       systemctl --user enable --now al68-ha-bridge.service"
echo "  3. Watch logs:"
echo "       journalctl --user -u al68-ha-bridge.service -f"
