# Operator guide

[Overview](../README.md) · [How it works](implementation.md)

These instructions describe the reference Home Assistant dashboard. The offline Python example never operates a charger.

## Plan a night

1. Select **Time Mode** on the Wallbox page. This immediately hands control to the existing KSEM schedule. Check that schedule first.
2. Select **Tibber Block**, **Tibber Flexible** or **Manual**. Start with Block if you do not know whether the car will resume after a pause.
3. Set **Earliest** and **Ready by** in local time. 22:00 to 07:00 crosses midnight. Equal times represent a full day. A fresh full-day plan starts at the next configured boundary.
4. Set **Tibber duration** in quarter hours. 03:45 means 225 minutes. At a constant 11 kW this allows up to 41.25 kWh at the wallbox before charging losses. The deadline ends permission to charge. It cannot guarantee a battery percentage.
5. Press **Preview**. Check the date, price, first start, end and any additional intervals. Preview leaves the KSEM unchanged.
6. Press **Start** and confirm. If the preview changed, review it again. The active plan replaces the weekly schedule until you stop it. All unselected intervals use Lock.
7. For an active plan, change the settings, preview again and choose **Recalculate**. Edits remain a draft until applied. Recalculation plans the requested duration again, so reduce it if part of the charge is already complete.
8. Press **Stop** in Time Mode to restore the previous weekly program. Check the actual state afterwards. To prevent any charging, explicitly choose **Lock** and verify it.

## Read the two status lines

| Display | Meaning |
| --- | --- |
| Time Mode / Lock | The clock is in control and charging is currently blocked. Check the next start. |
| Time Mode / Power | The schedule permits charging. Check vehicle connection and measured watts separately. |
| Manual Power | Charging is permitted outside the planner. Return to Time Mode to resume schedule control. |
| Solar Pure | Separate PV-based operation. The price planner never schedules this mode. |

The manual **planning strategy** still runs under Time Mode. Selecting Power directly overrides the scheduler. Solar Plus is absent from the reference dashboard shortcut grid.

## Home battery

On **Today**, green means discharge is allowed and red means it is blocked. On **Wallbox**, the adjacent button names the next action. Green offers **Block**, red offers **Release**, and amber means an update is in progress. Wait for confirmation before trying again.

Blocking discharge enables the inverter's prepared time program. It can increase grid imports for other household loads. Solar surplus can still charge the battery. Release restores normal operation in this setup. The separate Solar Pure battery preference only applies to that charging mode. Neither the price planner nor unplugging automatically releases a household discharge block.

## If something looks wrong

| Symptom | What to check |
| --- | --- |
| The proposed date is tomorrow | Count the full quarters left tonight. At 03:16 only 14 full quarters remain before 07:00. A 15-quarter request moves to the next window. |
| Prices are incomplete | Check the selected dates, local time zone and Tibber data. Missing prices never count as zero. Check which plan is actually active before relying on a new preview. |
| Already running | Use Recalculate or Stop. Starting a second planner is unnecessary. |
| The vehicle does not draw power | Check the current Lock/Power state, connection, vehicle timer, charge limit and load management. |
| External change or unconfirmed write | Compare the live KSEM plan with the saved and pending versions. Resolve the discrepancy before writing again. |
| Home Assistant is offline | The meter can repeat its last weekly program. Check the KSEM directly before the next recurrence. |

For a rollback, first restore and verify the saved weekly schedule, operating mode and battery settings. Only then remove the dashboard and integration changes. Restoring a Home Assistant backup alone does not restore an external device.
