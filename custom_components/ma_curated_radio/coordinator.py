"""Detection: decide when a batch is warranted.

Watches the player's ``media_content_id``. If the newly playing track is
not the one the queue predicted, somebody jumped playback by hand and the
stale tail should be replaced. If it is the predicted track and the queue
has nearly run out, top it up. Otherwise do nothing.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    MODE_REFILL,
    MODE_REPLACE,
    RESTART_TOLERANCE_SECONDS,
    SKIP_GRACE_SECONDS,
)
from .decide import (
    Decision,
    PlaybackSnapshot,
    QueueFacts,
    decide,
    is_transitional,
    track_restarted,
    track_started,
)
from .engine import CuratedRadioEngine
from .feedback import SkipMemory
from .filters import base_title
from .ma import async_get_queue, async_next_track
from .settings import Settings

_LOGGER = logging.getLogger(__name__)


def _elapsed(state: State | None) -> float:
    """How far into the track the player has got, in seconds.

    ``media_position`` only updates on seek and track change, so the real
    elapsed time is that value plus however long it has been reporting it.
    A song playing normally therefore reports the same position the whole
    way through, which is why a restart cannot be spotted from the
    position alone.

    Only while playing. A paused player does not advance, and its stored
    position does not move either, so adding wall time read a ten-minute
    pause as ten minutes of playback. On resume the real position was ten
    minutes less, which is exactly what a song starting again looks like,
    and every resume read the queue as a possible re-pick. Cell 24 of
    docs/pick-seam-review-2026-09-29.md, and the first half of cell 21.
    """
    if state is None:
        return 0.0
    attrs = state.attributes
    elapsed = float(attrs.get("media_position") or 0)
    updated_at = attrs.get("media_position_updated_at")
    if isinstance(updated_at, datetime) and state.state == "playing":
        elapsed += max(0.0, (dt_util.utcnow() - updated_at).total_seconds())
    return elapsed


def _snapshot(
    state: State | None, credits: list[str] | None = None
) -> PlaybackSnapshot | None:
    """Capture what was playing, and how far into it we got."""
    if state is None or state.state != "playing":
        return None
    attrs = state.attributes
    duration = float(attrs.get("media_duration") or 0)
    elapsed = _elapsed(state)
    return PlaybackSnapshot(
        uri=str(attrs.get("media_content_id") or ""),
        title=str(attrs.get("media_title") or ""),
        artist=str(attrs.get("media_artist") or ""),
        credits=list(credits or ()),
        duration=duration,
        elapsed=min(elapsed, duration) if duration else elapsed,
    )


class CuratedRadioDetector:
    """Turns track changes on one player into engine runs."""

    def __init__(
        self,
        hass: HomeAssistant,
        settings: Settings,
        engine: CuratedRadioEngine,
        skips: SkipMemory,
    ) -> None:
        """Start with no expectation, so the first track change bootstraps."""
        self._hass = hass
        self._settings = settings
        self._engine = engine
        self._skips = skips
        self._expected_next = ""
        # The queue slot id of that track, which survives the URI changing
        # when it starts; see decide.is_expected.
        self._expected_next_id = ""
        self._last_manual_pick: datetime | None = None
        self._queue_items: int | None = None
        self._task: asyncio.Task[None] | None = None
        self._priming: asyncio.Task[None] | None = None
        # Whether a priming read has reached a queue. Until one has, every
        # update from a player that has a queue tries again.
        self._primed = False
        # Every shielded run in flight, not just the newest. A single
        # slot looked sufficient because runs are meant to be one at a
        # time, but a pick arriving while a refill is still enqueuing
        # overwrote the reference to the refill, and unloading could then
        # only cancel the one it happened to be holding. The other went
        # on writing its station over the new engine's, which is the one
        # thing holding a reference was supposed to prevent.
        self._runs: set[asyncio.Task[Any]] = set()
        # The track last heard playing. Track changes are judged against
        # this rather than against the update before, because some players
        # change the track and start playing it in two separate updates.
        self._playing_track: str | None = None
        # Who the song now playing is credited to, as the provider lists
        # them, read from the queue rather than from the joined string
        # Home Assistant shows.
        self._playing_credits: list[str] = []

    def apply_settings(self, settings: Settings) -> None:
        """Adopt changed settings without rebuilding the detector."""
        self._settings = settings

    @property
    def expected_next(self) -> str:
        """URI the queue is expected to play after the current track."""
        return self._expected_next

    @property
    def last_manual_pick(self) -> datetime | None:
        """When somebody last jumped playback by hand.

        Home Assistant only marks a state change as user-driven when it
        originated inside Home Assistant, so a pick made in the Music
        Assistant or provider app carries no user context and looks exactly
        like an automation. This detection does not depend on that: the
        queue predicted one track and a different one started, whoever
        caused it and from wherever.
        """
        return self._last_manual_pick

    def restore_last_manual_pick(self, when: datetime) -> None:
        """Seed the timestamp from a restored sensor state after a restart."""
        if self._last_manual_pick is None:
            self._last_manual_pick = when

    def async_start(self) -> CALLBACK_TYPE:
        """Begin watching the player. Returns the unsubscribe callback."""
        # Whatever the player holds now, paused or not, is not a change.
        # Otherwise resuming after a restart would read as a pick.
        if (current := self._hass.states.get(self._settings.player)) is not None:
            self._playing_track = current.attributes.get("media_content_id")
        unsub = async_track_state_change_event(
            self._hass, [self._settings.player], self._handle_state_event
        )
        self._priming = self._hass.async_create_task(self._async_prime())

        @callback
        def _stop() -> None:
            unsub()
            for task in (self._task, self._priming, *self._runs):
                if task is not None and not task.done():
                    task.cancel()

        return _stop

    async def _async_prime(self) -> None:
        """Read the queue once at startup, so the first pick is a pick.

        Nothing can be a manual pick until there is an expectation to
        break, and the expectation used to start empty after every restart.
        The station itself survives a restart, so the first song picked
        afterwards was read as an ordinary refill and continued the station
        that was already there: pick Metallica in the morning and the queue
        fills with last night's neighbours. The queue survives too, so its
        next track is a sound expectation to start from.
        """
        try:
            queue = await async_get_queue(self._hass, self._settings.player)
        except Exception:  # noqa: BLE001 - priming is best effort
            _LOGGER.debug("Could not read the queue at startup", exc_info=True)
            return
        if queue is None:
            # Not readable yet; the next update from the player tries again.
            return
        self._primed = True
        if self._expected_next:
            # A track change beat us to it and already knows better than
            # this reading does.
            return
        if self._playing_track is None:
            # The player had no state to read at startup. Without this the
            # song already playing looks like a change away from nothing,
            # and a pick that never happened replaces the queue.
            self._playing_track = queue.current_uri
        self._expected_next = queue.next_uri
        self._expected_next_id = queue.next_item_id
        self._queue_items = queue.items

    @callback
    def _handle_state_event(self, event: Event[EventStateChangedData]) -> None:
        """Queue up a decision when the queue is worth reading.

        Two reasons to read it: a different track started, or the one
        already playing began again. The second is how somebody re-picking
        the song that is playing shows up, and it used to be discarded
        here, so that pick never reached a decision at all.
        """
        new_state = event.data["new_state"]
        old_state = event.data["old_state"]
        if new_state is None:
            return
        came_back = old_state is None or old_state.state == STATE_UNAVAILABLE
        if came_back:
            # Whatever was read before it went away may be stale.
            self._primed = False
        if (
            new_state.state != STATE_UNAVAILABLE
            and not self._expected_next
            and (self._priming is None or self._priming.done())
            and (
                came_back
                or (not self._primed and new_state.attributes.get("active_queue"))
            )
        ):
            # The startup reading never reached the queue: Music Assistant
            # will not read the queue of a player that is unavailable. A
            # phone is offline at almost every Home Assistant restart, so
            # without this the first song asked for in the car met an empty
            # expectation, could not count as a pick, and built nothing.
            # Observed 15 December: "Jingle Bells" by voice from the car.
            # Reading only at the moment it came back was not enough: on
            # 16 December the phone reported itself 37 ms before it had
            # attached to its queue, that one read was refused, and "Bang!"
            # by voice built nothing. So keep trying on each update from a
            # player that has a queue until one read gets through.
            self._priming = self._hass.async_create_task(self._async_prime())
        new_track = new_state.attributes.get("media_content_id")
        changed = track_started(new_state.state, new_track, self._playing_track)
        if not changed and not track_restarted(
            new_state.state,
            new_track,
            self._playing_track,
            elapsed=_elapsed(new_state),
            previous_elapsed=_elapsed(old_state),
            tolerance=RESTART_TOLERANCE_SECONDS,
        ):
            # Not a new track, and the one playing did not begin again, so
            # there is nothing to read the queue for.
            return
        self._playing_track = new_track
        if not self._settings.enabled:
            # Switched off. Still worth following the queue so that turning
            # it back on does not read the next track as a manual pick.
            self._expected_next = ""
            self._expected_next_id = ""
            return

        # Nothing ended when a song merely started again, so there is no
        # outgoing track to judge. Passing one would let a backward seek
        # record the song somebody had just gone back to as a skip.
        outgoing = _snapshot(old_state, self._playing_credits) if changed else None

        # Restart semantics: a rapid skip supersedes the decision in flight
        # rather than stacking a second one behind it.
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = self._hass.async_create_task(
            self._async_decide(outgoing, track_changed=changed)
        )

    async def _async_decide(
        self, outgoing: PlaybackSnapshot | None, *, track_changed: bool = True
    ) -> None:
        """Read the queue, act on the decision, record the new expectation."""
        try:
            queue = await async_get_queue(self._hass, self._settings.player)
            if queue is None:
                return
            facts = QueueFacts(
                current_uri=queue.current_uri,
                next_uri=queue.next_uri,
                items=queue.items,
                remaining=queue.remaining,
                current_item_id=queue.current_item_id,
            )
            if is_transitional(facts):
                # Between tracks. Ignored outright, expectation included, so
                # the real track arriving next is judged against what was
                # expected before the blank rather than against the blank.
                return

            # A batch of ours still being written owns the queue. It
            # genuinely has been replaced down to a single track at that
            # moment, by us, which is exactly what the replaced-to-one
            # rule is looking for, so a reading taken mid-write must not
            # start another station. It used to be folded into the
            # cooldown and discarded outright, which also discarded a
            # real pick made during the build; ``decide`` now tells the
            # two apart, so that the engine's superseding rule gets to
            # hear about the newer pick.
            cooling = self._in_cooldown()
            building = bool(self._runs)
            verdict = decide(
                facts,
                expected_uri=self._expected_next,
                expected_item_id=self._expected_next_id,
                current_is_ours=self._engine.was_queued(queue.current_uri),
                next_is_ours=self._engine.was_queued(queue.next_uri),
                previous_items=self._queue_items,
                bulk_threshold=self._settings.bulk_tracks,
                refill_threshold=self._settings.refill_threshold,
                in_cooldown=cooling,
                building=building,
                track_changed=track_changed,
            )

            if verdict is Decision.PICKED:
                # Someone jumped playback. Let the player settle before
                # rewriting the queue underneath it.
                _LOGGER.debug("Manual pick: %s", queue.current_uri)
                self._last_manual_pick = dt_util.utcnow()
                await asyncio.sleep(self._settings.settle_seconds)
                await self._async_run(MODE_REPLACE)
            elif verdict is Decision.REFILL:
                # Normal progression, so the outgoing track either ran out
                # or was skipped. A manual pick is deliberately not counted
                # as a skip: jumping somewhere else is a choice about where
                # to go, not a verdict on what was playing.
                await self._async_record_feedback(outgoing)
                await self._async_run(
                    MODE_REFILL,
                    continuing=self._engine.was_queued(queue.current_uri),
                )
            elif not cooling and not building:
                # Nothing to do about the queue, but the track that just
                # ended was still either played through or skipped.
                await self._async_record_feedback(outgoing)

            # The engine may have rewritten the queue, so re-read rather
            # than trusting the snapshot taken above.
            post = await async_get_queue(self._hass, self._settings.player)
            self._expected_next = post.next_uri if post else ""
            self._expected_next_id = post.next_item_id if post else ""
            self._queue_items = post.items if post else queue.items
            self._playing_credits = post.artists if post else queue.artists
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the listener has to survive anything
            _LOGGER.exception("Curated radio batch failed while handling a track change")

    async def _async_run(self, mode: str, *, continuing: bool = True) -> None:
        """Run a batch that a later track change cannot interrupt.

        Every track change cancels the decision in flight, which is right
        while that decision is still waiting for the player to settle and
        wrong once it is writing to the queue. Cancelled mid-enqueue, a
        batch was left half in the queue with none of its bookkeeping done:
        no repeat protection for the tracks that landed, and a reseed next
        time from the batch before. Shielded, the write finishes even
        though this decision has been abandoned.

        Every run is held rather than left anonymous, so that unloading
        the entry still stops it. A shielded task nothing holds a
        reference to outlives a reload, and the old engine then writes
        its station over the one the new engine has already loaded.

        All of them, not the newest: two can overlap when a pick arrives
        while a refill is still enqueuing, and keeping one slot meant the
        first was quietly forgotten by the second.
        """
        run = self._hass.async_create_task(
            self._engine.async_run(mode, continuing=continuing)
        )
        self._runs.add(run)
        run.add_done_callback(self._runs.discard)
        await asyncio.shield(run)

    async def _async_record_feedback(self, outgoing: PlaybackSnapshot | None) -> None:
        """Note that a track played all the way through.

        **Pressing next is no longer a verdict on anything.** It used to
        be: a skip suppressed the song for a month and counted toward
        muting its artist, with a whole apparatus for telling a real
        verdict from somebody hunting through the queue. The apparatus
        worked and the premise was wrong. Not being in the mood for a song
        is the ordinary reason to skip it, and it is not a reason to lose
        it for a month. Saying so is now a deliberate press of its own
        button.

        What is left is the other half, which still matters: a song that
        played to the end resets the run of consecutive rejections, so
        three of them have to be genuinely consecutive to mute an artist.
        A skip neither confirms nor resets that run. It says nothing, so
        it does nothing.
        """
        if outgoing is None or outgoing.was_skipped(SKIP_GRACE_SECONDS):
            return
        await self._skips.async_record_played()

    @property
    def playing(self) -> PlaybackSnapshot | None:
        """What is on the player right now, or None if nothing is.

        Built from the player's state and the credits read off the queue,
        which is the same pair a track change is judged on, so the button
        and the listener see one song rather than two views of it.
        """
        return _snapshot(
            self._hass.states.get(self._settings.player), self._playing_credits
        )

    async def async_reject_playing(self) -> str | None:
        """Hold off whatever is playing, and move on from it.

        The deliberate version of what pressing next used to do by
        implication. Returns an artist name if this was the press that
        muted one.

        Recorded before the player is moved on rather than after, because
        the track has to still be the one being judged when it is read.
        """
        playing = self.playing
        if playing is None:
            return None
        _LOGGER.debug(
            "Holding off %s by %s at %.0fs of %.0fs",
            playing.title,
            playing.artist,
            playing.elapsed,
            playing.duration,
        )
        muted = await self._skips.async_record_skip(
            base_title(playing.title),
            playing.credited,
            label=" by ".join(p for p in (playing.title, playing.artist) if p),
        )
        if muted:
            _LOGGER.info(
                "%s will not be suggested for a while: %s rejections in a row",
                muted,
                self._settings.artist_strike_limit,
            )
        await async_next_track(self._hass, self._settings.player)
        return muted

    def _in_cooldown(self) -> bool:
        """True while a separate queue-rewriting routine is still settling.

        A scheduled automation that rebuilds the whole queue would otherwise
        look exactly like a manual pick, and its huge queue would never
        need a refill.
        """
        entity_id = self._settings.cooldown_entity
        if not entity_id:
            return False
        state = self._hass.states.get(entity_id)
        if state is None:
            return False
        last_triggered = state.attributes.get("last_triggered")
        if not isinstance(last_triggered, datetime):
            return False
        elapsed = (dt_util.utcnow() - last_triggered).total_seconds()
        return elapsed < self._settings.cooldown_seconds
