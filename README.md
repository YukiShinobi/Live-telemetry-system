# Live telemetry replay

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

This AI-assisted student project replays generated data on localhost. It has no connection to an F1 team, car, or official feed.
