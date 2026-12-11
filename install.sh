#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

MODE="live"
WITH_PLUGIN=0
FORCE_CONFIG=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Install hyprwhspr-gemini-transcribe-proxy, its systemd user unit, and starter config.

Options:
  --batch         Use batch gemini-transcribe-1 template when creating config.json
  --with-plugin   Also install the grainfire.hyprwhspr Omarchy bar widget plugin
  --force-config  Back up and overwrite existing ~/.config/hyprwhspr/config.json
  -h, --help      Show this help message
EOF
}

while (($# > 0)); do
  case "$1" in
    --batch)
      MODE="batch"
      shift
      ;;
    --with-plugin)
      WITH_PLUGIN=1
      shift
      ;;
    --force-config)
      FORCE_CONFIG=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

BIN_DEST="${HOME}/.local/bin/hyprwhspr-gemini-transcribe-proxy"
UNIT_DEST="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/hyprwhspr-gemini-proxy.service"
DROPIN_DEST="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/hyprwhspr.service.d/font.conf"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/hyprwhspr"
CFG_DEST="${CFG_DIR}/config.json"
FONTS_DEST="${CFG_DIR}/fonts.conf"
CRED_PATH="${XDG_DATA_HOME:-$HOME/.local/share}/hyprwhspr/credentials"
PLUGIN_DEST="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/grainfire.hyprwhspr"

install -Dm755 "${SCRIPT_DIR}/bin/hyprwhspr-gemini-transcribe-proxy" "${BIN_DEST}"
echo "Installed proxy: ${BIN_DEST}"

install -Dm644 "${SCRIPT_DIR}/systemd/hyprwhspr-gemini-proxy.service" "${UNIT_DEST}"
echo "Installed systemd unit: ${UNIT_DEST}"

install -Dm644 "${SCRIPT_DIR}/config/fonts.conf" "${FONTS_DEST}"
install -Dm644 "${SCRIPT_DIR}/systemd/hyprwhspr.service.d/font.conf" "${DROPIN_DEST}"
echo "Installed hyprwhspr-scoped CJK fontconfig override: ${FONTS_DEST} & ${DROPIN_DEST}"

if (( WITH_PLUGIN )); then
  install -Dm644 "${SCRIPT_DIR}/omarchy-plugin/grainfire.hyprwhspr/manifest.json" "${PLUGIN_DEST}/manifest.json"
  install -Dm644 "${SCRIPT_DIR}/omarchy-plugin/grainfire.hyprwhspr/Widget.qml" "${PLUGIN_DEST}/Widget.qml"
  echo "Installed Omarchy plugin: ${PLUGIN_DEST}"
fi

TEMPLATE="${SCRIPT_DIR}/config/config.${MODE}.example.json"
mkdir -p "${CFG_DIR}"
if [[ -f "${CFG_DEST}" ]]; then
  if (( FORCE_CONFIG )); then
    BACKUP="${CFG_DEST}.bak.$(date +%s)"
    cp "${CFG_DEST}" "${BACKUP}"
    install -Dm644 "${TEMPLATE}" "${CFG_DEST}"
    echo "Backed up existing config to ${BACKUP} and wrote ${MODE} template to ${CFG_DEST}"
  else
    echo "Preserved existing config: ${CFG_DEST} (use --force-config to replace)"
  fi
else
  install -Dm644 "${TEMPLATE}" "${CFG_DEST}"
  echo "Created config (${MODE}): ${CFG_DEST}"
fi

systemctl --user daemon-reload
systemctl --user enable hyprwhspr-gemini-proxy.service >/dev/null
systemctl --user restart hyprwhspr-gemini-proxy.service
echo "Enabled and restarted hyprwhspr-gemini-proxy.service"

cat <<EOF

Next steps:
  1. Ensure your Google Gemini API key is stored in ${CRED_PATH} (chmod 600):
     {"google": "YOUR_GEMINI_API_KEY"}
  2. Restart hyprwhspr to pick up changes:
     systemctl --user restart hyprwhspr.service
  3. Verify proxy health:
     curl -s http://127.0.0.1:8787/health
EOF
