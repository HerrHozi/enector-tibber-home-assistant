"""KSEM phase measurements and read-only ENECTOR telemetry."""

import asyncio
from datetime import timedelta
from math import isfinite

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricCurrent, UnitOfPower
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt

from .const import DOMAIN

SENSORS = tuple(
    SensorEntityDescription(
        key=f"{kind}_l{phase}",
        name=f"ENECTOR Grid {kind} L{phase}",
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
    )
    for kind, unit, device_class in (
        ("current", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT),
        ("power", UnitOfPower.WATT, SensorDeviceClass.POWER),
    )
    for phase in (1, 2, 3)
)


EVSE = tuple(
    SensorEntityDescription(
        key=key,
        name="ENECTOR " + name,
        native_unit_of_measurement=unit,
        device_class=kind,
        state_class=SensorStateClass.MEASUREMENT if unit == "W" else None,
    )
    for key, name, unit, kind in (
        ("evse_power", "Charging power", "W", SensorDeviceClass.POWER),
        ("evse_energy", "Session energy", "kWh", SensorDeviceClass.ENERGY),
        ("evse_session_duration", "Session duration", "s", SensorDeviceClass.DURATION),
        ("evse_status_code", "Status code", None, None),
        ("evse_error_code", "Error code", None, None),
    )
)


EVSE += tuple(
    SensorEntityDescription(
        key=f"evse_{kind}_l{phase}",
        name=f"ENECTOR {label} L{phase}",
        native_unit_of_measurement=unit,
        device_class=device_class,
        suggested_display_precision=precision,
        state_class=SensorStateClass.MEASUREMENT,
    )
    for kind, label, unit, device_class, precision in (
        (
            "current",
            "Charging current",
            UnitOfElectricCurrent.AMPERE,
            SensorDeviceClass.CURRENT,
            2,
        ),
        ("estimate", "Estimated power", UnitOfPower.WATT, SensorDeviceClass.POWER, 0),
    )
    for phase in (1, 2, 3)
)


DETAILS = tuple(
    SensorEntityDescription(key=key, name="ENECTOR " + label)
    for key, label in (
        ("charge_mode", "Permission"),
        ("mode_source", "Mode source"),
        ("battery_usage", "Battery usage"),
        ("overload_active", "Overload protection"),
    )
) + tuple(
    SensorEntityDescription(
        key=f"ev_phase_{phase}",
        name=f"ENECTOR Charging power L{phase}",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    )
    for phase in (1, 2, 3)
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Forecast(entry)])
    async_add_entities(
        KsemSensor(entry.runtime_data.telemetry, entry, d) for d in DETAILS
    )
    async_add_entities(KsemSensor(entry.runtime_data.telemetry, entry, d) for d in EVSE)
    async_add_entities(
        KsemSensor(entry.runtime_data.telemetry, entry, description)
        for description in SENSORS
    )


class KsemSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, entry, description):
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="KOSTAL Smart Energy Meter",
            manufacturer="KOSTAL",
            model="KSEM",
            configuration_url=f"https://{entry.data['host']}",
        )

    @property
    def native_value(self):
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self):
        if self.entity_description.key == "overload_active":
            return self.coordinator.data.get("limits", {})
        return None

    @property
    def available(self):
        return super().available and self.native_value is not None


class Forecast(SensorEntity):
    _attr_name = "ENECTOR Price"
    _attr_native_unit_of_measurement = "ct/kWh"
    _attr_should_poll = False

    def __init__(self, entry):
        self._attr_unique_id = entry.entry_id + "_price"

    async def async_added_to_hass(self):
        from homeassistant.helpers.event import async_track_time_interval

        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_interval(self.hass, self.refresh, timedelta(minutes=5))
        )
        self.hass.async_create_task(self.refresh(None))

    async def refresh(self, event):
        now = dt.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=2)
        self._attr_native_value = None
        self._attr_extra_state_attributes = {}
        if self.hass.services.has_service("tibber", "get_prices"):
            try:
                async with asyncio.timeout(25):
                    response = await self.hass.services.async_call(
                        "tibber",
                        "get_prices",
                        {
                            "start": dt.as_utc(start).isoformat(),
                            "end": dt.as_utc(end).isoformat(),
                        },
                        blocking=True,
                        return_response=True,
                    )
                (home,) = response["prices"].values()
                from datetime import datetime

                points = {}
                for item in home:
                    t = item["start_time"]
                    if isinstance(t, str):
                        t = datetime.fromisoformat(t)
                    if (
                        t.tzinfo
                        and isfinite(item["price"])
                        and start <= dt.as_local(t) < end
                    ):
                        points[t.timestamp()] = round(item["price"] * 100, 3)
                upcoming = sorted(t for t in points if t + 900 > now.timestamp())
                attrs = {}
                for hours in (1, 2, 4):
                    runs = [
                        (
                            sum(points[t + i * 900] for i in range(hours * 4))
                            / (hours * 4),
                            t,
                        )
                        for t in upcoming
                        if t >= now.timestamp()
                        and all(t + i * 900 in points for i in range(hours * 4))
                    ]
                    if runs:
                        avg, t = min(runs)
                        attrs[f"best_{hours}h"] = (
                            f"{dt.as_local(datetime.fromtimestamp(t, now.tzinfo)):%a %H:%M} · {avg:.2f} ct/kWh"
                        )
                for i, label in enumerate(("today", "tomorrow")):
                    day = start + timedelta(days=i)
                    attrs[label] = [
                        points.get(t)
                        for t in range(
                            int(day.timestamp()),
                            int((day + timedelta(days=1)).timestamp()),
                            900,
                        )
                    ]
                self._attr_extra_state_attributes = attrs
                if upcoming and upcoming[0] <= now.timestamp():
                    self._attr_native_value = points[upcoming[0]]
            except Exception:
                pass
        self.async_write_ha_state()
