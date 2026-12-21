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
- Reloading the tab restores a paused sample. Reset clears the position. If session storage is unavailable, in-page replay still works. The checkpoint contains a file fingerprint, sample number, selection and playback settings. It stores no telemetry rows.
- GET `/meta` returns the recording fingerprint, sample count and lap cursors. Pass `session` and `at` as query parameters to retrieve a matching checkpoint row. Supply the same `session` parameter to `/events` and `/session.csv` to bind requests to that recording. A changed file produces a named changed event and a stale download returns 409. Reload to start the new session. Unversioned requests remain supported.
- By default, long gaps retain their timing. Comment heartbeats every ten seconds let the server detect disconnected clients without moving the event cursor. While a stream is open the browser reconnects with `Last-Event-ID`. Unexpected skipped IDs pause playback so Resume can request the missing sample.

## Inspect a moment in the recording

Run `python replay.py` locally. In the synthetic demo enter **16.9** under **Session seconds** and select **Seek**. The player pauses on sample 35 at 17 seconds with a speed of 91 km/h. Use **Previous sample** and **Next sample** to inspect changes without restarting the clock. Refresh to recover the plotted history as well as the current reading. The plot keeps up to 1,000 samples within the last 30 recorded seconds.

- **Stop at lap end** pauses after the last sample of the next lap being played. Resume continues from the following sample. With this enabled, jump to a lap to play just that lap.
- **Shorten gaps** caps each interval at one second before applying the playback rate. For example, a 12-second outage takes 0.25 s to cross at 4×. Sample IDs, recorded timestamps, exports and breaks in the plot are unchanged.
- **Download lap CSV** saves all samples from the displayed lap with their original session seconds. The [dashboard](https://github.com/YukiShinobi/-Motorsport-telemetry-dashboard) accepts the file. The full download remains available. Both readers expect ASCII numbers without underscore separators.

### HTTP examples

Use the current `session` fingerprint from `/meta` on requests that must refer to the same recording. A stale position or download returns 409. Existing unversioned requests still work.

| Local request | Result |
| --- | --- |
| `/position?time=16.9` | First sample at or after that session time, even across a gap. No interpolation. |
| `/position?at=35` | One-based sample ID, row and preceding plot history. Use either selector within the recording bounds. |
| `/meta?at=35&history=1` | Include plot history with a valid checkpoint. |
| `/events?after=115&through=121&gaps=compact&rate=4` | Stream samples 116–121 inclusive, then send completion. Reconnection honours the same end ID. Omit `through` for the rest of the recording and `gaps` for original timing. |
| `/session.csv?lap=2` | Export lap 2. Missing laps return 400. |

## Study a braking zone

Select **Next braking run** in the demo. Sample 9 at 4 seconds is the first recorded brake input. Select **Mark start**, seek to 10 seconds, then select **Mark end**. **Play selection** plays samples 9–21 inclusive, and **Download selection CSV** preserves their session clock. A selection can cross laps and takes priority over the lap-end option. After it finishes, Resume returns to ordinary playback. Reset clears the marks.

A reload after receiving a sample restores the marks, speed, gap mode and lap-end preference in this tab. Resume during a selection respects its end even after a reload. Stepping or seeking leaves selection playback.

- `/position?event=brake&after=0` finds the next positive brake sample after a release, lap change or gap, including a positive first reading. This identifies an observed run, with no estimate of the actual pedal application time.
- `/position?event=gap&after=0` pauses the player on the first sample after a gap over one second, with the original interval in `gap_s`. Both event queries return JSON null when no later event exists.
- `/events?first=9&after=8&through=21` bounds reconnects at both ends. A Last-Event-ID outside 8–21 is rejected. Use `/session.csv?first=9&last=21` for the same sample range. Include the session fingerprint when working with a specific recording.
