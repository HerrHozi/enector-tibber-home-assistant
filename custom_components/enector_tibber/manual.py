"""Explicit ENECTOR commands. Never issue writes during setup, polling or recovery."""

import asyncio
import hashlib

import aiohttp
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .protocol import wallbox
from .telemetry import MODES

FIXED = {"lock": (0, 0), "grid": (0, 0), "pv": (0, 100)}
CHARGE = "mincharginpowerquota"
PV = "minpvpowerquota"
LAST_CHARGE = "lastminchargingpowerquota"
LAST_PV = "lastminpvpowerquota"

EVSE = "/api/data-transfer/ws/protobuf/gdr/local/values/kostal/evse"
TIME_PATH = "/api/e-mobility/timebasedCharge"


async def read_schedule(co, auth):
    async with asyncio.timeout(10):
        async with co.client.session.get(
            f"https://{co.client.host}{TIME_PATH}",
            ssl=co.client.pin,
            headers=auth,
            allow_redirects=False,
        ) as response:
            if response.status == 200:
                schedule = await response.json(content_type=None)
                if isinstance(schedule, list):
                    return schedule
    raise HomeAssistantError("Cannot verify KSEM schedule.")


def quotas(raw):
    keys = (CHARGE, PV) if raw.get("mode") == "hybrid" else (LAST_CHARGE, LAST_PV)
    return tuple(raw.get(k) for k in keys)


def mode_payload(raw, target):
    if (
        target not in MODES
        or raw.get("mode") not in MODES
        or raw.get("controlledby") not in (0, 1)
    ):
        raise HomeAssistantError("Unsupported mode source.")
    saved = quotas(raw)
    if not all(type(v) in (float, int) and 0 <= v <= 100 for v in saved):
        raise HomeAssistantError("Missing Solar Plus settings.")
    charge, pv = FIXED.get(target, saved)
    return {
        "mode": target,
        CHARGE: charge,
        PV: pv,
        LAST_CHARGE: saved[0],
        LAST_PV: saved[1],
        "controlledby": 0,
    }


async def ensure_unplugged(co, auth):
    async with asyncio.timeout(12):
        async with co.client.session.ws_connect(
            f"wss://{co.client.host}{EVSE}", ssl=co.client.pin, max_msg_size=1048576
        ) as ws:
            tls = ws.get_extra_info("ssl_object")
            if (
                not tls
                or hashlib.sha256(tls.getpeercert(True)).digest()
                != co.client.pin.fingerprint
            ):
                raise HomeAssistantError("Certificate mismatch.")
            await ws.send_str(auth["Authorization"])
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.BINARY:
                    data = wallbox(msg.data)
                    if (
                        data.get("evse_status_code") == 1
                        and data.get("evse_power") == 0
                    ):
                        return
                    break
    raise HomeAssistantError("Test blocked. Cannot confirm unplugged idle state.")


async def change(co, *, mode=None, battery=None):
    if (mode is None) == (battery is None):
        raise HomeAssistantError("Invalid request.")
    async with co.lock:
        try:
            await co.refresh_snapshot()
            raw = co.current_mode
            if (
                not co.token
                or raw.get("controlledby") not in (0, 1)
                or raw.get("mode") not in MODES
            ):
                raise HomeAssistantError("Check connection and mode source.")
            auth = {"Authorization": "Bearer " + co.token}
            schedule = None
            if mode == "time":
                if raw["controlledby"] == 1:
                    return
                schedule = await read_schedule(co, auth)
                # The KSEM UI uses an empty array to activate the existing schedule.
                path, args = TIME_PATH, {"json": []}
                key, desired = "mode_source", "Time Mode"
            elif mode is not None:
                payload = mode_payload(raw, mode)
                if (
                    raw["mode"] == payload["mode"]
                    and raw["controlledby"] == payload["controlledby"]
                ):
                    return
                path = "/api/e-mobility/config/chargemode"
                args = {"json": payload}
                key, desired = "charge_mode", MODES[mode]
                if raw["controlledby"] == 1:
                    schedule = await read_schedule(co, auth)
            else:
                if (
                    raw["controlledby"] != 0
                    or raw["mode"] != "pv"
                    or co.data.get("battery_usage") not in ("Yes", "No")
                ):
                    raise HomeAssistantError(
                        "Battery preference requires manual Solar Pure mode."
                    )
                key, desired = "battery_usage", "Yes" if battery else "No"
                if co.data[key] == desired:
                    return
                path = "/api/kostal-energyflow/configuration/batteryusage"
                args = {"data": "true" if battery else "false"}
            if co.client.testing:
                await ensure_unplugged(co, auth)
            async with asyncio.timeout(10):
                async with co.client.session.put(
                    f"https://{co.client.host}{path}",
                    ssl=co.client.pin,
                    headers=auth,
                    allow_redirects=False,
                    **args,
                ) as response:
                    if not 200 <= response.status < 300:
                        raise HomeAssistantError(
                            f"KSEM rejected change ({response.status})."
                        )
            for wait in (0.6, 2, 4):
                await asyncio.sleep(wait)
                await co.refresh_snapshot()
                if co.data.get(key) == desired and (
                    mode is None
                    or co.current_mode.get("controlledby") == int(mode == "time")
                ):
                    if (
                        schedule is not None
                        and await read_schedule(co, auth) != schedule
                    ):
                        raise HomeAssistantError(
                            "Unexpected schedule after mode change."
                        )
                    return
            raise HomeAssistantError("Change unconfirmed. Check KSEM.")
        except HomeAssistantError:
            raise
        except Exception as exc:
            raise HomeAssistantError(
                f"KSEM response failed ({type(exc).__name__})."
            ) from None


class ManualEntity(CoordinatorEntity):
    _attr_has_entity_name = False

    def __init__(self, entry, suffix):
        super().__init__(entry.runtime_data.telemetry)
        self._attr_unique_id = f"{entry.entry_id}_manual_{suffix}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    @property
    def available(self):
        return (
            super().available
            and self.coordinator.data.get("mode_source") == "Manual"
            and self.coordinator.data.get("charge_mode") in MODES.values()
        )
