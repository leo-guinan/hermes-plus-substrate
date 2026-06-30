# Offline demo video fallback (PIL + ffmpeg)

Use when live screen recording via ffmpeg avfoundation fails in a background or detached session.

## Symptom

```
ffmpeg -f avfoundation -i "<device>" ...
```
returns `Invalid device index` or loses the capture device when launched from a non-interactive background session.

## Why it happens

macOS avfoundation device enumeration is tied to the foreground user session. Background `terminal(background=true)` sessions lose the capture device handle even if the process starts successfully.

## Fallback pattern

1. **Collect real artifacts first** — terminal logs, JSON data, shell scripts, HTML screenshots.
2. **Render frames with PIL** — draw each scene programmatically: title cards, code snippets, log excerpts, metrics. Use a monospace font path and manual layout for code/log cards.
3. **Generate or concatenate audio** — text-to-speech segments → concatenated MP3.
4. **Assemble with ffmpeg**:
   ```bash
   ffmpeg -framerate 30 -i frames/frame_%04d.png -i audio.mp3 \
     -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest output.mp4
   ```
5. **Verify** — 1280×720, ~30fps, h264 video + aac audio, duration matches audio length.

## Pitfalls

- PIL `ImageDraw` does not render markdown or styled HTML. Lay out text manually or pre-render HTML to images.
- Frame rendering is CPU-bound; batch via a Python script rather than inline shell loops.
- Frame filenames must be zero-padded for ffmpeg glob ordering: `frame_%04d.png`.
- Preserve real artifact paths and actual command output in the narration. Do not fabricate metrics or logs.
