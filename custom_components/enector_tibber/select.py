"""Manual charge mode. The reported state always comes from the device."""

from homeassistant.components.select import SelectEntity

from .const import DOMAIN
from .manual import ManualEntity, change, quotas
from .quarter import FIELDS
from .telemetry import MODES


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [ChargeMode(entry, "mode"), *(PlanField(entry, k) for k in FIELDS)]
    )


class PlanField(SelectEntity):
    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(self, entry, key):
        self.key = key
        self.plan = entry.runtime_data.planner
        name, self._attr_options = FIELDS[key]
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
    def current_option(self):
        return self.plan.data["cfg"][self.key]

    @property
    def extra_state_attributes(self):
        return self.plan.info() if self.key == "art" else {}

    async def async_select_option(self, option):
        await self.plan.edit(self.key, option)


class ChargeMode(ManualEntity, SelectEntity):
    _attr_name = "ENECTOR Operating mode"
    _attr_icon = "mdi:ev-station"
    _attr_options = [*MODES.values(), "Time Mode"]

    @property
    def available(self):
        return super().available or (
            self.coordinator.last_update_success
            and self.coordinator.data.get("mode_source") == "Time Mode"
            and self.coordinator.data.get("charge_mode") in MODES.values()
        )

    @property
    def current_option(self):
        if self.coordinator.data.get("mode_source") == "Time Mode":
            return "Time Mode"
        return self.coordinator.data.get("charge_mode")

    @property
    def extra_state_attributes(self):
        charge, pv = quotas(self.coordinator.current_mode)
        return {"solar_plus_min_charge": charge, "solar_plus_min_pv": pv}

    async def async_select_option(self, option):
        target = (
            "time"
            if option == "Time Mode"
            else next(k for k, v in MODES.items() if v == option)
        )
        await change(self.coordinator, mode=target)
