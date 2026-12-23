"""ENECTOR planner commands."""

from homeassistant.components.button import ButtonEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            PlanButton(entry, k, n)
            for k, n in (
                ("preview", "Preview"),
                ("start", "Start"),
                ("replan", "Recalculate"),
                ("stop", "Stop"),
            )
        ]
    )


class PlanButton(ButtonEntity):
    _attr_has_entity_name = False
    _attr_should_poll = False

    def __init__(self, entry, key, name):
        self.plan = entry.runtime_data.planner
        self.key = key
        self._attr_name = "ENECTOR Plan " + name
        self._attr_unique_id = entry.entry_id + "_plan_" + key
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.plan.listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.plan.listeners.discard(self.async_write_ha_state)
        )

    @property
    def available(self):
        if self.key == "start":
            return not self.plan.active
        if self.key in ("stop", "replan"):
            return self.plan.active
        return True

    async def async_press(self):
        await self.plan.run(self.key)
