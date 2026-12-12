# hyprwhspr-gemini-proxy

A standalone local OpenAI- and Deepgram-compatible proxy + systemd user service that lets **stock upstream [`hyprwhspr`](https://github.com/goodroot/hyprwhspr)** (`v1.59+`) stream real-time dictation through Google's **`gemini-transcribe-live-1`**, while keeping **`gemini-transcribe-1`** batch REST transcription as a manually selectable fallback. Also includes the minimal **`grainfire.hyprwhspr`** Omarchy bar widget plugin.

Because everything runs alongside the system `hyprwhspr` package (`0` upstream files modified), OS and `hyprwhspr` upgrades apply cleanly without merge conflicts.

## Features

- **Real-Time Streaming (`gemini-transcribe-live-1`):**
  - Bridges `hyprwhspr`'s `deepgram` `realtime-ws` stream (`ws://127.0.0.1:8787/v1/listen`) directly to Google's `BidiGenerateContent` Live API.
  - **Manual push-to-talk boundaries (`activityStart` / `activityEnd`):** Disables server auto-VAD so mid-thought pauses do not split your turn, and flushes immediately when you stop recording (avoiding `hyprwhspr`'s built-in 2s silence tail workaround).
  - **Lazy upstream connection:** Local idle `KeepAlive` frames never open Google sessions; upstream WebSockets connect only when audio frames arrive and close cleanly after each dictation.
  - **Live OSD pill preview:** Forwards `interimInputTranscription` as Deepgram interim `Results` (`is_final: false`) when `mic_osd_pill_transcript_enabled` is `true`.
  - **Hot-reloaded settings:** Reads `rest_body.mode` (`"SMART"` or `"VERBATIM"`), `rest_body.custom_vocabulary` (up to 1,000 terms), and language settings from `~/.config/hyprwhspr/config.json` on every recording—no service restart needed after vocabulary edits.
- **Batch REST Fallback (`gemini-transcribe-1`):**
  - Serves `POST /v1/audio/transcriptions` backed by Google's `/v1beta/interactions` API using multipart uploads.
- **Scoped CJK Pill Preview Font Override:**
  - `hyprwhspr`'s `mic-osd` pill preview uses Cairo's toy text API (`select_font_face("sans-serif")`), which ignores fontconfig `<accept>` fallbacks and draws missing-glyph boxes (`□□□`) for Chinese when `sans-serif` resolves to `Liberation Sans`.
  - With `--with-cjk`, installs a `hyprwhspr.service` systemd drop-in (`systemd/hyprwhspr.service.d/font.conf`) setting `FONTCONFIG_FILE` to `config/fonts.conf` (`Noto Sans CJK SC`), rendering both Latin and Chinese/CJK previews cleanly without altering system fonts or modifying `/usr/lib/hyprwhspr/`.
- **Omarchy Bar Widget (`omarchy-plugin/grainfire.hyprwhspr/`):**
  - Minimal rounded-triangle bar indicator showing `hyprwhspr` state (`ready`, `recording`, `processing`, `error`, `stopped`), left-click to toggle dictation (`omarchy-dictation toggle`), and right-click to restart both `hyprwhspr-gemini-proxy.service` and `hyprwhspr.service`.

## Privacy and access

The proxy runs locally. Google processes your recordings in the cloud, including configured vocabulary and language hints. A Gemini API key with access to the selected model is required. Usage may incur charges. Review [Google's terms](https://ai.google.dev/gemini-api/terms) before dictating sensitive content.

Batch requests set `store: false` for the [Interactions API](https://ai.google.dev/gemini-api/docs/interactions). This opts out of saved interaction state. Other provider processing and retention policies may still apply. Live mode uses a separate streaming API. The proxy processes audio in memory and logs status, timing and character counts. Check the recording and history settings in hyprwhspr separately.

The server binds only to `127.0.0.1:8787`. Health checks are public on loopback. Both transcription routes require the generated local token, using Deepgram Token or HTTP Bearer authentication. The proxy validates the Host and Origin and uses its own Google key. Keep both credentials private. A process running as your user can still read them.

Limits include 8 concurrent connections, 16 MiB per batch upload, 64 KiB per WebSocket message, 128 queued audio chunks, and 10 minutes of PCM per live recording. The systemd unit also caps memory at 512 MiB and tasks at 48.

## Installation

Use Linux with systemd user services, hyprwhspr 1.59 or later, Python 3.10+, requests and websocket-client. The optional bar widget requires Omarchy. On Arch, install the Python dependencies with:

```bash
sudo pacman -S --needed python python-requests python-websocket-client
git clone https://github.com/grainfire/hyprwhspr-gemini-proxy.git
cd hyprwhspr-gemini-proxy
```

Run the installer as your regular user. Choose one command:

```bash
./install.sh                     # New live configuration, preserve existing config
./install.sh --merge-config      # Migrate an existing installation to authenticated live mode
./install.sh --merge-config --batch  # Migrate to batch mode
```

The installer enables and restarts the proxy. A preserved configuration may still use your old backend. During migration, the installer backs up config.json, replaces provider and endpoint settings, clears old auth headers and REST fallbacks, and preserves vocabulary, language and shortcuts. Use `--force-config` for a backed-up reset to the selected preset. Backups are beside the original as `config.json.bak.*` and may contain secrets.

### Credentials

1. The installer creates a random local token under `custom` in `~/.local/share/hyprwhspr/credentials` (mode 0600). It stops if another custom credential occupies that slot. Both presets use `custom`. Never reuse this token for another service.
2. Open the credentials JSON in a local editor. Add or update the `google` entry with your [Gemini API key](https://aistudio.google.com/apikey). Keep the generated `custom` value and all other entries intact. Alternatively supply `GEMINI_API_KEY` or `GOOGLE_API_KEY` through the proxy service environment. The local token is required either way.
3. Restart hyprwhspr and check that the proxy responds:

```bash
systemctl --user restart hyprwhspr.service
curl --fail http://127.0.0.1:8787/health
```

A successful health check confirms the listener is running. Test a short recording to check credentials and model access. For HTTP 401, verify both provider IDs are `custom`, the credentials file has mode 0600 and the client has restarted. The installer honors absolute `XDG_CONFIG_HOME` and `XDG_DATA_HOME` paths. Use the same paths for hyprwhspr and systemd.

### Optional components

- Append `--with-plugin` for the Omarchy widget. See the bar instructions below.
- For CJK previews, install `noto-fonts-cjk` and append `--with-cjk`. This adds a dedicated fontconfig file and a scoped systemd drop-in. Legacy `fonts.conf` and `font.conf` files remain untouched.
- Reinstalling replaces the proxy binary, service unit and selected widget files. Back up local edits to those files first.

## Switching Between Live and Batch Modes

Both endpoints run simultaneously inside `hyprwhspr-gemini-proxy.service`. Switch modes anytime by editing `"transcription_backend"` in `~/.config/hyprwhspr/config.json` and restarting `hyprwhspr.service`:

- **Live streaming (`gemini-transcribe-live-1`):** `"transcription_backend": "realtime-ws"`
- **Batch clip upload (`gemini-transcribe-1`):** `"transcription_backend": "rest-api"`

```bash
systemctl --user restart hyprwhspr.service
```

### Custom Vocabulary & Mode

Edit `rest_body` in `~/.config/hyprwhspr/config.json`:
- `"mode"`: `"smart"` (filler removal, punctuation, self-correction resolution) or `"verbatim"`
- `"custom_vocabulary"`: up to 1,000 domain terms, names, or acronyms

In Live (`realtime-ws`) mode, edits to `rest_body` take effect automatically on the next dictation.

## Omarchy Bar Plugin (`grainfire.hyprwhspr`)

If installed with `./install.sh --with-plugin`:
- Add `{"id": "grainfire.hyprwhspr"}` to your bar layout in `~/.config/omarchy/shell.json`.
- Run `omarchy restart shell` (if needed).
- **Left click:** toggle dictation; **Right/Middle click:** restart both `hyprwhspr-gemini-proxy.service` and `hyprwhspr.service`.

## Uninstall

From the same checkout and with the same XDG settings, run:

```bash
./uninstall.sh
```

This disables and stops the proxy and removes matching installed files, including optional components. A modified unit must be reviewed first. Credentials, config, backups and modified component files are retained. Restore your previous config or select another backend before restarting hyprwhspr. Remove the bar entry if you added it. Remove the generated `custom` token from the credential store when no longer needed.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests use temporary user directories, a simulated systemctl, loopback clients and mocked Google responses. No microphone, Google account or real API key is required.

## License

[MIT](LICENSE)
