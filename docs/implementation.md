# Implementation notes

[Overview](../README.md) · [Operation](operation.md) · [Codex prompt](../prompts/codex.md)

## Split the responsibilities

The reference deployment extends a local Home Assistant KSEM integration. The dashboard edits inputs and displays device feedback. Home Assistant owns the price calculation and reconciliation loop. The KSEM executes the native plan over its existing ENECTOR link. The inverter handles the home battery independently.

| Component | Responsibility |
| --- | --- |
| [Offline planner](../planner.py) | Select local quarters and encode weekly transitions |
| Home Assistant backend | Read prices, persist original and applied plans, recheck every five minutes while active |
| Wallbox dashboard | Show operating mode, current permission, connection, power, session energy, phase data, prices and next interval |
| KSEM G1 | Store the weekly plan and report the active mode |
| PLENTICORE plus | Confirm the inverter's battery control setting |

See the [component](../custom_components/enector_tibber), [dashboard](../dashboard/wallbox.yaml) and [installation guide](installation.md). The root-level offline example is independent of the Home Assistant runtime.

## From prices to a plan

1. Request the entire candidate interval from [Tibber for Home Assistant](https://www.home-assistant.io/integrations/tibber/) through `tibber.get_prices`. In the reference system the response contains one home. Reject an ambiguous home selection. Parse offset-aware start times, convert to the installation time zone and use EUR/kWh internally.
2. Build a half-open local window. At 23:35 a 22:00–07:00 window still has 29 full quarters. At 03:16 it has 14. If the requested duration no longer fits, identify the next full window and explain why. Manual uses the remaining full quarters. A rolling 24-hour cycle stays anchored to the configured local boundary when the timer runs late.
3. Reject missing or non-finite prices for price-based planning. Skip ambiguous clock-change windows because a weekly local clock cannot distinguish repeated quarters. Resolve missing data before treating a price as usable.
4. For Block, minimize the sum of consecutive prices. For Flexible, select the cheapest quarters and sort by time. Break ties in favor of earlier slots. The arithmetic mean assumes equal energy per selected quarter. Actual cost depends on metered energy.
5. Encode the entire week, beginning each day with an explicit state and adding rows at changes. Map Sunday to 0 and Saturday to 6. Only Power (1) and Lock (0) are allowed. Validate these values against local firmware before enabling writes.

## Device boundary

The following observations apply to the tested KSEM G1 firmware 2.7.2. Treat the embedded web interface as firmware-specific. Confirm compatibility read-only on a different device.

| Local interface | Observed use |
| --- | --- |
| `/api/e-mobility/timebasedCharge` | Read the weekly table. The authenticated web client also uses this resource for activation and schedule updates. |
| `/api/data-transfer/ws/json/json/local/config/e-mobility/chargemode` | Read the active mode and its source. In this setup `controlledby=1` denotes Time Mode. |
| `/api/data-transfer/ws/protobuf/gdr/local/values/kostal/evse` | Check live connection status and measured power together. |
| `/api/v1/settings` on PLENTICORE | Read the time-control enable flag and daily battery settings through an authenticated client. |

Example excerpt for Wednesday. This is only part of a complete weekly table.

```json
[
  {"weekday": 3, "start_hour": 0, "start_minute": 0, "charge_mode": 0},
  {"weekday": 3, "start_hour": 2, "start_minute": 45, "charge_mode": 1},
  {"weekday": 3, "start_hour": 6, "start_minute": 30, "charge_mode": 0}
]
```

The embedded editor used whole hours. API readback preserved minutes 15, 30 and 45, and a live unplugged check observed a Lock-to-Power transition just after a :45 boundary. After editing through another interface, check that it preserved the minutes.

## State and recovery

- Store draft settings separately from the configuration used by the running plan. On first activation save the original schedule before sending anything. Keep it through recalculations and restarts.
- Serialize device access. Compare the current schedule with the last acknowledged plan before updating. Pause on conflicting external edits. Persist the pending target before writing, read the result back, compare every row and confirm Time Mode before committing.
- During normal operation check every five minutes. Avoid rewriting an identical schedule. Revisit missing prices before a window starts. Keep confirmed times stable once the window is underway. Explicit recalculation starts a fresh duration calculation.
- A new plan without sufficient prices may be Lock-only. If recalculation cannot replace a valid plan, keep that plan and tell the operator. A disconnected backend cannot remove an already stored plan.
- Restore the saved weekly program on Stop and verify it. If the device and saved state disagree, inspect the discrepancy before another write.

## Battery path

The reference inverter has a dedicated week of 672 discharge-blocking quarters. Enabling its time control blocks discharge for every household load while allowing surplus charging. A different existing inverter schedule must be preserved. Never assume that enabling time control by itself creates a discharge block.

The optional discharge switch exposes a pending state, changes the battery usage selection, waits briefly and requests a fresh read from the existing PLENTICORE select coordinator. A regular entity refresh is the fallback when the coordinator is unavailable. The adapter depends on Home Assistant internals and needs revalidation after updates. Verify the program independently on the inverter.

## Verification scope

The reference installation verified an unplugged transition, plan readback, rollback and battery mode feedback. The offline tests cover synthetic prices, late starts, midnight, full days, missing data, clock changes and all 672 weekly slots. These checks do not prove a specific vehicle will resume after repeated pauses or that it will reach a target state of charge.

Related projects and references include the [upstream KSEM WebSocket integration](https://github.com/soso1999/ha-kostal-ksem-websocket), [Home Assistant PLENTICORE integration](https://www.home-assistant.io/integrations/kostal_plenticore/), [KOSTAL ENECTOR documentation](https://documents.kostal.com/ENECTOR/BA/de-DE/7360321173622667.html) and [local Home Assistant access guide](https://github.com/HerrHozi/codex-home-assistant-secure-access).
