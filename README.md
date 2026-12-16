# Music Assistant Curated Radio

A replacement for radio mode in [Music Assistant](https://music-assistant.io/).

Pick one song, and instead of a provider's recommendation engine wandering
off into deep cuts nobody in the room has heard of, this keeps playback in
familiar, recognisable songs in the same lane, pulled in small batches and
topped up automatically as the queue runs down.

Install it through HACS, point it at a player, paste a free Last.fm key, and
there is nothing else to set up. No helpers, no `rest_command`, no YAML.

> This is not Music Assistant's built-in radio mode, and it does not modify
> it. Music Assistant's own radio mode is left switched off on everything
> this queues; the two are alternatives, not layers.

## How it works

1. Someone picks a song on the Music Assistant player, outside whatever
   automation normally queues music.
2. The integration notices the newly playing track is not the one the queue
   predicted, which means playback was jumped by hand. It **replaces** the
   stale queue tail, starting fresh from the new pick.
3. It reads the artist off that track and asks Last.fm for similar artists,
   weighted so the batch is mostly names you would recognise. Anyone whose
   audience is far below the rest of that pool is dropped, because a
   neighbour whose whole catalogue is obscure gives a station nothing but
   tracks nobody knows.
4. Each artist contributes its best-known tracks. Live versions, holiday
   content, karaoke, demos, commentary and anything played recently are
   filtered out. How deep into an artist a station goes depends on how well
   known each song actually is, from Last.fm's per-song listener counts:
   a song has to hold a share of that artist's own biggest to be drawn at
   all, which is genre-neutral because both numbers come from the same
   artist. The Beatles and Michael Jackson are effectively uncapped, and
   Hank Williams Jr keeps his catalogue on a curve of 83/65/42 despite a
   biggest record of only 38,000 listeners; a one-hit wonder contributes
   its one hit, because the next thing it has is single figures.
5. Those candidates are then **programmed** rather than shuffled, to a
   music clock borrowed from commercial radio. Each record is filed as
   Power, Secondary or Deep by how much of its own artist's biggest song
   it holds, which is genre-neutral because both numbers come from the
   same artist. The hour is then built Power-first: a Balanced batch is
   twelve Power, five Secondary, two Deep and one Gold across twenty
   slots, every block opens on a Power, no two unfamiliar records are
   ever adjacent, and it closes on a Power. Plain round-robin plays
   everyone's biggest track and then everyone's second, so an hour
   front-loads its hits and fades. No artist plays more than twice in a
   row. See [The music clock](#the-music-clock).
6. As the batch plays down to its last couple of tracks, it **refills**
   without touching what is already queued. The refill is built around an
   artist from the stronger half of the batch that just played, preferring
   those closest to where the station started. That is what lets an
   evening drift naturally instead of being locked to one batch decided at
   the start, without sliding into ever smaller artists or sideways into
   somebody else's station as it goes.

## Requirements

- **Music Assistant, set up as a Home Assistant integration.** The add-on
  alone is not enough: this uses Music Assistant's config entry, its
  actions, and its client.
- **A streaming provider with a large catalogue.** This is a real
  prerequisite rather than a nicety. Every batch works by searching a
  catalogue of millions and taking the best-known results, so a Music
  Assistant running over a local file library will disappoint: Last.fm
  suggests artists you do not own, searches return only what is on your
  disk, and "that artist's biggest songs" becomes "whichever of their
  albums I happened to rip". Developed and tested against Tidal.
- **A free [Last.fm API key](https://www.last.fm/api/account/create).** Only
  the API key is needed, not the shared secret; every lookup is anonymous
  and read-only. It is asked for during setup and validated there, because
  without it there are no similar artists at all and every batch would be
  the seed artist alone.

Nothing else. No MCP server, no external service beyond Last.fm, and
`requirements` in the manifest is empty: every import is either the
standard library or Home Assistant itself.

## Installation

### HACS

1. HACS → three-dot menu → **Custom repositories**.
2. Add this repository's URL with category **Integration**.
3. Install **Music Assistant Curated Radio**, then restart Home Assistant.
4. Settings → Devices & Services → **Add Integration** → *Music Assistant
   Curated Radio*.

### Manual

Copy `custom_components/ma_curated_radio` into your Home Assistant
`config/custom_components/` directory and restart.

## Setup

The config flow asks for two things:

| Field | Notes |
|---|---|
| Player | The **Music Assistant** `media_player` entity, not the underlying device entity. If your speaker appears twice, you want the one Music Assistant provides. |
| Last.fm API key | Validated during setup, and stored in the config entry rather than `secrets.yaml`. |

The Music Assistant instance is read off the player from the entity
registry, so there is nothing to pick and no way to pair a player with the
wrong instance.

Add the integration once per player you want this behaviour on.

## What it creates

One service device per player, carrying everything below. Nothing is
created outside that device, and nothing is written to your configuration.

| Kind | Entities |
|---|---|
| Switches | Curated radio (the master switch), Seed from the song, Skip live recordings, Skip remixes, Skip holiday tracks |
| Sensors | Last batch seed, Last batch built, Last manual pick, Muted artists, Version |
| Numbers | Similar artists per batch, Tracks per artist, Tracks per batch, Drop artists below, Degrees of separation, Most in a row from one artist, Refill threshold, Replay when weaker by, Skips before muting an artist |
| Selects | Station style, Familiarity, Explicit content, Muted artist to release, Song to release |
| Buttons | Build a batch now, Skip and do not play again, Build a playlist, Unmute selected artist, Unmute all artists, Allow selected song, Forget everything it learned |

The rest of the settings live behind **Configure**, because they are set
once and forgotten rather than reached for.

## Options

Most of this is tunable afterwards from the integration's **Configure**
button, and the ones marked per station style are set from their own
entities instead, so a dashboard can carry them. Defaults in brackets.

The three that shape a batch are held **per station style**, because the
styles want opposite things: Artist radio is a showcase built around one
name, Balanced is a station. The same dashboard controls follow
whichever style is selected, so tuning one cannot quietly retune another.

| Option | What it does |
|---|---|
| Similar artists per batch | How many Last.fm-similar artists join the seed artist. Zero keeps every batch to the seed artist alone. **This is where Power comes from:** each artist supplies about one record they are known for, so twelve Power slots need about twelve artists. Per station style: 3 for Artist radio, 12 for Balanced, 8 for Discovery. Set from its own entity, not from Configure. |
| Tracks per artist | How many tracks to draw from each artist. The seed draws more, by the station style's multiplier. Depth rather than breadth, and depth is where Deep tracks come from: an artist's third record is rarely one they are known for. Per station style: 3 for Artist radio and Discovery, 2 for Balanced. Set from its own entity, not from Configure. |
| Tracks per batch | How many of the drawn tracks actually play, which is what lets a batch reach deeper without getting longer. Zero plays everything drawn. Per station style: 20 for Balanced and Discovery, 0 for Artist radio. Set from its own entity, not from Configure. |
| Drop artists below [10%] | Drop a similar artist whose audience is below this share of the pool's own median. Catches a neighbour whose whole catalogue is obscure without penalising a genre Last.fm undercounts. Zero disables it. Set from its own entity, not from Configure. |
| Station style [balanced] | **Artist radio** always builds from the artist you picked and never wanders. **Balanced** wanders but stays inside the degree fence below. **Discovery** wanders without limit, which is the point of it. |
| Seed from the song [on] | Build the station from the songs people play alongside the one you picked, rather than from the artists people play alongside its artist. Asking about the artist returns a name and leaves the provider to choose the record, which is how a Michael Jackson station ends up playing Kool & the Gang's "Summer Madness" instead of "Cherish". Asking about the song returns the records themselves. Also holds the hour to the era and genre the pick came from, and reseeds each refill from a strong record of the batch before. Turn it off to get the artist-graph behaviour back, which is worth doing for a lane too obscure to have a crowd. Set from its own entity, not from Configure. |
| Degrees of separation [3] | How far a session may travel from the artist that started it. Ignored by Artist radio and Discovery. Still applies when seeding from the song, and note what it measures: hops through the *artist* graph. A pick admits the whole crowd at one hop, so it never bites on the first batch, but later refills reseed from an artist already a hop or two out, and on a tight setting the fence will start refusing new names from hour three onward. Raise it if late evenings feel narrow. |
| Familiarity [familiar] | How strongly the artist draw leans on Last.fm's match score, which tracks how recognisable an artist is. **Familiar** crowds selection to the top of that ranking, **Adventurous** ignores it, **Balanced** sits between. Applies to the artist draw only: a song's crowd is banded rather than weighted, because its tail is as strong as its head. |
| Shortest track [90 s] | Anything shorter is treated as commentary, an interlude or a skit rather than a song, because search returns those alongside the real tracks. Zero accepts everything. |
| Most in a row from one artist [2] | How many tracks by the same artist may play back to back. Two lets an artist station feel like an artist station without anyone monopolising the hour. |
| Skipped song stays away for [30 days] | How long a song turned down with **Skip and do not play again** stays out. An ordinary skip does not start this clock. |
| Skips in a row before muting an artist [3] | Turn down this many of one artist's tracks consecutively and they stop being suggested. A track played through resets the run. Zero switches muting off. |
| Muted artist stays away for [30 days] | How long a muted artist stays out of the similar-artist pool. |
| Refill threshold [2] | Top the queue up once this many tracks or fewer remain after the one playing. |
| Replay when weaker by [55%] | How far a station may fall below the batch it opened with before records it has already played are allowed back in. Measured against the session's own start, so it means the same in country as in rock where absolute listener counts never do, and judged on the batch about to be queued rather than the one just played. Once past it, up to three already-played records are let back through the repeat window, biggest first, and one cannot return a second time until everything within the same percentage of the best has had its turn. Read from the *previous* batch's measurement, so the correction lands on the very next hour rather than the one after. Refills only. Set by ear across one long session: 46% below the opening batch still sounded right, 53% sounded slightly weak. Set from its own entity. |
| Bulk load size [3 tracks] | A manual pick is one track; a playlist or album is many. A queue is left alone when it holds at least this many tracks nobody here chose, nothing after them is ours either, AND its size moved by at least this much. Both tests are needed: loading a playlist usually replaces the queue rather than adding to it, so growth alone misses it, while size alone cannot see a song picked from within a playlist, which barely moves the count and is still a pick. |
| Repeat memory [120 min] | How long a title cannot play again at all. Zero disables that window. Separately, and not adjustable, a song heard in the last eight hours waits until its artist has nothing fresh left, so a returning artist plays their other hits first. |
| Settle delay [3 s] | How long to wait after a manual pick before rewriting the queue. |
| Cooldown script or automation | Mostly unnecessary now that bulk loads are detected on their own. Point it at another routine that rebuilds this player's queue if you want belt and braces. |
| Cooldown window [120 s] | How long after that routine runs to skip detection entirely. |
| Provider filter | Comma-separated provider prefixes to restrict tracks to, e.g. `tidal`. Empty allows every provider. |
| Explicit content [no preference] | **Clean only** drops anything flagged explicit, for when younger ears are in the room. **Prefer explicit** puts the original ahead of the radio edit. |
| Skip live recordings [on] | Live versions rank high in popularity searches and rarely suit background listening. |
| Skip remixes [off] | Drops remixes and club mixes. Off by default, since a remix is sometimes the version people know. Worth turning on for a station whose era the remixes are not from: an hour of seventies rock does not want a 2021 dance remix, however big it is. |
| Skip holiday tracks [on] | A popularity ranking will surface an artist's Christmas album in September. |
| MusicDB address [empty] | Optional, and almost nobody has one: the address of a private MusicDB web service. See [A private music database](#a-private-music-database). Empty turns it off. |

## A dashboard to paste in

The settings worth reaching for day to day have their own entities, so a
dashboard can carry them; the rest live in Configure. Building a dashboard
by hand is a chore, so this is the one actually in use, kept in step with
the integration.

Entities are named after the config entry title, so a player set up as
"Family Room Stereo" gets `switch.family_room_stereo_curated_radio` and so
on. **Find and replace `family_room_stereo` with your own slug**, and point
the `media_player` entity near the top at your player.

To use it: **Settings → Dashboards → Add dashboard → New dashboard from
scratch**, open it, then the pencil → three-dot menu → **Raw configuration
editor**, and paste over what is there.

<details>
<summary>Dashboard YAML</summary>

```yaml
views:
  - title: Curated Radio
    path: station
    type: sections
    icon: mdi:radio
    max_columns: 3
    badges:
      - type: entity
        entity: switch.family_room_stereo_curated_radio
        name: Curated radio
        show_name: true
        show_state: true
        tap_action: {action: toggle}
      - type: entity
        entity: sensor.family_room_stereo_version
        show_name: true
        show_state: true
      - type: entity
        entity: sensor.family_room_stereo_last_manual_pick
        show_name: true
        show_state: true
        state_content: [state]

    sections:
      - type: grid
        background: {color: purple, opacity: 8}
        cards:
          - type: heading
            heading: Now playing
            icon: mdi:speaker
          - type: media-control
            entity: media_player.family_room_stereo_2
            grid_options: {columns: full, rows: 6}
          - type: tile
            entity: media_player.family_room_stereo_2
            name: Volume
            icon: mdi:volume-high
            color: purple
            hide_state: true
            features_position: inline
            features:
              - type: media-player-volume-slider
                show_mute_button: true
            grid_options: {columns: full}
          - type: tile
            entity: button.family_room_stereo_skip_and_do_not_play_again
            name: Not this one
            icon: mdi:thumb-down-outline
            color: red
            hide_state: true
            grid_options: {columns: full}

      - type: grid
        background: {color: blue, opacity: 8}
        cards:
          - type: heading
            heading: Station
            icon: mdi:tune-variant
          - type: tile
            entity: button.family_room_stereo_build_a_batch_now
            name: Build a batch
            color: purple
            hide_state: true
            grid_options: {columns: 6}
          - type: tile
            entity: button.family_room_stereo_build_a_playlist
            name: Build a playlist
            color: purple
            hide_state: true
            grid_options: {columns: 6}
            tap_action:
              action: perform-action
              perform_action: button.press
              target:
                entity_id: button.family_room_stereo_build_a_playlist
              confirmation:
                text: >-
                  Rebuild the Curated Radio playlist, seeded from what is
                  playing now? It takes a few minutes and replaces the
                  playlist's current contents. Playback is untouched.
          - type: tile
            entity: sensor.family_room_stereo_last_batch_seed
            name: Last batch seed
            color: purple
            grid_options: {columns: 6}
          - type: tile
            # Its own sensor rather than the seed's last_updated, which a
            # Home Assistant restart resets to the time of the restart.
            entity: sensor.family_room_stereo_last_batch_built
            name: Built
            color: purple
            grid_options: {columns: 6}

          - type: markdown
            # What the last batch queued, in order. The batch as built,
            # so it does not shrink as songs play and knows nothing about
            # anything added by hand: Music Assistant's own panel is
            # still where the live queue lives.
            title: In this batch
            entity_id:
              - sensor.family_room_stereo_last_batch_seed
            content: >-
              {% set b = 'sensor.family_room_stereo_last_batch_seed' %}{% set t =
              state_attr(b,'tracks') %}{% set span = state_attr(b,'year_span') %}{%
              if t %}{% if span %}**{{ span }}** · {{ state_attr(b,'years_known') }}
              of {{ t | count }} dated

              {% endif %}{% for s in t %}{{ loop.index }}. {{ s }}

              {% endfor %}{% else %}Nothing queued yet.{% endif %}
            grid_options: {columns: full}
          - type: heading
            heading: Tuning · per station style
            heading_style: subtitle
          - type: tile
            entity: select.family_room_stereo_station_style
            name: Station style
            color: blue
            hide_state: true
            features:
              - type: select-options
            grid_options: {columns: full}
          - type: tile
            entity: select.family_room_stereo_familiarity
            name: Familiarity
            color: blue
            hide_state: true
            features:
              - type: select-options
            grid_options: {columns: full}
          - type: tile
            # Which version of a song, rather than which songs, so it
            # changes with who is in the room rather than with the station.
            entity: select.family_room_stereo_explicit_content
            name: Explicit content
            color: blue
            hide_state: true
            features:
              - type: select-options
            grid_options: {columns: full}
          - type: tile
            # Above the artist-graph settings below it, because turning
            # this off is what brings them back into play.
            entity: switch.family_room_stereo_seed_from_the_song
            name: Seed from the song
            icon: mdi:music-note-plus
            color: blue
            grid_options: {columns: full}
          - type: tile
            entity: number.family_room_stereo_degrees_of_separation
            name: Degrees of separation
            icon: mdi:vector-polyline
            color: blue
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_station_style
                state: balanced
          - type: tile
            entity: number.family_room_stereo_similar_artists_per_batch
            name: Similar artists
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}
          - type: tile
            entity: number.family_room_stereo_tracks_per_artist
            name: Tracks per artist
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}
          - type: tile
            entity: number.family_room_stereo_tracks_per_batch
            name: Tracks per batch
            color: blue
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}
          - type: tile
            entity: number.family_room_stereo_drop_artists_below
            name: Drop artists below
            color: blue
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}
          - type: tile
            entity: number.family_room_stereo_most_in_a_row_from_one_artist
            name: Most in a row
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}
          - type: tile
            entity: number.family_room_stereo_refill_threshold
            name: Refill threshold
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: 6}

          - type: heading
            heading: Filters
            heading_style: subtitle
          - type: tile
            entity: switch.family_room_stereo_skip_live_recordings
            name: Skip live
            color: blue
            grid_options: {columns: 6}
          - type: tile
            entity: switch.family_room_stereo_skip_holiday_tracks
            name: Skip holiday
            color: blue
            grid_options: {columns: 6}

      - type: grid
        background: {color: amber, opacity: 8}
        cards:
          - type: heading
            heading: What it has learned
            icon: mdi:school
            badges:
              - type: entity
                entity: sensor.family_room_stereo_muted_artists
                icon: mdi:account-cancel
                show_state: true
                show_name: false
              - type: entity
                entity: sensor.family_room_stereo_muted_artists
                icon: mdi:music-note-off
                show_state: true
                show_name: false
                state_content: [suppressed_tracks]

          - type: heading
            heading: Let one back in
            heading_style: subtitle
            visibility:
              - condition: or
                conditions:
                  - condition: state
                    entity: select.family_room_stereo_muted_artist_to_release
                    state_not: Nothing to release
                  - condition: state
                    entity: select.family_room_stereo_song_to_release
                    state_not: Nothing to release
          - type: tile
            entity: select.family_room_stereo_muted_artist_to_release
            name: Muted artists
            color: amber
            hide_state: true
            features:
              - type: select-options
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_muted_artist_to_release
                state_not: Nothing to release
          - type: tile
            entity: button.family_room_stereo_unmute_selected_artist
            name: Unmute this artist
            color: amber
            hide_state: true
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_muted_artist_to_release
                state_not: Nothing to release
          - type: tile
            entity: select.family_room_stereo_song_to_release
            name: Songs held back
            color: amber
            hide_state: true
            features:
              - type: select-options
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_song_to_release
                state_not: Nothing to release
          - type: tile
            entity: button.family_room_stereo_allow_selected_song
            name: Allow this song again
            color: amber
            hide_state: true
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_song_to_release
                state_not: Nothing to release

          - type: heading
            heading: Settings
            heading_style: subtitle
          - type: tile
            entity: number.family_room_stereo_skips_before_muting_an_artist
            name: Skips before muting
            color: amber
            features:
              - type: numeric-input
                style: buttons
            grid_options: {columns: full}
          - type: tile
            entity: button.family_room_stereo_unmute_all_artists
            name: Unmute all artists
            color: amber
            hide_state: true
            grid_options: {columns: full}
            visibility:
              - condition: state
                entity: select.family_room_stereo_muted_artist_to_release
                state_not: Nothing to release
          - type: tile
            entity: button.family_room_stereo_forget_everything_it_learned
            name: Forget all of it
            icon: mdi:delete-sweep
            color: amber
            hide_state: true
            grid_options: {columns: full}
            tap_action:
              action: perform-action
              perform_action: button.press
              target:
                entity_id: >-
                  button.family_room_stereo_forget_everything_it_learned
              confirmation:
                text: >-
                  Release every held-back song and unmute every artist?
                  This cannot be undone.
```

</details>

The release dropdowns and the unmute buttons hide themselves when there is
nothing to release, so a fresh install shows a shorter third section than
the one above until it has learned something. Degrees of separation hides
unless station style is Balanced, since nothing else uses it.

## Actions

`ma_curated_radio.run_batch` builds a batch immediately, seeded from
whatever is playing. Useful on a dashboard button or as a voice intent for
"play more like this".

```yaml
action: ma_curated_radio.run_batch
data:
  mode: replace   # or refill
```

`config_entry_id` is optional when only one player is configured.

`ma_curated_radio.unmute_artist` lets one muted artist back in immediately
and `ma_curated_radio.allow_track` releases one held-back song, either by
the name shown on the dashboard or by its stored key.
`ma_curated_radio.forget_feedback` wipes every remembered song and mute. On an install with more than one player it needs `config_entry_id`, because it cannot guess which is meant; the **Forget everything it learned** button is the same thing bound to one player, and takes no arguments.

`ma_curated_radio.search` looks a song up in Music Assistant and returns
the results without playing anything, which is what a dashboard search box
can use to offer songs to start a station from.

```yaml
action: ma_curated_radio.search
data:
  query: boys of summer
  artist: don henley   # optional; narrows the search to one artist
  limit: 20
response_variable: found
```

## Starting a station by voice

Nothing here needs configuring. Music Assistant implements Home Assistant's
Search and Play intent, so Assist can start a song, and a song started that
way is a manual pick like any other.

> Play Everybody Hurts on the Family Room Stereo

Measured end to end: the pick was detected in three seconds and eighteen
tracks were queued twenty-three seconds later, built around R.E.M. and
their neighbours. The search returned five versions of the song, two of
them live, and the filters took the album version.

This needs Assist, which means a Home Assistant Voice device, an Assist
satellite, or the Home Assistant app. It deliberately does not mean Alexa
or Google. Both route music requests only to their own partner services, so
neither will hand a song to Music Assistant however it is exposed, and
Amazon's smart-home API offers a media player nothing but transport
control. Exposing a player to Alexa still gets you "pause the family room
stereo", which is worth having; it just cannot start anything.

## Taking it with you

Two ways, and the first one is live: the station builds as you drive,
exactly as it does at home.

### The live way: your phone as a player

Music Assistant's mobile app carries a player of its own, and Android Auto
can drive it. Point this integration at that player and the car gets the
real thing, refills and all.

1. **Expose the phone's player to Home Assistant** in Music Assistant's
   player settings, so it appears as a `media_player` entity.
2. **Give it its own entry** of this integration, pointed at that entity.
   Each player keeps its own station, settings and skip memory, so the car
   and the living room never interfere with each other.
3. **Turn off Autoplay** on that player in Music Assistant. Autoplay fires
   when the queue reaches its last track, which a one-song pick does
   immediately, so Music Assistant would start its own radio before this
   integration ever sees the pick.
4. **Turn on Music Assistant's Remote Access** if you want this away from
   home, so the phone can still reach the server on mobile data. No VPN
   needed, and a VPN is worth avoiding here since it tends to upset Android
   Auto.
5. **Enable the app's local player** before connecting to the car, or Music
   Assistant does not appear in Android Auto at all.

**How to pick a song while driving.** Say "Hey Google, play [song] on Music
Assistant" and nothing happens: Gemini hands music requests only to
Google's partner apps, and the classic Google Assistant that did support
this is being retired. What works is the Music Assistant app's own search
button in Android Auto, with the car's voice input to dictate the song.
Android Auto blocks typing while driving but allows dictation, so this is
the sanctioned route. Pick the song, and the station builds behind it a few
seconds later.

Name a **song**, not an artist. A song is a pick and starts a station. An
artist queues that artist's catalogue, which looks like a bulk load, and
this integration deliberately stands aside for those.

### The offline way: a playlist

For somewhere with no connection at all, or a car app that only knows
playlists.

```yaml
action: ma_curated_radio.build_playlist
data:
  name: Curated Radio
  seed_artist: Taylor Swift   # optional; defaults to what is playing
  length: 60
  provider: tidal             # optional; a provider playlist holds only its own tracks
```

That writes a playlist on your music provider using the same similar-artist
pool, the same filters and the same skip memory. Open it in that provider's
own app and you get the selection this builds at home, in the car, without
subscribing to anything new.

It reseeds as it goes, so a 60-track playlist drifts the way an evening of
refills does rather than being one batch repeated. The playlist is
refreshed in place if it already exists, so the name stays stable for
anything pointing at it.

Two honest limits:

- **Nothing comes back.** Home Assistant cannot see what you skip in
  another app, so driving teaches this nothing. The playlist benefits from
  what it has already learned; it does not learn while you use it.
- **This is the one feature that cannot degrade gracefully.** Playlist
  management is only available through Music Assistant's client, with no
  equivalent on the Home Assistant service surface. Where that is
  unavailable the action raises a clear error rather than failing quietly.
  Everything else in this integration keeps working regardless.

Playback is untouched throughout. Nothing is enqueued, nothing is
reseeded, and the rolling repeat history is deliberately not written to, so
a long playlist build cannot starve the live queue.

## How far it is allowed to wander

Reseeding off whatever is playing is what makes an evening feel alive
rather than being one batch on repeat. Unbounded, it compounds. A real
24-track build went:

```
Taylor Swift → Maisie Peters → Lorde → Katy Perry → Ke$ha → Selena Gomez → Anitta
```

Every hop is defensible and the destination is not. Worse, the drift has a
direction: each step is toward something more mainstream, because
similarity plus popularity has gravity. Left alone, anything eventually
converges on the same few global pop stars regardless of where it started.

The fence is degrees of separation from the artist that began the session,
in the Six Degrees of Kevin Bacon sense. That artist is zero, their similar
artists are one, their similars are two. Past the limit an artist is only
eligible if a shorter path already put it inside. On the path above, a
limit of three stops at Katy Perry, which is still recognisably a station
that plays Taylor Swift.

The interesting part is the behaviour at the edge. When the current artist
sits at the limit, every newcomer would be one step too far, so the
eligible set collapses to exactly those artists similar to what is playing
that are *also* still within the limit of the origin. An intersection that
falls out of the rule rather than being imposed on top of it. If even that
is empty, it reseeds back toward the origin and sets off again in another
direction, which is what a station does.

A session starts on a manual pick and expires after six hours idle, so
tonight is never still anchored to yesterday morning.

## The music clock

Commercial radio does not shuffle a category, it runs a **clock**: a fixed
sequence of categories that every hour is built to, with the songs filled
in underneath. Three of its rules are worth copying and this does.

**The hour is Power-weighted, heavily.** A record is Power when it is one
of the ones its artist is actually known for, measured as its share of
that artist's biggest song. Balanced asks for twelve Power, five
Secondary, two Deep and one Gold across twenty slots, so everything
except the two Deeps is something you would recognise.

| Category | What it is | Share of its artist's biggest |
|---|---|---|
| Power | one of the records this act is known for | 50% or more |
| Secondary | a real hit, but not one of the big ones | 20% to 50% |
| Deep | album material | under 20% |
| Gold | a familiar record from **before** the station's era | Power share, older decade, same genre |

Those lines are measured, not chosen. Against 49 artists' real Last.fm
curves, second hits sit between 24% and 93% and filler sits between 1%
and 10%, so the gap is wide. A one-hit wonder collapses to a single Power
by itself, because the next thing it has is single figures. A giant keeps
its depth for the same reason: the Beatles' twentieth song is still 54%
of their first.

**Power opens every block.** Radio does this because ratings were credited
in quarter-hours, so the strongest record went right after :00, :15, :30
and :45. The habit outlived the reason, and an hour that opens strongly
and softens in the middle holds up.

**No two unfamiliar records are ever adjacent**, and this is enforced as a
rule rather than left to the pattern. A Deep or a Gold has a Power either
side of it. A pattern can only promise that while the pool can still
answer it, and the tail of a batch is exactly where it stops being able
to.

### Gold, the one slot that may break the era

**Gold is old, not obscure.** It is the throwback a real station reaches
for: a record everybody knows, from before the era this hour is holding
to, and it is the only slot permitted through the era fence. One per
batch at most, and the slot falls back to a Power when nothing qualifies,
so the worst case is a slightly more familiar hour.

Four conditions, each stopping a different wrong answer:

- **Older, never newer.** Only a decade strictly before the lane's
  earliest. A 2006 record on an 80s station is not a throwback, it is the
  drift this exists to prevent, and the slot must not become a side door
  for it.
- **The genre has to hold.** An old record in the wrong genre is just a
  wrong record. Gold breaks the era and nothing else.
- **The year has to come from Wikipedia**, not from album tags, because
  the tags give whichever compilation a track now sits on and that is the
  error a Gold slot would otherwise institutionalise.
- **The genres have to be known on both sides.** Elsewhere a missing tag
  gets the benefit of the doubt; here it does not. This admits a record
  the era rule would reject, so it clears a higher bar than one that
  merely plays.

Only a record already filed as Power is eligible, so familiarity needs no
separate test. Where several qualify, the most familiar wins, because the
slot wants the throwback everybody knows rather than the oldest thing in
the pool.

### The era check, at track level

A station holds to the decade it started in, and that is checked twice:
once on an **artist** joining the pool, and once on each **record** about
to play.

The second is the one that matters and it only became possible when
records started carrying their own release years. The artist check runs
on a single representative record and gives an artist the benefit of the
doubt when it cannot place them, so an act joins a 2010s station on an
unplaceable reading and then contributes something from 1986. Measured:
five hours of country widened from 1999-2014 to 1986-2016 without a
single rule firing.

Three ways a record survives the check:

- **Its year is unknown.** The same benefit of the doubt everything else
  here gives, and for the same reason: older and country material lose
  their years first and would be cut first.
- **Its decade is adjacent.** One decade of slack, because album tags and
  release years disagree at the edges.
- **It is the Gold**, which exists precisely to reach back past the fence
  once an hour.

Anything else is dropped rather than moved, because a record from the
wrong decade is wrong wherever the clock puts it. A batch may come out a
track or two short, and a short hour beats a wrong-era one. The count is
on the sensor as `off_era`.

Each station style has its own clock, because the formats want different
things. Artist radio is a showcase where depth is the point. Discovery
asks for as much depth as the pool can honestly supply.

**A clock is a ceiling, not a quota.** Because a record's category is
about the record and not about where it ranks in tonight's pool, asking
for a Deep in a pool of nothing but hits falls back to Secondary rather
than demoting a hit to fill the slot. This used to work the other way:
the pool was cut into terciles, so a third of every batch was Deep
whatever was in it, and a batch of genuine smashes had five of them filed
as album cuts by arithmetic. Simulated against the real curves, a
Balanced 80s batch now comes out 95% recognisable where terciles made it
67% by construction.

### A private music database

Optional, and off unless the **MusicDB address** option is set. It exists
for one household that keeps its own music database behind a small
read-only web service, and an ordinary install never sees it.

Where it is set, each batch asks it about every record in one request,
before Wikipedia. What it supplies:

- **A release year.** Where Wikipedia also has one, the earlier of the two
  wins. The errors worth fearing all run late, a reissue or a compilation
  dated decades after the record, and the earlier answer cancels them
  whichever source made one. A year set by hand is never second-guessed.
- **The record's US Hot 100 peak**, shown beside it in the batch listing.

Wikipedia is still asked, because its genres keep the lane. A year that
came from the database is marked `(MusicDB)` in the batch listing, and
the batch sensor carries `musicdb` (`off`, `ok` or `down`) and
`years_from_musicdb`.

It is never a reason for a station to stop. A database that does not
answer is left alone for the rest of that batch, which runs on Wikipedia
exactly as it would have without it, and the next batch tries again. Its
answers are kept with everything else known about a record and refreshed
monthly, so a correction in the database reaches the station by itself.

## Telling it a song is wrong

**Skipping a song does nothing.** Press next as often as you like: the song
is not remembered, its artist is not judged, and nothing is held against
either of them. Not being in the mood for a record is the ordinary reason
to skip it, and it is no reason to lose it.

Saying a song is actually wrong is a separate, deliberate act: the **Skip
and do not play again** button. It moves the player on like an ordinary
skip, and it also records the verdict.

Two consequences, deliberately different in weight:

- **The song goes away.** It is not queued again for a month by default.
  Being wrong about one song out of an artist's catalogue is cheap.
- **Three in a row mutes the artist.** Consecutive is the whole point.
  Three unlucky records spread across an evening mean nothing; three in a
  row means that artist is wrong for this room. A single track played
  through resets the run, and an ordinary skip neither confirms it nor
  resets it, because it says nothing either way.

Set **Skips in a row before muting an artist** to zero to switch artist
muting off entirely and keep only the per-song memory.

The artist you pick yourself is never muted, however many of their records
you turn down, because you asked for them.

This used to work the other way round. An ordinary skip was read as a
verdict, which meant a whole apparatus for telling a real judgement from
somebody hunting through the queue, and it still got it wrong in the
direction that costs you music. It was also the wrong premise: the reason
you skip a song is usually just that you want a different one right now.

What is remembered survives a restart, since feedback that evaporates is
not feedback. So does the station in progress: its origin, how far it has
travelled, and what has played recently.

## Reading a batch

Every batch reports its own shape, so a station can be judged before it
plays rather than at track ten. It appears on the debug log line and as
attributes on the **Last batch seed** sensor.

```
Queued 19 track(s) in replace mode, led by Jackson Browne, neighbours from
Jackson Browne, via Jackson Browne, Little River Band, Dan Fogelberg,
The Band, Van Morrison, Steve Winwood, Joe Walsh, Dave Mason;
median reach 580,807, weakest 106,212, tiers {'P': 7, 'D': 6, 'S': 6}
```

The `tracks` attribute lists what it queued, in order, as
`[tier] Artist - Title (year)`. It is what the dashboard's **In this
batch** card renders, and it is the quickest way to judge an hour without
waiting to hear it. Two things it is not: it is the batch **as built**, so
it does not shrink as songs play, and it knows nothing about anything
added by hand. Music Assistant's own panel is where the live queue lives.
The artist shown is the one whose slot the track filled rather than the
credits on the record, which is deliberate: it makes a batch that has
quietly become one act under three names obvious at a glance.

**The year** is when the record was made, and **the chart placing** where
one was found, both from Wikipedia. A line without a year is a record
nothing has told us about rather than a modern one, and a line without a
placing is a record Wikipedia does not give one for, which is **not** the
same as one that missed the charts: eleven of sixteen canonical records
have no placing on Wikipedia at all, "Heartbreak Hotel" among them. So
the placing is collected and shown, and nothing is ever rejected for
lacking one. See
[docs/chart-probe-2026-09-17.md](docs/chart-probe-2026-09-17.md). **Covers are deliberately left undated.** A cover shares its title
with the original, whose article wins the search, so reading its year
dates the cover to whenever somebody else first made the record: Wheatus'
"A Little Respect" came back as 1988 off Erasure's page. The infobox
performer is checked against who the provider credited, and a mismatch is
recorded as a miss rather than as a plausible wrong year. `year_span` gives the era the batch covers, as `1971-1989`, and
`years_known` says how many records that span was drawn from. Read the
two together: a tight span over three known years says very little.
`records_known` is how many records anything is known about at all, which
climbs as you listen and survives a restart.

The span is the one number that says whether the era rule is holding. A
batch reading 1971-1989 is a station; the same batch reading 1951-2016 is
the drift this was built to stop.

**Led by** is the artist the batch is built around, and **neighbours from**
is where its similar artists were drawn. They are normally the same artist:
the one picked, or on a refill the one chosen from the batch before. They
differ when a pick credits two artists and one of them is only a footnote
beside the other, where the station is led by the bigger name and the
neighbours still come from the pair. On the sensor, the state is the lead
and the `neighbours_from` attribute is the other.

**Median reach** is the useful one. Each track scores its artist's audience
decayed by how far down that artist's own ordering it sits, and the median
of those is an absolute number, so batches compare with each other. As a
rough guide, from observed stations:

| Median reach | What it means |
|---|---|
| under 400,000 | a pool of mid-sized or cult artists; reduce tracks per artist or it finds genuinely obscure material fast. Observed: a Pantera station at 211,000 reached Nailbomb and Exhorder and was called too deep at three tracks an artist. |
| 400,000 to 800,000 | comfortable; three tracks an artist reaches interesting places without leaving the map. Observed: Jackson Browne at 581,000. |
| over 800,000 | a pool of giants; a third or fourth track is still a hit, so depth is nearly free. Observed: Fleetwood Mac at 900,000 and Metallica at 1,900,000. |

These bands are wrong for country, and probably for classical. Last.fm's
audience barely listens to current country, so a modern country station
built entirely of radio hits (Tennessee Orange, I Hope, 'Til You Can't,
Fast Car) was observed reading 135,000 to 154,000, where the table above
would call it deep. In those genres the numbers still compare one batch
with the next, so a sudden fall means something; they just do not say how
well you will know the songs.

**Weakest** is the lowest-scoring track that made it in, which is the one
most likely to be the dud.

**Tiers** is the split the hour was programmed to. Even thirds mean the
rotation had enough of each to work with; a lopsided split means the pool
could not supply one of them and the pattern gave way, which is by design.

## Reporting a problem

Most problems here are about *what got played* rather than about an
error, so there is usually nothing to paste from a crash. The debug log
line for a batch carries almost everything needed instead: the artists it
drew from, how well known they are, and what it decided the track change
meant.

Turn debug logging on from **Settings → Devices & Services → Music
Assistant Curated Radio → ⋮ → Enable debug logging**, reproduce, then
download the log from the same menu. The setting is deliberately not kept
across a restart, since Home Assistant treats it as a debugging session
rather than a preference.

Search the log for `ma_curated_radio` and include the whole run, not only
the last line:

```
Manual pick: tidal--xxxx://track/123456
Antonio Vivaldi & The Czech Philharmonic is a collaboration (6 listeners
against 2028979 for Antonio Vivaldi alone); asking Last.fm about Antonio Vivaldi
Queue session anchored to Antonio Vivaldi
Too small for this pool, dropped: Christine McVie (78,730)
Batch follows Antonio Vivaldi; primed Antonio Vivaldi
Queued 19 track(s) in replace mode, led by Antonio Vivaldi, neighbours from
Antonio Vivaldi, via ...;
median reach 1,048,914, weakest 186,916, tiers {'P': 7, 'D': 6, 'S': 6}
```

Two things that are easy to get wrong and cost a round trip:

- **Give the version from the Version sensor, not from HACS.** An update
  only takes effect after a restart, so the two disagree exactly when it
  matters.
- **Give the settings for the station style that was selected**, since
  the three that shape a batch are held per style and the dashboard shows
  whichever is current.

Worth knowing before reporting a batch that felt too obscure: how deep a
batch reaches safely is a property of the pool rather than of the
settings, and the reported reach tells the two apart. See
[Reading a batch](#reading-a-batch).

## Notes and limitations

- **The seed artist leads each batch.** That is the intent rather than an
  accident: picking a song should get you a station built around it. Set
  station style to Discovery if you want it evened out.
- **Rapid Previous-Previous can read as a manual pick.** Rare, and the
  result is still on-genre.
- **Similar-artist results occasionally include collaboration credits**
  ("Artist A, Artist B" as its own Last.fm artist). Names containing a comma
  or ` & ` are filtered out, which catches most of them.
- **Never enqueue an artist by URI** if you build something similar
  yourself. `media_type: artist` plays the entire catalogue in album order.
  This integration searches `media_type: track` filtered by artist instead,
  which returns the provider's relevance ranking.
- **Music Assistant's `get_artist_tracks` is not a top-tracks call**, whatever
  the name suggests. It returns an artist's catalogue, so selecting from the
  front of it gives album tracks and commentary rather than hits. This uses
  relevance-ranked search instead, which is the only source it has.
- **Search matches loosely**, so asking for Madonna can return "Madonna Madonna"
  by someone else entirely. Results are checked against the credited artists.
- **Refill only knows what is literally queued when the Music Assistant
  client exposes queue contents.** The service surface reports a queue
  length, not its contents. Where the client is reachable, already-queued
  tracks are excluded too; where it is not, the repeat-memory window does
  the work on its own.
- **Only Tidal has been tested.** `explicit` is an optional field that
  providers populate inconsistently, and the provider filter assumes URI
  schemes. On another provider the explicit filter may be more or less
  reliable than it is here. Neither is load-bearing: each degrades to doing
  nothing rather than doing something wrong.
- **Playlist building reaches into Music Assistant's internals**, because
  playlist management has no equivalent on the Home Assistant action
  surface. It is the one feature that could break when the Music Assistant
  integration refactors, and the one that raises an error rather than
  degrading quietly.
- **Last.fm's audience is not evenly spread across genres**, and two
  features lean on it. Country is undercounted by roughly ten times: Hank
  Williams Jr's "Family Tradition" has fewer listeners than an obscure 1973
  duo's best track. That is why the artist floor is measured against the
  pool's own median rather than an absolute number, and why the tiering is
  relative to the batch in front of it. Both work within a genre; neither
  can compare across one.
- **Reach measures how well known the artist is, not the song.** A Haydn
  string quartet scores highly because Haydn is famous, and a country
  station scores low while playing songs you know by heart. It is a good
  guide to how deep a batch can safely reach and a poor guide to how
  familiar it will feel.
- **How deep a batch can reach depends on the pool, not on taste.** Four
  tracks an artist costs nothing on a pool of giants, where a third track
  is still Walk of Life or Magic Man, and goes well past comfortable on a
  pool of mid-sized artists. The reach reported with each batch is there to
  tell the two apart before it plays: roughly, above 800,000 depth is free
  and below 400,000 it bites.
- **A station drifts in loudness as well as in genre.** The degree fence
  guards how far a session travels from the artist that started it, and
  nothing guarded how well known its artists stayed. A refill reseeds
  from the stronger half of the batch that just played, nearest the
  origin first, rather than from whatever is in the ear at that moment,
  and that artist leads the refill as well. A big artist's
  neighbours are mostly smaller than it and reseeding off the current
  track steps down more often than up. Nothing about it is audible in a
  single batch, which all read as good hours; it accumulates, and by the
  time it is noticeable you are three hours and two reseeds from the
  cause. An observed evening, before this changed:

  ```
  pick    Carly Simon    median reach 994,825   weakest 187,662
  refill  Carole King    median reach 759,282   weakest 145,944
  refill  Janis Ian      median reach 337,793   weakest  82,924
  ```

  The same lane throughout, and the degree fence behaving exactly as
  designed. Both the typical track and the worst one fell by half across
  two and a half hours.
- **Some live recordings carry no marker at all.** The filters read the
  title, the version and the album, and a Hall of Fame induction recording
  of "Master Of Puppets" announces itself in none of them. Only the running
  time gives it away, and not reliably enough to filter on.
- **Skip memory cannot tell two versions of a song apart.** It matches on
  the normalised title, which is what stops a remaster and a radio edit
  both landing in one batch, so skipping a live recording also suppresses
  the studio one. Release it from the dashboard if that happens.
- **There is no era filtering, and it is not an oversight.** Mixing an
  artist's 2006 material with their 2022 material is a real weakness, and
  the data to fix it is not there. Track search returns no year at all.
  Fetching the album gets one, but it is the release year of *that
  edition*: Den Harrow's "The Legend" reports 2008 for songs recorded
  between 1984 and 1987, and a re-recorded single carries the year of the
  re-recording. Current music usually sits on its original album so the
  year is right; older music mostly arrives via compilations and remasters
  so the year is wrong, and wrong in one direction. **Old songs look new.**
  An era filter built on this would misjudge precisely the catalogue you
  were trying to reach. Music Assistant's metadata has a single
  `release_date` and no concept of an original release, so a correct
  version needs an outside source such as MusicBrainz.

## Relationship to the blueprint version

This started life as a Home Assistant script plus automation, then as a pair
of blueprints. The integration exists because the YAML version had to fight Home Assistant's
template engine: Music Assistant's service responses carry `Enum` fields
nested inside their dicts, and Home Assistant's Jinja renderer silently
stringifies the entire result of a templated `variables:` expression when
the object graph contains one anywhere, even many levels deep. No error, no
warning, and every subsequent lookup on the result returns nothing.

The blueprint works around it by never storing an intermediate Music
Assistant dict as a script variable, drilling from the response straight to
plain string leaves in a single expression. Python has no such problem: a
service call from an integration returns the real objects.

## License

MIT. See [LICENSE](LICENSE).
