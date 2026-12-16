"""Config and options flows.

Replaces the five ``input_text`` helpers, the ``secrets.yaml`` Last.fm URL
and the hand-written ``rest_command`` the YAML version needed.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_ARTIST_MUTE_DAYS,
    CONF_ARTIST_STRIKE_LIMIT,
    CONF_BULK_TRACKS,
    CONF_COOLDOWN_ENTITY,
    CONF_COOLDOWN_SECONDS,
    CONF_DEGREES,
    CONF_EXPLICIT,
    CONF_FAMILIARITY,
    CONF_FILTER_HOLIDAY,
    CONF_FILTER_LIVE,
    CONF_FILTER_REMIX,
    CONF_HISTORY_MINUTES,
    CONF_LASTFM_API_KEY,
    CONF_MA_CONFIG_ENTRY_ID,
    CONF_MAX_CONSECUTIVE,
    CONF_MIN_DURATION,
    CONF_MUSICDB_URL,
    CONF_PLAYER,
    CONF_PROVIDER_FILTER,
    CONF_REFILL_THRESHOLD,
    CONF_SEED_LEAN,
    CONF_SETTLE_SECONDS,
    CONF_TRACK_SUPPRESS_DAYS,
    DEFAULT_ARTIST_MUTE_DAYS,
    DEFAULT_ARTIST_STRIKE_LIMIT,
    DEFAULT_BULK_TRACKS,
    DEFAULT_COOLDOWN_SECONDS,
    DEFAULT_DEGREES,
    DEFAULT_EXPLICIT,
    DEFAULT_FAMILIARITY,
    DEFAULT_FILTER_HOLIDAY,
    DEFAULT_FILTER_LIVE,
    DEFAULT_FILTER_REMIX,
    DEFAULT_HISTORY_MINUTES,
    DEFAULT_MAX_CONSECUTIVE,
    DEFAULT_MIN_DURATION,
    DEFAULT_MUSICDB_URL,
    DEFAULT_PROVIDER_FILTER,
    DEFAULT_REFILL_THRESHOLD,
    DEFAULT_SEED_LEAN,
    DEFAULT_SETTLE_SECONDS,
    DEFAULT_TRACK_SUPPRESS_DAYS,
    DOMAIN,
    EXPLICIT_MODES,
    FAMILIARITIES,
    LASTFM_SIGNUP_URL,
    MA_DOMAIN,
    SEED_LEANS,
)
from .entry_data import merge_options
from .lastfm import async_validate_api_key
from .settings import seed_lean

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PLAYER): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="media_player", integration=MA_DOMAIN)
        ),
        vol.Required(CONF_LASTFM_API_KEY): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
    }
)


def _number(minimum: int, maximum: int) -> selector.NumberSelector:
    """A plain integer box."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum, max=maximum, step=1, mode=selector.NumberSelectorMode.BOX
        )
    )


def _options_schema(current: dict[str, Any]) -> vol.Schema:
    """Build the tuning schema, pre-filled with what is configured now."""

    def value(key: str, default: Any) -> Any:
        return current.get(key, default)

    # Similar artists and Tracks per artist are deliberately absent: they
    # are held per station style and set from their own entities, and a
    # single field here wrote one value across every style at once, which
    # is the opposite of what per-style settings are for.
    return vol.Schema(
        {
            vol.Required(
                # Normalised, because the selector below rejects anything
                # not in its own option list. Seeded with a retired style
                # name, the form failed validation on a field nobody had
                # touched: opening Configure and pressing Submit was an
                # error the user could not act on.
                CONF_SEED_LEAN,
                default=seed_lean(value(CONF_SEED_LEAN, DEFAULT_SEED_LEAN)),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=SEED_LEANS,
                    translation_key="seed_lean",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_EXPLICIT,
                default=value(CONF_EXPLICIT, DEFAULT_EXPLICIT),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=EXPLICIT_MODES,
                    translation_key="explicit",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_FAMILIARITY,
                default=value(CONF_FAMILIARITY, DEFAULT_FAMILIARITY),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=FAMILIARITIES,
                    translation_key="familiarity",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_DEGREES,
                default=value(CONF_DEGREES, DEFAULT_DEGREES),
            ): _number(0, 6),
            vol.Required(
                CONF_MIN_DURATION,
                default=value(CONF_MIN_DURATION, DEFAULT_MIN_DURATION),
            ): _number(0, 600),
            vol.Required(
                CONF_MAX_CONSECUTIVE,
                default=value(CONF_MAX_CONSECUTIVE, DEFAULT_MAX_CONSECUTIVE),
            ): _number(1, 5),
            vol.Required(
                CONF_TRACK_SUPPRESS_DAYS,
                default=value(CONF_TRACK_SUPPRESS_DAYS, DEFAULT_TRACK_SUPPRESS_DAYS),
            ): _number(0, 365),
            vol.Required(
                CONF_ARTIST_STRIKE_LIMIT,
                default=value(CONF_ARTIST_STRIKE_LIMIT, DEFAULT_ARTIST_STRIKE_LIMIT),
            ): _number(0, 10),
            vol.Required(
                CONF_ARTIST_MUTE_DAYS,
                default=value(CONF_ARTIST_MUTE_DAYS, DEFAULT_ARTIST_MUTE_DAYS),
            ): _number(0, 365),
            vol.Required(
                CONF_REFILL_THRESHOLD,
                default=value(CONF_REFILL_THRESHOLD, DEFAULT_REFILL_THRESHOLD),
            ): _number(0, 10),
            vol.Required(
                CONF_BULK_TRACKS,
                default=value(CONF_BULK_TRACKS, DEFAULT_BULK_TRACKS),
            ): _number(0, 100),
            vol.Required(
                CONF_HISTORY_MINUTES,
                default=value(CONF_HISTORY_MINUTES, DEFAULT_HISTORY_MINUTES),
            ): _number(0, 1440),
            vol.Required(
                CONF_SETTLE_SECONDS,
                default=value(CONF_SETTLE_SECONDS, DEFAULT_SETTLE_SECONDS),
            ): _number(0, 30),
            vol.Optional(
                CONF_COOLDOWN_ENTITY,
                description={"suggested_value": value(CONF_COOLDOWN_ENTITY, None)},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["script", "automation"])
            ),
            vol.Required(
                CONF_COOLDOWN_SECONDS,
                default=value(CONF_COOLDOWN_SECONDS, DEFAULT_COOLDOWN_SECONDS),
            ): _number(0, 3600),
            vol.Optional(
                CONF_PROVIDER_FILTER,
                description={
                    "suggested_value": value(
                        CONF_PROVIDER_FILTER, DEFAULT_PROVIDER_FILTER
                    )
                },
            ): selector.TextSelector(),
            vol.Required(
                CONF_FILTER_LIVE,
                default=value(CONF_FILTER_LIVE, DEFAULT_FILTER_LIVE),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_FILTER_REMIX,
                default=value(CONF_FILTER_REMIX, DEFAULT_FILTER_REMIX),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_FILTER_HOLIDAY,
                default=value(CONF_FILTER_HOLIDAY, DEFAULT_FILTER_HOLIDAY),
            ): selector.BooleanSelector(),
            # Last and optional: a private service almost nobody has, so it
            # sits below everything an ordinary install tunes.
            vol.Optional(
                CONF_MUSICDB_URL,
                description={
                    "suggested_value": value(CONF_MUSICDB_URL, DEFAULT_MUSICDB_URL)
                },
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
        }
    )


