"""Read-only wallbox snapshots, isolated from the existing measurement streams."""

import asyncio
import hashlib
import json
import logging
import math
from contextlib import suppress

import aiohttp
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .ksem import CannotConnect, InvalidAuth
from .protocol import decode_ksem_message, measurements, wallbox

LOG = logging.getLogger(__name__)
MODE_PATH = "/api/data-transfer/ws/json/json/local/config/e-mobility/chargemode"
ENERGY = "/api/kostal-energyflow/configuration"
STATE = "/api/e-mobility/state"
MODES = {
    "lock": "Lock Mode",
    "grid": "Power Mode",
    "pv": "Solar Pure Mode",
    "hybrid": "Solar Plus Mode",
}
SOURCES = {0: "Manual", 1: "Time Mode", 2: "Tariff"}


def flag(x):
    if type(x) in (bool, int) and x in (0, 1):
        return "Yes" if x else "No"
    return None


def numeric(x):
    return type(x) in (float, int) and math.isfinite(x)


def snapshot(mode, energy, state):
    data = {
        "charge_mode": MODES.get(str(mode.get("mode"))),
        "mode_source": SOURCES.get(mode.get("controlledby")),
        "battery_usage": flag(energy.get("batteryusage")),
        "overload_active": flag(state.get("OverloadProtectionActive")),
    }
    power = state.get("EvChargingPower")
    if isinstance(power, dict):
        for i in (1, 2, 3):
            value = power.get(f"l{i}")
            if numeric(value):
                data[f"ev_phase_{i}"] = value / 1000
    # Keep limits in original device units, never interpret them as consumption.
    limits = {}
    for key in ("GridPowerLimit", "PVPowerLimit", "CurtailmentSetpoint"):
        raw = state.get(key)
        if isinstance(raw, dict):
            limits[key] = {
                k: v
                for k, v in raw.items()
                if k in ("Power", "l1", "l2", "l3", "total") and numeric(v)
            }
        elif numeric(raw):
            limits[key] = raw
    data["limits"] = limits
    return data


class Telemetry(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, LOG, name="KSEM ENECTOR", config_entry=entry)
        self.entry = entry
        self.client = client
        self.task = None
        self.token = None
        self.lock = asyncio.Lock()
        self.current_mode = {}
        self.async_set_updated_data({})

    def start(self):
        self.task = self.entry.async_create_background_task(
            self.hass, self.run(), "KSEM ENECTOR read only"
        )

    async def stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        self.token = None

    async def read(self, path, auth):
        async with asyncio.timeout(18):
            if path == MODE_PATH:
                async with self.client.session.ws_connect(
                    f"wss://{self.client.host}{path}",
                    ssl=self.client.pin,
                    headers=auth,
                    max_msg_size=65536,
                ) as ws:
                    tls = ws.get_extra_info("ssl_object")
                    if (
                        not tls
                        or hashlib.sha256(tls.getpeercert(True)).digest()
                        != self.client.pin.fingerprint
                    ):
                        raise CannotConnect()
                    await ws.send_str(auth["Authorization"])
                    async for msg in ws:
                        if msg.type not in (
                            aiohttp.WSMsgType.TEXT,
                            aiohttp.WSMsgType.BINARY,
                        ):
                            continue
                        try:
                            body = json.loads(msg.data)
                        except ValueError:
                            continue
                        if isinstance(body, dict):
                            payload = body.get("msg", body)
                            if isinstance(payload, dict) and "mode" in payload:
                                return payload
                    raise CannotConnect()
            async with self.client.session.get(
                f"https://{self.client.host}{path}",
                headers=auth,
                ssl=self.client.pin,
                allow_redirects=False,
            ) as response:
                if response.status == 401:
                    self.token = None
                if response.status != 200:
                    raise CannotConnect()
                payload = await response.json(content_type=None)
                return payload if isinstance(payload, dict) else {}

    async def sample(self, topic, auth):
        path = "/api/data-transfer/ws/protobuf/gdr/local/values/" + topic
        async with asyncio.timeout(12):
            async with self.client.session.ws_connect(
                f"wss://{self.client.host}{path}",
                ssl=self.client.pin,
                max_msg_size=1048576,
            ) as ws:
                tls = ws.get_extra_info("ssl_object")
                if (
                    not tls
                    or hashlib.sha256(tls.getpeercert(True)).digest()
                    != self.client.pin.fingerprint
                ):
                    raise CannotConnect()
                await ws.send_str(auth["Authorization"])
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.BINARY:
                        if topic == "smart-meter":
                            return measurements(decode_ksem_message(msg.data))
                        return wallbox(msg.data)
        return {}

    async def refresh_snapshot(self):
        if not self.token:
            self.token = await self.client.authenticate(fingerprint=self.client.pin)
        auth = {"Authorization": "Bearer " + self.token}
        results = await asyncio.gather(
            *(self.read(p, auth) for p in (MODE_PATH, ENERGY, STATE)),
            self.sample("smart-meter", auth),
            self.sample("kostal/evse", auth),
            return_exceptions=True,
        )
        values = [v if isinstance(v, dict) else {} for v in results]
        self.current_mode = values[0]
        if not any(values):
            raise CannotConnect()
        self.async_set_updated_data({**snapshot(*values[:3]), **values[3], **values[4]})

    async def run(self):
        while True:
            delay = 30
            try:
                async with self.lock:
                    await self.refresh_snapshot()
            except InvalidAuth:
                self.async_set_update_error(
                    CannotConnect("KSEM telemetry login rejected")
                )
                return
            except Exception as exc:
                self.async_set_update_error(CannotConnect(type(exc).__name__))
                delay = 90
            await asyncio.sleep(delay)
