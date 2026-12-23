"""Native battery preference in manual Solar Pure mode only."""

import asyncio

from homeassistant.components import select
from homeassistant.components.switch import SwitchEntity
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .manual import ManualEntity, change, ensure_unplugged


async def async_setup_entry(hass, entry, async_add_entities):
    entities = [SolarBattery(entry, "battery")]
    if entry.options.get("battery"):
        entities.append(Discharge(entry))
    async_add_entities(entities)


class SolarBattery(ManualEntity, SwitchEntity):
    _attr_name = "ENECTOR Solar battery"
    _attr_icon = "mdi:home-battery"

    @property
    def available(self):
        return (
            super().available
            and self.coordinator.data.get("charge_mode") == "Solar Pure Mode"
            and self.coordinator.data.get("battery_usage") in ("Yes", "No")
        )

    @property
    def is_on(self):
        return self.coordinator.data.get("battery_usage") == "Yes"

    async def async_turn_on(self, **kwargs):
        await change(self.coordinator, battery=True)

    async def async_turn_off(self, **kwargs):
        await change(self.coordinator, battery=False)


BLOCK = "Battery:TimeControl:Enable"
NORMAL = "None"


class Discharge(SwitchEntity):
    """Only for an independently verified discharge-blocking inverter program."""

    _attr_name = "ENECTOR Discharge block"
    _attr_should_poll = False
    _attr_icon = "mdi:home-battery"

    def __init__(self, entry):
        self.target = entry.options["battery"]
        self.co = entry.runtime_data.telemetry
        self._attr_unique_id = entry.entry_id + "_discharge"
        self.pending = False

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self.target], self.changed)
        )

    @callback
    def changed(self, event):
        self.async_write_ha_state()

    @property
    def available(self):
        state = self.hass.states.get(self.target)
        registered = er.async_get(self.hass).async_get(self.target)
        return bool(
            self.target.startswith("select.")
            and registered
            and registered.platform == "kostal_plenticore"
            and state
            and state.state in (BLOCK, NORMAL)
            and {BLOCK, NORMAL}.issubset(state.attributes.get("options", []))
        )

    @property
    def extra_state_attributes(self):
        return {"pending": self.pending}

    @property
    def is_on(self):
        return self.hass.states.is_state(self.target, BLOCK)

    async def async_turn_on(self, **kwargs):
        await self.apply(BLOCK)

    async def async_turn_off(self, **kwargs):
        await self.apply(NORMAL)

    async def apply(self, option):
        async with self.co.lock:
            if not self.available:
                raise HomeAssistantError("Check inverter settings.")
            if self.co.client.testing:
                await self.co.refresh_snapshot()
                await ensure_unplugged(
                    self.co, {"Authorization": "Bearer " + self.co.token}
                )
            self.pending = True
            self.async_write_ha_state()
            try:
                async with asyncio.timeout(30):
                    await self.hass.services.async_call(
                        "select",
                        "select_option",
                        {"entity_id": self.target, "option": option},
                        blocking=True,
                    )
                    for delay in (1, 2, 4):
                        await asyncio.sleep(delay)
                        component = self.hass.data.get(
                            getattr(select, "DATA_COMPONENT", None)
                        )
                        entity = (
                            component.get_entity(self.target) if component else None
                        )
                        try:
                            if entity and type(entity).__module__.startswith(
                                "homeassistant.components.kostal_plenticore."
                            ):
                                await entity.coordinator.async_refresh()
                                if not entity.coordinator.last_update_success:
                                    continue
                            else:
                                await self.hass.services.async_call(
                                    "homeassistant",
                                    "update_entity",
                                    {"entity_id": self.target},
                                    blocking=True,
                                )
                        except Exception:
                            continue
                        if self.hass.states.is_state(self.target, option):
                            return
                raise HomeAssistantError(
                    "Inverter setting unconfirmed. Verify on device."
                )
            finally:
                self.pending = False
                self.async_write_ha_state()
