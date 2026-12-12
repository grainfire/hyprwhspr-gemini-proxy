"""Install per-user files without running the proxy as root."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or HOME / ".config")
DATA = Path(os.getenv("XDG_DATA_HOME") or HOME / ".local/share")
USER = CONFIG / "systemd/user"
CFG = CONFIG / "hyprwhspr/config.json"
CREDS = DATA / "hyprwhspr/credentials"
UNIT = "hyprwhspr-gemini-proxy.service"
BIN = "bin/hyprwhspr-gemini-transcribe-proxy"
PLUGIN = "grainfire.hyprwhspr"
DROPIN = "hyprwhspr.service.d/90-gemini-cjk.conf"
FONT = CFG.with_name("gemini-fonts.conf")


def systemctl(*args):
    subprocess.run(["systemctl", "--user", *args], check=True)


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(content)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def load(path):
    data = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(data, dict):
        raise SystemExit(f"Expected a JSON object in {path}")
    return data


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def unit_path(path):
    # Quoted systemd Environment= value with literal percent signs.
    return str(path).replace("%", "%%").replace(chr(92), chr(92)*2).replace('"', chr(92)+'"')


def files(plugin, cjk):
    unit = (ROOT / "systemd" / UNIT).read_text()
    env = "".join(f'Environment="{name}={unit_path(path)}"\n'
                  for name, path in (("XDG_CONFIG_HOME", CONFIG), ("XDG_DATA_HOME", DATA)))
    yield USER / UNIT, unit.replace("[Service]\n", "[Service]\n" + env).encode(), 0o644
    yield HOME / ".local" / BIN, (ROOT / BIN).read_bytes(), 0o755
    if plugin:
        for name in ("manifest.json", "Widget.qml"):
            yield (CONFIG / "omarchy/plugins" / PLUGIN / name,
                   (ROOT / "omarchy-plugin" / PLUGIN / name).read_bytes(), 0o644)
    if cjk:
        yield FONT, (ROOT / "config/fonts.conf").read_bytes(), 0o644
        template = (ROOT / "systemd/hyprwhspr.service.d/font.conf").read_text()
        yield USER / DROPIN, template.replace("@FONT_PATH@", unit_path(FONT)).encode(), 0o644


def install(args):
    import requests, websocket  # Verify dependencies before writing files.
    preset = load(ROOT / f"config/config.{args.mode}.example.json")
    current = load(CFG)
    existing = CFG.exists()
    configure = not existing or args.force_config or args.merge_config
    if existing and not configure and (
        current.get("websocket_url") == preset["websocket_url"]
        or current.get("rest_endpoint_url") == preset["rest_endpoint_url"]
    ) and any(current.get(k) != preset[k] for k in ("websocket_provider", "rest_api_provider")):
        raise SystemExit("Existing proxy config needs authentication. Review and use --merge-config.")
    if existing and not configure:
        for provider, endpoint in (("websocket_provider", "websocket_url"),
                                   ("rest_api_provider", "rest_endpoint_url")):
            if current.get(provider) == "custom" and current.get(endpoint) != preset[endpoint]:
                raise SystemExit("Existing custom provider uses another endpoint. Review before migration.")
    if args.merge_config and existing:
        # Preserve user preferences, vocabulary, language and shortcuts.
        merged = dict(current)
        for key, value in preset.items():
            if key.startswith(("websocket_", "rest_")) or key == "transcription_backend":
                merged[key] = value
        merged["rest_body"] = {**preset["rest_body"], **(current.get("rest_body") or {}),
                               "model": preset["rest_body"]["model"]}
        for key in ("rest_headers", "rest_api_key", "rest_fallback_endpoint_urls", "websocket_headers"):
            merged.pop(key, None)
        preset = merged
    credentials = load(CREDS)
    custom = credentials.get("custom")
    if custom is not None and not (isinstance(custom, str) and custom.startswith("hp1_")
                                   and custom.isascii() and len(custom) >= 36):
        raise SystemExit("The custom credential is already in use. No files changed.")
    targets = list(files(args.with_plugin, args.with_cjk))
    for path, content, _ in targets:
        if path.is_symlink() or (path in (FONT, USER / DROPIN) and path.exists()
                                 and path.read_bytes() != content):
            raise SystemExit(f"Refusing to overwrite {path}")
    if CFG.is_symlink() or CREDS.is_symlink():
        raise SystemExit("Use regular files for configuration and credentials.")
    if configure and existing:
        backup = CFG.with_name("config.json.bak." + secrets.token_hex(6))
        write(backup, CFG.read_bytes())
        print("Config backup:", backup)
    if custom is None:
        credentials["custom"] = "hp1_" + secrets.token_urlsafe(32)
        write(CREDS, encode(credentials))
    else:
        CREDS.chmod(0o600)
    if configure:
        write(CFG, encode(preset))
    else:
        print("Preserved existing config. To migrate, rerun with --merge-config.")
    for path, content, mode in targets:
        write(path, content, mode)
    systemctl("daemon-reload")
    systemctl("enable", UNIT)
    systemctl("restart", UNIT)
    print(f"Keep the custom token in {CREDS}. Add your Google key under google.")
    print("Then restart hyprwhspr.service and check http://127.0.0.1:8787/health")


def uninstall():
    targets = list(files(True, True))
    unit, expected, _ = targets[0]
    if unit.is_symlink() or (unit.exists() and unit.read_bytes() != expected):
        raise SystemExit("Service definition differs. Review before uninstalling.")
    if unit.exists():
        systemctl("disable", "--now", UNIT)
    for path, content, _ in targets:
        if path.is_symlink() or (path.exists() and path.read_bytes() != content):
            print("Preserving modified file:", path)
        elif path.exists():
            path.unlink()
    systemctl("daemon-reload")
    print("Kept config, backups and credentials. Restore your previous backend before restarting hyprwhspr.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    add = commands.add_parser("install")
    add.add_argument("--batch", dest="mode", action="store_const", const="batch", default="live")
    add.add_argument("--with-plugin", action="store_true")
    add.add_argument("--with-cjk", action="store_true")
    group = add.add_mutually_exclusive_group()
    group.add_argument("--force-config", action="store_true", help="back up and replace config")
    group.add_argument("--merge-config", action="store_true", help="back up and migrate provider settings")
    add.set_defaults(run=install)
    commands.add_parser("uninstall").set_defaults(run=lambda args: uninstall())
    args = parser.parse_args()
    if not CONFIG.is_absolute() or not DATA.is_absolute():
        parser.error("XDG directories must be absolute")
    args.run(args)
