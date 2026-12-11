# hyprwhspr-gemini-proxy

A standalone local OpenAI- and Deepgram-compatible proxy + systemd user service that lets **stock upstream [`hyprwhspr`](https://github.com/goodroot/hyprwhspr)** (`v1.59+`) stream real-time dictation through Google's **`gemini-transcribe-live-1`**, while keeping **`gemini-transcribe-1`** batch REST transcription as an instant toggleable fallback. Also includes the minimal **`grainfire.hyprwhspr`** Omarchy bar widget plugin.

Because everything runs alongside the system `hyprwhspr` package (`0` upstream files modified), OS and `hyprwhspr` upgrades apply cleanly without merge conflicts.

## Features

- **Real-Time Streaming (`gemini-transcribe-live-1`):**
  - Bridges `hyprwhspr`'s `deepgram` `realtime-ws` stream (`ws://127.0.0.1:8787/v1/listen`) directly to Google's `BidiGenerateContent` Live API.
  - **Manual push-to-talk boundaries (`activityStart` / `activityEnd`):** Disables server auto-VAD so mid-thought pauses do not split your turn, and flushes immediately when you stop recording (avoiding `hyprwhspr`'s built-in 2s silence tail workaround).
  - **Lazy upstream connection:** Local idle `KeepAlive` frames never open Google sessions; upstream WebSockets connect only when audio frames arrive and close cleanly after each dictation.
  - **Live OSD pill preview:** Forwards `interimInputTranscription` as Deepgram interim `Results` (`is_final: false`) when `mic_osd_pill_transcript_enabled` is `true`.
  - **Hot-reloaded settings:** Reads `rest_body.mode` (`"SMART"` or `"VERBATIM"`), `rest_body.custom_vocabulary` (up to 1,000 terms), and language settings from `~/.config/hyprwhspr/config.json` on every recording—no service restart needed after vocabulary edits.
- **Batch REST Fallback (`gemini-transcribe-1`):**
  - Serves `POST /v1/audio/transcriptions` backed by Google's `/v1beta/interactions` API with a persistent `requests.Session` connection pool.
- **Scoped CJK Pill Preview Font Override:**
  - `hyprwhspr`'s `mic-osd` pill preview uses Cairo's toy text API (`select_font_face("sans-serif")`), which ignores fontconfig `<accept>` fallbacks and draws missing-glyph boxes (`□□□`) for Chinese when `sans-serif` resolves to `Liberation Sans`.
  - Ships a `hyprwhspr.service` systemd drop-in (`systemd/hyprwhspr.service.d/font.conf`) setting `FONTCONFIG_FILE` to `config/fonts.conf` (`Noto Sans CJK SC`), rendering both Latin and Chinese/CJK previews cleanly without altering system fonts or modifying `/usr/lib/hyprwhspr/`.
- **Omarchy Bar Widget (`omarchy-plugin/grainfire.hyprwhspr/`):**
  - Minimal rounded-triangle bar indicator showing `hyprwhspr` state (`ready`, `recording`, `processing`, `error`, `stopped`), left-click to toggle dictation (`omarchy-dictation toggle`), and right-click to restart both `hyprwhspr-gemini-proxy.service` and `hyprwhspr.service`.

## Requirements

- [`hyprwhspr`](https://github.com/goodroot/hyprwhspr) (`v1.59+`)
- System `python3` with `requests` and `websocket-client`
- Google AI Studio API key in `~/.local/share/hyprwhspr/credentials`:
  ```json
  {
    "google": "YOUR_GEMINI_API_KEY"
  }
  ```
  *(Or set `GEMINI_API_KEY` / `GOOGLE_API_KEY` in the service environment.)*

## Installation

```bash
git clone https://github.com/grainfire/hyprwhspr-gemini-proxy.git
cd hyprwhspr-gemini-proxy

# Install proxy + systemd unit + starter live config (preserves existing config.json)
./install.sh

# Optional: also install the Omarchy bar widget plugin
./install.sh --with-plugin
```

Installer flags:
- `--batch`: create `~/.config/hyprwhspr/config.json` from `config/config.batch.example.json` if missing
- `--with-plugin`: install `omarchy-plugin/grainfire.hyprwhspr` to `~/.config/omarchy/plugins/grainfire.hyprwhspr/`
- `--force-config`: back up and replace an existing `~/.config/hyprwhspr/config.json`

Then restart `hyprwhspr`:
```bash
systemctl --user restart hyprwhspr.service
```

Verify the proxy is up:
```bash
curl -s http://127.0.0.1:8787/health
```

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

## Repository Layout

```text
├── bin/hyprwhspr-gemini-transcribe-proxy    # HTTP + WebSocket bridge script
├── systemd/
│   ├── hyprwhspr-gemini-proxy.service       # User systemd unit (127.0.0.1:8787)
│   └── hyprwhspr.service.d/font.conf        # Drop-in setting scoped FONTCONFIG_FILE
├── config/
│   ├── config.live.example.json             # Live streaming preset (gemini-transcribe-live-1)
│   ├── config.batch.example.json            # Batch REST preset (gemini-transcribe-1)
│   └── fonts.conf                           # Noto Sans CJK SC override for mic-osd preview
├── omarchy-plugin/grainfire.hyprwhspr/      # Optional Omarchy bar widget (QML)
└── install.sh                               # Safe, idempotent user installer
```

## License

MIT
