> **Portfolio review — 28 December 2026:** The review branches extend the existing synthetic replay with seek/step and bounded resume (#2), then selection playback, gap navigation and CSV export (#3, based on #2). Their tested event boundaries retain the original sample clock. The public demo link is not confirmation that these new features are deployed. Implementation review: [#3](https://github.com/YukiShinobi/Live-telemetry-system/pull/3), [#2](https://github.com/YukiShinobi/Live-telemetry-system/pull/2). GitHub Actions passed for the reviewed heads at the time of this documentation update. Review changes are not part of the default branch until integrated.

# Live telemetry replay

[**Play the synthetic laps ↗**](https://yuki-motorsport-lab.vercel.app/) · [Replay a CSV](#replay-your-own-recording) · [Server tests](tests/)

The public demo plays the two laps side by side in your browser. Run this server locally to test streaming, reconnection and private CSV replay.

![Last-Event-ID 240 resumes the stream on sample 241](preview.svg)

A local Python server streams 242 synthetic observations into a browser with Server-Sent Events. A replay can be paused, resumed or sped up without skipping to a different point in the session. Every connection has its own playback clock.

## Try it

Run `python replay.py` from this directory with Python 3.10+ and open **http://127.0.0.1:8766**. Choose 10× to watch the full recording in about 12 seconds. Pause on a braking event, then select 1× and resume. Download the full CSV to compare both laps in the [telemetry dashboard](https://github.com/YukiShinobi/-Motorsport-telemetry-dashboard).

## Design

- `demo.py` creates two synthetic traces with six braking zones. Lap 2 shifts two braking zones and reduces the depth of the speed dips. This is an illustrative signal generator.
- `GET /events?after=240&rate=4` returns samples 241 and 242 followed by a named completion event. Event IDs are one-based. An automatic reconnect supplies a Last-Event-ID header, which takes precedence over the original query.
- Each deadline uses session time relative to the first sample and a monotonic clock. Send delays therefore do not accumulate into a fixed extra delay per sample. A slow client can receive catch-up events.
- `GET /session.csv` exports the full fixture in the same order. Time is in seconds, speed in km/h, pedals in percent.

## Checks

Run `python -m unittest discover -s tests -v`. For the optional browser check start the server, install Playwright with npm, set CHROME_PATH to a Chromium executable and run `node check_browser.cjs`. GitHub Actions runs both checks.

This AI-assisted student project defaults to generated data on localhost. It has no connection to an F1 team, car, or official feed.

## Replay your own recording

Save a permitted single-car dashboard export under local-data. Start the server with

    python replay.py --csv local-data/session.csv

Use the dashboard header `lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear`. The UTF-8 file must be at most 2 MiB. Use increasing session seconds, non-decreasing positive laps, km/h, pedal percentages and gear 0–8. Invalid files fail before the server starts. The server holds a snapshot in memory. Restart it to switch files. Keep all private recordings local. Imported data is labelled unverified.

- Jump starts playback at the first sample of a selected lap, including when lap numbers have gaps. The plot uses actual elapsed seconds, scales up for fast recordings and breaks across laps and gaps over one second.
- Reloading the tab restores a paused sample. Reset clears the position. If session storage is unavailable, in-page replay still works. The checkpoint contains only a file fingerprint and the latest sample number.
- GET `/meta` returns the recording fingerprint, sample count and lap cursors. Pass `session` and `at` as query parameters to retrieve a matching checkpoint row. Supply the same `session` parameter to `/events` and `/session.csv` to bind requests to that recording. A changed file produces a named changed event and a stale download returns 409. Reload to start the new session. Unversioned requests remain supported.
- Long gaps retain their timing. Comment heartbeats every ten seconds let the server detect disconnected clients without moving the event cursor. While a stream is open the browser reconnects with `Last-Event-ID`. Unexpected skipped IDs pause playback so Resume can request the missing sample.

### Recording quality metadata

`Recording.load()` now adds a `quality` object to `/meta`, containing sample/lap counts, duration, expected sampling interval, lap coverage and long-gap locations. A gap is flagged when it exceeds 1.5× the expected 0.5-second synthetic sampling interval. This is diagnostic metadata only; replay remains read-only and never repairs input.

Run `python3 -m unittest discover -s tests -v` to verify the recording and replay contracts.
