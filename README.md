# KOSTAL ENECTOR charging with Tibber and Home Assistant

Plan EV charging in **15-minute intervals** and let a KOSTAL Smart Energy Meter (KSEM G1) run the schedule locally. Home Assistant compares Tibber prices and sends a weekly plan containing only **Power** and **Lock**. You can close the dashboard after applying the plan.

**[Install the integration](docs/installation.md)** · [Wallbox dashboard](dashboard/wallbox.yaml) · [Implementation](docs/implementation.md) · [Operator guide](docs/operation.md) · [Codex prompt](prompts/codex.md)

## Wallbox dashboard

[![German Home Assistant dashboard showing an ENECTOR charging at 10.7 kW, measured phase currents, estimated phase power and Tibber prices.](docs/wallbox-dashboard.png)](docs/wallbox-dashboard.png)

*The German reference installation during a charging session. The [English dashboard](dashboard/wallbox.yaml) uses built-in Home Assistant cards and has a different layout.*

## Architecture

![Tibber prices and dashboard settings feed a Home Assistant planner. The KSEM schedules the ENECTOR. A separate PLENTICORE control manages household battery discharge.](docs/architecture.svg)

## A late start, worked through

At 23:35 you want 3 hours 45 minutes of charging before 07:00. Your preferred window starts at 22:00. The planner considers the current night from **23:45**. It needs 15 of the 29 remaining quarters. With the [sample prices](demo.py) the cheapest uninterrupted run is **02:45–06:30**.

| Strategy | What gets scheduled | Useful when |
| --- | --- | --- |
| Tibber Block | Cheapest consecutive quarters covering the duration | You prefer one start and one stop |
| Tibber Flexible | Cheapest individual quarters, merged when adjacent | Your car resumes reliably after pauses |
| Manual | Entire remaining window, independent of price and duration | You already know when to charge |

**Time Mode + Lock is normal.** Time Mode tells you who controls the wallbox. Lock tells you what the schedule permits right now. Power permits charging, but the car may draw less or no current.

## Home Assistant

The [custom component](custom_components/enector_tibber) includes pinned HTTPS/WSS access, telemetry, mode controls, a persistent scheduler and optional PLENTICORE discharge control. The dashboard uses built-in cards. Start with the [installation and commissioning guide](docs/installation.md). You need your own KSEM login, OAuth client credentials and verified certificate fingerprint.

**Experimental community port.** The default write guard requires an unplugged vehicle. The public package has offline tests. Hardware observations below refer to the original installation.

### Wallbox phase readings

The Wallbox view shows measured ENECTOR currents in A and estimated real power in W. Each estimate uses the same EVSE WebSocket frame and equals total charging power × phase current / sum of phase currents. This assumes similar phase voltages and power factors. Missing inputs or positive power with zero total current leave estimates unavailable. The Today view shows separate whole-house grid measurements. Use the measured total for energy accounting.

## Try it offline

Use Python 3.10+ and an IANA time zone database. On systems without one, install the Python `tzdata` package. Run these commands from the repository root.

```sh
python demo.py
python -m unittest -v
```

The [example](demo.py) uses synthetic prices and makes no network requests. See [third-party notices](THIRD_PARTY_NOTICES.md) for attribution.

## Before enabling automatic charging

- Verify a Home Assistant backup and export the original KSEM plan separately. Test writes only with the vehicle unplugged.
- Check **Preview**, the calendar date and the next Power interval before applying. Recalculate after editing an active plan.
- A KSEM weekly plan can repeat during an extended Home Assistant outage. **Stop** restores the saved plan, which may itself permit charging.
- PLENTICORE discharge blocking affects **the whole house** and is controlled separately. It can remain enabled after charging.

See the [operator guide](docs/operation.md) for mode changes, prices, troubleshooting and recovery. The [implementation notes](docs/implementation.md) distinguish observed hardware behavior from simulations and portability limits.

Independent community project. The reference installation used a KSEM G1, an ENECTOR 11 kW and a PLENTICORE plus. Compatibility depends on firmware and enabled features.
