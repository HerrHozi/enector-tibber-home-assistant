"""KSEM G1 and ENECTOR scheduling."""

from types import SimpleNamespace

from .ksem import Client
from .planner import Planner
from .telemetry import Telemetry

PLATFORMS = ["sensor", "select", "button", "switch"]


async def reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass, entry):
    client = Client(entry.data, entry.options.get("testing", True))
    co = Telemetry(hass, entry, client)
    entry.runtime_data = runtime = SimpleNamespace(telemetry=co)
    try:
        runtime.planner = Planner(hass, entry)
        await runtime.planner.setup(entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(reload_entry))
        co.start()
    except BaseException:
        await client.session.close()
        raise
    return True


async def async_unload_entry(hass, entry):
    runtime = entry.runtime_data
    if runtime.planner.lock.locked():
        return False
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        async with runtime.telemetry.lock:
            await runtime.telemetry.stop()
        await runtime.telemetry.client.session.close()
        return True
    return False