def _coerce_ints(data: dict[str, Any]) -> dict[str, Any]:
    """Number selectors hand back floats; the settings want whole numbers."""
    integer_keys = (
        CONF_REFILL_THRESHOLD,
        CONF_BULK_TRACKS,
        CONF_HISTORY_MINUTES,
        CONF_SETTLE_SECONDS,
        CONF_COOLDOWN_SECONDS,
        CONF_DEGREES,
        CONF_MAX_CONSECUTIVE,
        CONF_MIN_DURATION,
        CONF_TRACK_SUPPRESS_DAYS,
        CONF_ARTIST_STRIKE_LIMIT,
        CONF_ARTIST_MUTE_DAYS,
    )
    return {
        key: int(val) if key in integer_keys else val for key, val in data.items()
    }


class MaCuratedRadioConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one player."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect the player, the Music Assistant instance and the API key."""
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_PLAYER])
            self._abort_if_unique_id_configured()

            ma_entry_id = self._music_assistant_entry_id(user_input[CONF_PLAYER])
            session = async_get_clientsession(self.hass)

            accepted = await async_validate_api_key(
                session, user_input[CONF_LASTFM_API_KEY]
            )
            if ma_entry_id is None:
                errors[CONF_PLAYER] = "not_music_assistant"
            elif accepted is None:
                # Last.fm could not be reached at all, which is not the
                # same as a key it refused. Reported as a bad key, this
                # sent people off to generate a second key that failed
                # in exactly the same way.
                errors["base"] = "cannot_connect"
            elif not accepted:
                errors[CONF_LASTFM_API_KEY] = "invalid_api_key"
            else:
                player = self.hass.states.get(user_input[CONF_PLAYER])
                title = (
                    player.attributes.get("friendly_name")
                    if player is not None
                    else None
                ) or user_input[CONF_PLAYER]
                return self.async_create_entry(
                    title=title,
                    data={**user_input, CONF_MA_CONFIG_ENTRY_ID: ma_entry_id},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, user_input or {}
            ),
            errors=errors,
            description_placeholders={"lastfm_url": LASTFM_SIGNUP_URL},
        )

    def _music_assistant_entry_id(self, player: str) -> str | None:
        """Find the Music Assistant config entry that owns this player.

        Asking the user to pick the instance separately needed a
        ``config_entry`` selector, which the frontend cannot render inside a
        config flow: it takes the whole form down with it, leaving a dialog
        with nothing but a Submit button. The entity registry already knows
        the answer, and deriving it also makes a player/instance mismatch
        impossible.
        """
        registry = er.async_get(self.hass)
        entry = registry.async_get(player)
        if entry is None or entry.config_entry_id is None:
            return None
        owner = self.hass.config_entries.async_get_entry(entry.config_entry_id)
        if owner is None or owner.domain != MA_DOMAIN:
            return None
        return owner.entry_id

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> MaCuratedRadioOptionsFlow:
        """Return the options flow."""
        return MaCuratedRadioOptionsFlow()


class MaCuratedRadioOptionsFlow(OptionsFlow):
    """Tune batch sizes, filters and the cooldown without re-adding.

    Saving applies the change in place through the entry update listener
    rather than reloading, so the settings entities stay alive.
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and store the tuning options."""
        if user_input is not None:
            # Merged rather than replaced; merge_options says why.
            return self.async_create_entry(
                data=merge_options(
                    self.config_entry.options,
                    _coerce_ints(user_input),
                    clearable=(
                        CONF_COOLDOWN_ENTITY,
                        CONF_PROVIDER_FILTER,
                        CONF_MUSICDB_URL,
                    ),
                )
            )

        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=_options_schema(current)
        )
