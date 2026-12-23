"""Opt-in rolling ENECTOR schedule. No writes before explicit activation."""

import asyncio
from datetime import datetime, timedelta

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt

from .manual import TIME_PATH, ensure_unplugged, read_schedule
from .quarter import DEFAULT, choose, intervals, schedule, window


def ordered(rows):
    return sorted(
        rows, key=lambda x: (x["weekday"], x["start_hour"], x["start_minute"])
    )


class Planner:
    def __init__(self, hass, entry):
        self.hass = hass
        self.co = entry.runtime_data.telemetry
        self.store = Store(hass, 1, "enector_tibber.plan." + entry.entry_id)
        self.lock = asyncio.Lock()
        self.listeners = set()
        self.note = ""
        self.preview = None

    async def setup(self, entry):
        self.data = await self.store.async_load() or {"cfg": DEFAULT.copy()}
        entry.async_on_unload(
            async_track_time_interval(self.hass, self.tick, timedelta(minutes=5))
        )

    @property
    def active(self):
        return "original" in self.data

    def notify(self):
        for callback in list(self.listeners):
            callback()

    def info(self):
        p = self.data.get("plan") if self.active else self.preview
        applied = self.data.get("applied", self.data["cfg"])
        draft = self.preview if self.active else None
        return {
            "active": self.active,
            "notice": self.note,
            "plan": (p or {}).get("text", ""),
            "strategy": applied["art"],
            "edited": applied != self.data["cfg"],
            "preview": (
                f"{draft['label']} · {draft['text']} · {draft['price']}"
                if draft
                else ""
            ),
            "times": (p or {}).get("times", []),
            "reason": (p or {}).get("reason", ""),
            "window": (p or {}).get("label", ""),
            "price": (p or {}).get("price", ""),
        }

    async def edit(self, key, value):
        async with self.lock:
            if self.active:
                self.data.setdefault("applied", self.data["cfg"].copy())
            self.data["cfg"][key] = value
            self.preview = None
            self.note = ""
            await self.store.async_save(self.data)
            self.notify()

    async def calculate(self, now, cfg=None):
        cfg = cfg or self.data["cfg"]
        start, end, n = window(cfg, now)
        reason = ""
        if start > now and cfg["start"] != cfg["end"]:
            previous = start - timedelta(days=1)
            if previous <= now < end - timedelta(days=1):
                reason = "Insufficient time left · next full window"
        prices = {}
        if cfg["art"] != "Manual":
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
                for item in home:
                    t = item["start_time"]
                    if isinstance(t, str):
                        t = datetime.fromisoformat(t)
                    if t.tzinfo is None or type(item["price"]) not in (int, float):
                        continue
                    prices[dt.as_local(t)] = item["price"]
            except Exception:
                prices = {}
        slots, price = choose(cfg, start, end, n, prices)
        times = []
        for t in slots:
            if times and times[-1][1] == t.timestamp():
                times[-1][1] = (t + timedelta(minutes=15)).timestamp()
            else:
                times.append([t.timestamp(), (t + timedelta(minutes=15)).timestamp()])
        return dict(
            start=start.timestamp(),
            end=end.timestamp(),
            rows=schedule(slots),
            times=times,
            reason=reason,
            text=intervals(slots) or "No Power interval",
            price=price,
            label=f"{start:%d.%m. %H:%M} – {end:%d.%m. %H:%M}",
        )

    async def write(self, auth, rows):
        co = self.co
        if co.client.testing:
            await ensure_unplugged(co, auth)
        async with asyncio.timeout(15):
            async with co.client.session.put(
                f"https://{co.client.host}{TIME_PATH}",
                headers=auth,
                ssl=co.client.pin,
                allow_redirects=False,
                json=rows,
            ) as res:
                if not 200 <= res.status < 300:
                    raise HomeAssistantError(f"KSEM rejected schedule ({res.status}).")
        for wait in (1, 2, 4):
            await asyncio.sleep(wait)
            if ordered(await read_schedule(co, auth)) == ordered(rows):
                await co.refresh_snapshot()
                if co.current_mode.get("controlledby") == 1:
                    return
        raise HomeAssistantError("Schedule not confirmed. Check KSEM.")

    async def sync(self, action, plan):
        co = self.co
        async with co.lock:
            await co.refresh_snapshot()
            if co.current_mode.get("controlledby") != 1:
                raise HomeAssistantError("Paused. Select Time Mode first.")
            auth = {"Authorization": "Bearer " + co.token}
            actual = await read_schedule(co, auth)
            d = self.data
            if not self.active:
                if co.client.testing:
                    await ensure_unplugged(co, auth)
                if not actual or any(
                    v.get("charge_mode") not in (0, 1) for v in actual
                ):
                    raise HomeAssistantError(
                        "Restore requires an existing Power/Lock schedule."
                    )
                d.update(original=actual, last=actual)
                try:
                    await self.store.async_save(d)
                except Exception:
                    del d["original"], d["last"]
                    raise
            if ordered(actual) not in [
                ordered(d[k]) for k in ("last", "pending", "original") if k in d
            ]:
                raise HomeAssistantError("External schedule change. Automation paused.")
            if (
                action != "stop"
                and ordered(actual) == ordered(d["original"])
                and d["last"] != d["original"]
                and "pending" not in d
            ):
                raise HomeAssistantError("Original restored externally. Stop planning.")
            target = d["original"] if action == "stop" else plan["rows"]
            if ordered(target) != ordered(actual):
                if co.client.testing:
                    await ensure_unplugged(co, auth)
                d["pending"] = target
                await self.store.async_save(d)
                try:
                    await self.write(auth, target)
                except Exception:
                    if action == "start" and ordered(
                        await read_schedule(co, auth)
                    ) == ordered(target):
                        await self.write(auth, d["original"])
                    raise
            if action == "stop":
                self.data = {"cfg": d["cfg"]}
                self.preview = None
            else:
                d["plan"] = plan
                if action in ("start", "replan"):
                    d["applied"] = d["cfg"].copy()
                    self.preview = None
                d["last"] = target
                d.pop("pending", None)
            await self.store.async_save(self.data)

    async def tick(self, _):
        if self.active and not self.lock.locked():
            try:
                await self.run("tick")
            except HomeAssistantError:
                pass

    async def run(self, action):
        async with self.lock:
            if action == "tick" and not self.active:
                return
            try:
                now = dt.now()
                if action == "stop":
                    if self.active:
                        await self.sync(action, None)
                elif action == "tick":
                    if "pending" in self.data or "plan" not in self.data:
                        raise HomeAssistantError(
                            "Unconfirmed write. Inspect schedule and stop."
                        )
                    plan = self.data["plan"]
                    cfg = self.data.get("applied", self.data["cfg"])
                    if cfg["start"] == cfg["end"] and now.timestamp() >= plan["end"]:
                        # A late tick belongs to the 24-hour window already in progress.
                        # Anchor on local wall time, even after several missed days.
                        hour, minute = map(int, cfg["start"].split(":"))
                        anchor = now.replace(
                            hour=hour, minute=minute, second=0, microsecond=0, fold=0
                        )
                        if anchor > now:
                            anchor -= timedelta(days=1)
                        plan = await self.calculate(anchor, cfg)
                    elif (
                        now.timestamp() >= plan["end"]
                        or now.timestamp() < plan["start"]
                        or (
                            not any(r["charge_mode"] for r in plan["rows"])
                            and cfg["start"] != cfg["end"]
                        )
                    ):
                        plan = await self.calculate(now, cfg)
                    await self.sync(action, plan)
                elif action == "preview":
                    self.preview = await self.calculate(now)
                elif action in ("start", "replan"):
                    if self.active != (action == "replan"):
                        return
                    if "pending" in self.data:
                        raise HomeAssistantError("Check unconfirmed schedule first.")
                    plan = await self.calculate(now)
                    if (
                        (action == "start" and not self.preview)
                        or (self.preview and self.preview != plan)
                        or dt.now().timestamp() >= plan["start"]
                    ):
                        self.preview = plan
                        self.note = "Review updated preview and confirm again."
                        return
                    if (
                        self.active
                        and not plan["times"]
                        and any(r["charge_mode"] for r in self.data["last"])
                    ):
                        self.preview = plan
                        self.note = "No new interval. Previous plan remains active."
                        return
                    await self.sync(action, plan)
                self.note = ""
            except (ValueError, HomeAssistantError) as err:
                self.note = str(err)
                raise HomeAssistantError(self.note) from None
            except Exception:
                self.note = "Check connection and weekly schedule."
                raise HomeAssistantError(self.note) from None
            finally:
                self.notify()
