# CLAUDE.md

Guidance for any coding agent (or person) working in this repo. Keep it current:
**update the Status section in every change that alters behavior, structure or
the plan**, and say so in the commit message.

## What this project is

A fork of [adocampo/video-assistant](https://github.com/adocampo/video-assistant)
(MIT, copyright Angel Docampo, keep his notice in LICENSE). Upstream describes
itself as "what Music Assistant is to music, Video Assistant wants to be to
video".

This fork's goal: a **provider-based video aggregator for Home Assistant** (HA),
in the style of Music Assistant:

- **Sources** (what exists): Plex, local/NFS/CIFS files, Dispatcharr live TV and
  VOD today; Jellyfin and cameras (go2rtc) later.
- **Players** (where it plays): each kind declares a *profile* (codecs,
  containers, max width) so the resolver can choose direct play or a transcode.
  TECHO5 screens, generic HA `media_player`, the web player, and now Android TV.
- **Handoff** (planned): for streaming apps that cannot be streamed (Netflix,
  Disney Plus…), open the app on the player instead of touching the video.
- **Catalog** (built, not yet used by the resolver): Seerr (fallback TMDB) says
  which subscribed service has a title, which picks the app and the search text.

The fork stays independent of upstream; good ideas may go back as PRs later.
Companion repo: `bb12489/video-assistant-integration` (the HA custom
integration, forked from adocampo's), which has its own CLAUDE.md.

**Guiding principle (owner, 2026-12-12): Video Assistant should work and look
like Music Assistant, adapted for video.** Take Music Assistant's model (server
with providers, players with a queue-less now-playing overview, a UI shown
inside Home Assistant, an HA integration with a media browser) and apply it to
video sources and video players. When a design choice is open, ask "what would
Music Assistant do?" first. This is mostly a direction for the UI and the HA
integration, which are later items; do not start a visual redesign yet.

## Architecture in one page

```
Catalog (Seerr, TMDB)  ──► Core resolver ◄── Source providers (plex, file, darr, darrvod)
                              │
                              ├──► Player kinds / profiles (techo5, ha, browser, androidtv, generic, group)
                              └──► Handoff (built: data-driven per app, Android TV only)
```

Resolver order (planned end state): local source → direct play or transcode;
else catalog lookup → handoff ladder (title link, search link, app launch); else
offer a Seerr request; else "unsupported" with a reason.

### Code map (`va/`)

| Path | What it does |
|---|---|
| `server.py` | FastAPI app, startup/shutdown, routers |
| `providers/` | **Registries.** `base.py` (`SourceProvider`), `registry.py` (source and player-kind registries), `sources.py` (adapters for the 4 resolvers), `players.py` (the built-in player kinds and their profiles) |
| `playback.py` | `resolve()` picks a source provider by `target["kind"]`; `_resolve_plex/_file/_darr/_darr_vod` still live here; play/stop/pause/seek; `_launch_on_ha` |
| `players.py` | `PROFILES` (the live registry table), `can_direct_play`, `norm_container`, `stream_fmt`, `darr_norm_of` |
| `catalog/` | **Catalog layer.** `base.py`/`models.py` (provider interface, `Availability`, `Service`, `TitleHit`), `seerr_catalog.py`, `tmdb_catalog.py` (fallback), `service_map.py` (catalog service name -> stable handoff key), `__init__.py` (facade: `where_to_watch`, `search`, `services`, `status`) |
| `hadiscover.py` | Finds players from HA every ~2 min (TECHO5, Android TV, generic `ha`) |
| `autoheal.py`, `landmines.py` | If direct play fails on a device, retry through the proxy and remember the combination |
| `go2rtc.py`, `cameras.py`, `camerasign.py`, `routers/cameras.py` | **Camera source.** go2rtc client; resolver + ffmpeg relay command; signed relay URLs; `/api/cameras`, snapshot, `/play/camera/...` |
| `handoff/` | Handoff ladder (data in `strategies.json`), `routers/handoff.py` |
| `plex.py`, `fslib.py`, `dispatcharr.py`, `darrvod.py`, `epg.py` | Source implementations |
| `transcode/` | ffmpeg proxy (`/transcode`), NVENC if available else CPU |
| `routers/` | HTTP API (`/api/*`, OpenAPI at `/docs`); `routers/catalog.py` serves `/api/catalog/{status,search,services,availability}` |
| `web/` | Vue SPA, built into `va/static` |

Target kinds the resolver understands: `plex`, `file`, `darr` (live TV),
`darrvod`, `camera` (go2rtc). A source provider registers itself for one kind.

### Things that are easy to get wrong

- **Camera relay URLs are signed and expire (12 h), because they have no login**
  (the TV has none). Anyone holding a URL can watch until it expires. Do not
  loosen `camerasign.verify`. The signing secret lives in the KV table
  (`camera:secret`).
- **go2rtc's MP4 endpoint only carries MP4-compatible audio.** A camera with
  G.711 audio gives video only unless go2rtc converts it (`#audio=aac` on its
  source). Not a VA bug; say so to users.
- **Do not add `-fflags nobuffer -flags low_delay` to the camera ffmpeg
  command**: in a local test a video-only feed came out empty with them.

- **Unknown container never goes direct.** A device must be able to demux the
  container, not just decode the codecs (`direct_containers` in the profile).
- **`players.PROFILES` is the live registry dict**, not a copy. Register new
  player kinds with `providers.register_player_kind`; do not edit PROFILES in place.
- **Normalized stream format is per profile** (`stream_fmt`, default `ts`;
  `mp4` for Android TV/Cast). Never hard-code `fmt=ts` again; use
  `players.stream_fmt(player)`.
- **Android TV needs two HA entities.** The Cast entity plays URLs
  (`media_player_entity`). The Android TV Remote entity (`remote_entity`) only
  launches apps and deep links; its `play_media` rejects video URLs. The ADB
  `androidtv` platform has no `play_media`. Verified in HA core source.
- **Deleting a discovered player dismisses its entity** (`ha:dismissed` in KV)
  so it does not come back. Rediscovery of a deleted player is blocked until
  that key is cleared.
- **Catalog answers never contain a service's own title id**, only which
  service has the title (Seerr and TMDB both give names/ids of services, not
  deep links). Handoff therefore works at search level first. Any UI that shows
  catalog data must show the JustWatch attribution (`catalog.ATTRIBUTION`,
  included in every API answer).
- **Name collision to avoid:** `va.catalog.services()` is a function, so the
  service table module is called `service_map`, not `services`.
- `autoheal.py` still names `plex`, `file`, `darrvod` directly; it is not yet
  driven by the registry.
- Code comments and some strings are in Spanish (upstream). Whether to
  translate them is an open decision; do not mass-translate without asking.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest                       # all tests (fast, no network)
(cd web && npm install && npm run build)          # SPA -> va/static
VA_DATA_DIR=$PWD/data SUBCACHE=$PWD/data/subcache \
  .venv/bin/python -m uvicorn va.server:app --host 0.0.0.0 --port 8099
```

Environment: `VA_DATA_DIR`, `SUBCACHE`, `VA_PUBLIC_URL`, `VA_HA_URL`,
`VA_HA_TOKEN` (see README). Tests set their own temporary data dir
(`tests/conftest.py`), so they never touch a real install.

## How we work here

1. **Characterization tests first.** The upstream code had no tests. Before
   changing behavior, pin the current behavior with a test, then change it.
2. **Refactors change no behavior.** A refactor commit must leave all existing
   tests green without editing them. Say "no behavior change" only if that holds.
3. **Golden profile snapshot.** `tests/golden/profiles.json` pins the player
   profile table. If you change profiles on purpose, regenerate it and check
   the diff shows only what you meant:
   ```bash
   VA_DATA_DIR=$(mktemp -d) .venv/bin/python -c "import json; from va import players; \
   json.dump(players.PROFILES, open('tests/golden/profiles.json','w'), indent=2, sort_keys=True, ensure_ascii=False)"
   ```
4. **Branches, not the default branch.** Work on a branch, push it to the fork, open a PR.
   Do not push to `master` (this repo's default; the integration repo uses `main`)
   without being asked. PRs: `gh pr create` is blocked here (GraphQL); use
   `gh api repos/<owner>/<repo>/pulls -f title=... -f head=... -f base=...`.
5. **Be honest about what is unverified.** Nothing here has been run against
   real Plex, Dispatcharr, Android TV or Apple TV hardware. Say so in commits
   and in this file; do not claim "works" from unit tests alone.
6. Keep upstream's license and copyright notice. To pull upstream changes:
   `git remote add upstream https://github.com/adocampo/video-assistant`.

## Status

Last updated: 2026-12-12 (UniFi Protect provider on `feature/protect-provider`).

### Branches

2026-12-12: the stack (refactor, Android TV, catalog, handoff, players page) was
merged into `master` through PRs #1 to #5 in this fork (merge commits). The
integration repo's sidebar panel PR #1 was merged into its `main`. Nothing was
run on real hardware first. The fork also has a `rebranding` branch that this
work did not create; untouched. New work: branch off `master`.

### Done

- 157 tests: direct-play decision, profile table (golden), resolve routing,
  provider registries, Android TV discovery and format, catalog (fake HTTP).
- Source provider registry; `resolve()` no longer hard-codes the four kinds.
- Player kinds registered in `va/providers/players.py`; `PROFILES` is the registry.
- **Android TV player kind** (`androidtv`): conservative Cast profile (H.264,
  mp4/mov/m4v/webm direct, fMP4 normalized stream); discovery pairs a `cast`
  entity with its `androidtv_remote`/`androidtv` entity (by registry device,
  else by friendly name); an existing `ha` player upgrades in place, keeping
  user overrides; remote-only entities are no longer offered as generic players
  (they cannot play URLs).

- **Catalog layer**: `GET /api/catalog/{status,search,services,availability}`.
  Seerr first (`/api/v1/movie|tv/{id}` -> `watchProviders` per country,
  `/search`, `/watchproviders/*`, `X-Api-Key`), TMDB direct as fallback (adds
  the rent list). Reuses the existing `seerrUrl`/`seerrApiKey`/`tmdbApiKey`
  settings. New settings: `watchRegion` (ISO code, default US) and
  `subscriptions` (list of catalog service ids). `where_to_watch` marks which
  services you subscribe to and returns `usable` (included-with-subscription
  and subscribed), each with a `handoff` key when the app is known.

- **Handoff ladder** (`va/handoff/`): `strategies.json` (versioned data, per app
  per platform: package name plus strategies), `registry.py` (loader),
  `ladder.py` (`run_ladder`: tries title, then search, then launch; falls down a
  rung when sending raises; reports the level reached), `transport.py` (Android
  TV: HA `media_player.play_media` on `remote_entity`, type `app` for a package
  name, `url` for a link), `open.py` (`open_title`: catalog `where_to_watch` ->
  first usable app we know -> ladder). API: `GET /api/handoff/apps`,
  `POST /api/handoff/open` (`player_id, media, tmdb_id, title, service?`).
  Non-Android-TV players get status `unsupported` with a reason.
  Verified by reading code: androidtvremote2 0.3.3 turns a bare package name
  into `market://launch?id=<pkg>` and sends anything with a URL scheme as is.

- **Players overview page** (`web/src/views/NowPlayingView.vue`, route `/players`,
  first item after Discover in the sidebar): one card per player with state,
  title, show/episode, progress, pause/play and stop. It only reads `players`
  and `nowPlaying` from `lib/players.js` (the existing 5 s polling), so there is
  no new API. Rendered once with a mocked API in headless Chromium (screenshot
  looked right); not tried against real players. English and Spanish strings.
- **Home Assistant sidebar panel** (integration repo, v0.7.0): a custom panel
  showing this web UI in a frame, opening on `/players`, like Music Assistant's
  panel. That includes all settings screens (sources, players, users, system).
  The server sets no frame-blocking headers (checked by grep). Never run in a
  real HA.

- **UniFi Protect provider** (`va/protect.py`, source kind `unifi_protect`):
  `POST /api/sources/unifi-protect` (`name, url, api_key, verify_tls`; checks the
  key by listing cameras), `PUT /api/sources/{id}` (url, and a new key sent in the
  `password` field). Its cameras appear in `GET /api/cameras` (`type`, and per
  camera `name` = Protect camera id, `label` = display name), snapshots go
  through `GET /api/cameras/{src}/snapshot?name=<id>`, and playing uses the same
  `camera` target (`name` = id, optional `label`). The relay asks Protect for the
  RTSPS address **at connect time** (creating the streams if the console has
  none), strips the `?enableSrtp` ending, and runs ffmpeg over TCP RTSP. API key
  is stored in clear in the source config (like the other credentials) and is
  hidden from `GET /api/sources/{id}`. Verified from the uiprotect source
  (v25.8.1): header `X-API-KEY`, base `/proxy/protect/integration`, the endpoints
  above. Cameras page: add dialog has a go2rtc / UniFi Protect switch.
- **Cameras page** (`web/src/views/CamerasView.vue`, route `/cameras`, sidebar
  item after Players): grid of snapshots (refreshed every 10 s while the tab is
  visible; a failed snapshot shows a placeholder), click a camera to play it on
  the player selected in the bar (or pick another from the card menu), per-server
  error banner, dialog to add a go2rtc server, chips to remove one. English and
  Spanish. Rendered with a mocked API in headless Chromium only; the web player
  (browser as target) with a live relay is untested.
- **Camera source** (`camera` target kind, go2rtc): `POST /api/sources/go2rtc`
  (`name, url, username?, password?`; checks it really is go2rtc by listing its
  streams), `PUT /api/sources/{id}` to edit, `GET /api/cameras` (every go2rtc
  server and its streams, each with a ready-made `target`; one dead server does
  not hide the others), `GET /api/cameras/{src}/snapshot?name=` (JPEG, needs
  login). Playing: target `{"kind":"camera","src_id":N,"name":"<stream>"}`
  through the normal `/api/play`; the player gets a signed relay URL
  (`/play/camera/{src}/{name}?fmt=&exp=&sig=`) in its own `stream_fmt` (mp4 for
  Android TV, ts for TECHO5). The relay runs ffmpeg over go2rtc's live MP4:
  video copied, audio to AAC, `reencode: true` in the target for H.265 cameras
  (libx264, CPU heavy). Camera servers are **not** listed in `/api/sources`, so
  the existing screens do not try to browse them as libraries.
  Also checked locally (before the real go2rtc test): the exact ffmpeg command, run against a fake go2rtc serving
  generated MP4 (H.264 with and without Opus audio): ts, mp4 and re-encode all
  produced valid H.264 + AAC (video-only stays video-only).
  One existing test changed on purpose: `test_builtin_sources_registered` now
  expects `camera` too.

### Not verified / known gaps

- **UniFi Protect has never run against a real console.** Tests use fake HTTP.
  TLS to the console (self-signed) through ffmpeg's `rtsps` is untested; the
  RTSP relay command was not exercised against a server either (the attempt to
  run a locally built go2rtc as a test server was blocked, so the go2rtc client
  is also still checked against fakes only). The API key grants the full
  Protect API, not just viewing; Protect keys cannot be limited to read-only
  (as far as the docs read). The console may name an interface the VA host
  cannot reach in the RTSPS address (uiprotect has `override_connection_host`
  for this); not handled.

- **Cameras vs a real go2rtc (checked 2026-12-12):** go2rtc 1.10.0+dev
  (revision 41e43dc) built from source and run on localhost with Basic auth and
  `local_auth: true`, with a virtual test camera and a file-backed stream. Real
  results: `GET /api/streams` shape matches the client; wrong or missing
  credentials give 401 (client reports it); `frame.jpeg` returns a JPEG; our
  ffmpeg relay command over `stream.mp4` produced valid H.264 (+AAC when the
  stream has audio) as both mpegts and fragmented MP4, and the same worked
  through a running VA server with a signed URL (a tampered signature got 403).
  **Still untested:** a real camera, a real Cast/Android TV playing the relay,
  and end-to-end latency on a TV. Note go2rtc skips auth for localhost unless
  `local_auth: true`. The Basic auth header is visible in the VA host's process
  list.
- **Relay latency fix:** the shared `_stream_ffmpeg` waited to fill 64 KB before
  sending, which delayed low-bitrate cameras by seconds; camera relays now pass
  `live=True` (uses `read1`). Other relays are unchanged.
- No Home Assistant camera entities, no PTZ, no recording, no motion events.

- **The HA panel has never run in a real Home Assistant.** Login inside the frame
  uses the server's cookie (SameSite=lax), which only works when HA and the
  server share a site (same host name). Different domains need the cookie
  changed (SameSite=None; Secure); not done. HA on https cannot frame an http
  server; the panel says so and offers a link.
- Players page: card art needs the player's `thumb` to be an absolute or
  root-relative URL (`/...`); plain Plex thumb paths are not resolved yet and
  fall back to the icon. Show titles are repeated for series (title and show).

- **Handoff has never run on a device.** Package names and the Netflix/YouTube
  search URLs are from general knowledge and are all `verified: false`. The
  Remote protocol is fire-and-forget, so "level reached" means "sent", never
  "the app handled it" (`confirmed` is always false). Disney+, Max, Prime,
  Hulu, Apple TV+, Paramount+, Peacock have launch only (no search pattern yet).
  No title-level links (no reliable id source). No "test this app" probe yet.

- **Catalog code was written from Seerr's source and API spec, not run against
  a live Seerr or TMDB.** Tests use fake HTTP. First thing to do with real
  credentials: call `/api/catalog/availability` for a known title.
- `service_map.py` aliases are from how TMDB usually names services; unverified.
  `KNOWN_IDS` is empty. Fill it from a real `/api/catalog/services` answer.
- No UI yet for picking subscriptions or region; use `PUT /api/settings`
  (`subscriptions: [ids]`, `watchRegion`) after reading `/api/catalog/services`.
- The resolver does not call the catalog or handoff itself yet; only `/api/handoff/open` does.

- **Android TV profile and fMP4-over-Cast are guesses from documentation.**
  Needs a real device test; loosen the profile (HEVC, MKV, AC-3) only after.
- Live TV and VOD relays (`_resolve_darr`, `_resolve_darr_vod`) ignore
  `stream_fmt`; behavior on Cast is untested.
- Android TV players cannot be created by hand through `POST /api/players`
  (it only takes `play_service`); they come from discovery.
- Pairing a Cast entity with its Remote entity is a heuristic (same registry
  device, else same friendly name). `remote_entity` can be set in config by hand.
- The resolver functions still live in `playback.py`; `autoheal.py` is not
  registry-driven.
- `remote_entity` is used only by handoff (`va/handoff/transport.py`).

### Next (in order)

1. Handoff follow-ups: "test this app" probe, confirm patterns on a real Android
   TV and fill `verified`/`last_confirmed`, call it from the resolver (catalog
   first when no local source), more apps' search patterns.
2. Players overview: remaining parts (handoff playback status; art for Plex items;
   check the panel in a real HA).
3. Camera follow-ups: Protect motion events (`/v1/subscribe/events` WebSocket),
   HA integration support, WebRTC/HLS for the built-in player.
4. Apple TV player and handoff providers (AirPlay and `pyatv`).
5. Built-in Home Assistant player (see Requirements below).
6. Title-level links only where a reliable ID source exists.
7. HA add-on packaging.

### Leads to explore (from the owner)

- **The owner's existing Hermes agent setup.** Before this project, the owner and
  his Hermes agent built a Home Assistant voice flow that plays videos from his
  **Plex or Jellyfin** server on his **Android TV**, and also **YouTube**. He
  reports it works pretty reliably. **Explore how that is set up** (ask the owner
  where it lives: HA config, scripts, an add-on or the agent's own repo) and see
  what code or approach can be reused here, especially for: playing Plex/Jellyfin
  items on Android TV (compare with our Cast + fMP4 guess, which is untested),
  YouTube playback or launch (our handoff has only a search-URL guess), and the
  voice path (compare with the integration's Assist tools). Where it differs from
  what this repo assumes about Android TV, prefer what is known to work, and say
  so in Status. Jellyfin is also on the planned-sources list. Not started; the
  agent has not seen that setup.
  - The owner also recalls that the YouTube part uses **Home Assistant's own
    YouTube integration**, which needs a **Google Cloud project with API access**
    set up by the user (more involved, but documented by Home Assistant). This is
    the owner's memory, not checked: verify what that integration actually
    provides (browsing/search versus playback) in HA's docs and source before
    relying on it, and prefer it over our guessed YouTube search URL if it works.

### Requirements from the owner (not yet designed in detail)

- **Players overview with live play status, like Music Assistant.** (First version
  built; see Done.) Opening
  Video Assistant (its UI inside Home Assistant, the web UI, or a companion
  app) shows every player and what each is playing right now: title, state,
  progress, and controls. This is the owner's clarification of an earlier
  broader wording, so it is a screen first, not a protocol.
  - **Already exists in the web UI (upstream):** `PlayerBar.vue`,
    `PlayersPopup.vue`, `PlayersView.vue` read `nowPlaying` from
    `web/src/lib/players.js`, which polls `GET` now-playing
    (`playback.now_playing()` builds it from HA states plus VA's live session).
  - **Still missing:** (1) showing that UI inside Home Assistant (an HA panel or
    add-on ingress, as Music Assistant does); (2) status of handoff playback
    (after opening a streaming app we only know "app opened" plus what the
    player's own HA entity reports); (3) a stable status API for a companion
    app. A push stream (SSE/WebSocket) is an optimization over polling, not
    required for this.
- **Built-in player inside Home Assistant**, like Music Assistant: the server
  acts as a player itself (the existing web player), hosted in an HA panel or
  dashboard card, plus a media browser in the integration. Browsers decode
  fewer codecs than Android TV, so expect more transcoding (probably HLS).
  Streaming-app titles stay handoff-only.

### Deferred by the owner

- **Companion app** (like Music Assistant's): scratched for now, comes later.
  Do not design for it yet. The players overview inside Home Assistant is still
  wanted; a standalone companion app is not.

### UniFi Protect provider: research notes (the provider is built; see Done)

Works today without a provider: enable RTSP on the camera in Protect and add it
to go2rtc with an `rtspx://` URL (go2rtc's README says to use `rtspx://` for
UniFi, which skips HTTPS verification). A native provider would add discovery,
snapshots and motion events. What was read (Ubiquiti developer docs, an OpenAPI
copy, uiprotect discussion #442, a third-party module):
- Official Integration API, local base `https://<console>/proxy/protect/integration`,
  routes under `/v1/`. API key is created in the console (Settings -> Control
  Plane -> Integrations). **The exact header name was not confirmed** (believed
  `X-API-KEY`); test it first.
- `GET /v1/cameras` (list, no stream URLs), `GET /v1/cameras/{id}/snapshot`
  (`channel`, `highQuality`; 503 when offline), `POST /v1/cameras/{id}/rtsps-stream`
  with `qualities` (high/medium/low/package) creates the RTSPS URLs, `GET` reads
  them; `GET /v1/subscribe/events` and `/v1/subscribe/devices` are WebSockets.
- No browser-playable stream: RTSPS only, so video still goes through go2rtc or
  VA's ffmpeg relay. Self-signed certificate on the console likely needs
  verification off (as go2rtc does for `rtspx`).
- Design idea: a `unifi_protect` source kind (url + API key) whose cameras feed
  the same `camera` target; discovery lists cameras, resolver creates/reads the
  RTSPS URL, relay reuses `cameras.ffmpeg_cmd` with an RTSPS input.

### Open decisions

- Final fork names (currently the same as upstream, under `bb12489`).
- How much of the Vue web UI to keep.
- Translate the Spanish comments or not.
- Keep TECHO5 (Echo Show firmware) support or drop it.

## Reference

The architecture write-up (diagrams, catalog and handoff design, build order)
is a Claude Doc: "Video Assistant fork architecture"
(https://claude.ai/artifact/D2gKkrD9kMyvk6R1ekaA6r, private to the owner). This
file carries the parts an agent needs; ask the owner for the doc if more is needed.
