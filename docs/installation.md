# Install ENECTOR Tibber

[Overview](../README.md) · [Operator guide](operation.md) · [Protocol and limitations](implementation.md)

This is a manual installation for one KSEM G1 and one ENECTOR. Version 0.1.1 is a community port. The reference installation used firmware 2.7.2. The packaged version needs commissioning on your own hardware. Its embedded web endpoints may change.

For an upgrade from 0.1.0, replace the component files, restart Core and update the phase card in your dashboard using the new example. The old REST phase power entities can stay at zero during charging. Use the new charging current and estimated power entities instead.

## 1. Prepare

- Use a recent Home Assistant Core with config entries, action responses and the built-in Tibber integration. For price planning, verify **Developer tools → Actions → tibber.get_prices** returns one home with quarter-hour prices in EUR/kWh and offset-aware timestamps. Manual scheduling works without Tibber.
- Set Home Assistant and the KSEM to the same local time zone. Check the ENECTOR is paired, Time Mode is available, and local HTTPS and secure WebSockets are reachable from Home Assistant on port 443.
- Obtain authorised KSEM web login credentials and the OAuth client ID and client secret for the device's password grant. These are separate from the user login. The reference implementation uses the KSEM web client credentials. Ask your installer or vendor for supported access. A bearer token alone will not work. If the client credentials are unavailable, stop here.
- In a trusted local browser inspect the KSEM HTTPS leaf certificate and verify its SHA-256 fingerprint independently against the device or a trusted installation record. Enter 64 hex digits, optionally colon-separated. A changed certificate requires fresh verification. The integration does not fall back to HTTP.
- Create and verify a Home Assistant backup. Export or record the complete weekly table, mode, battery settings and inverter program separately. Disable competing writers. The planner requires a nonempty existing schedule consisting entirely of Power and Lock entries. Avoid editing the meter schedule while automation is active.

Keep credentials local. Home Assistant stores configuration in its config entry storage. Protect access to that directory, backups and logs. Never attach those files to issues.

## 2. Install the integration

1. Download the repository archive and extract it. Copy only [custom_components/enector_tibber](../custom_components/enector_tibber) with all subfolders to the configuration directory. Check that the file is at `/config/custom_components/enector_tibber/manifest.json`. The top-level demo files are optional.
2. Restart Home Assistant Core. Open **Settings → Devices & services → Add integration → ENECTOR Tibber**. Enter the bare host or IPv4 address without a scheme, port or path, the verified fingerprint and the four login fields. Setup checks the login. A successful login alone does not establish write access.
3. Keep **Require unplugged vehicle for writes** enabled. Under **Configure**, leave the optional battery field empty for now. Wait for the first telemetry cycle. Compare operating mode, permission, power and status code with the meter. If unavailable, check firmware, access rights and WSS before continuing.
4. Check the entity IDs in Developer tools. The dashboard assumes the default English names. If HA has assigned suffixes or renamed entities, adapt the IDs throughout your dashboard copy, including templates and action targets.

## 3. Add a dedicated dashboard

Under **Settings → Dashboards**, create an empty dashboard. Open it, enter edit mode and open the raw configuration editor. Replace only this new dashboard's configuration with the entire [wallbox.yaml](../dashboard/wallbox.yaml). The file uses JSON syntax, a valid YAML subset. Save and reload. It contains Wallbox and Today views and uses built-in cards only.

Check `select.enector_operating_mode`, `sensor.enector_permission`, `select.enector_plan_strategy`, `sensor.enector_charging_power` and `sensor.enector_price`. The price chart compares published quarters across today and tomorrow. Its best starts ignore the charging window. **Preview** uses your window and duration. No price data means no price-based Power slots.

## 4. Commission with the vehicle unplugged

1. Physically disconnect the vehicle. Confirm status code 1 and 0 W independently on the device. The default guard checks both again before device writes. This guard is for commissioning. It also blocks schedule refresh and recovery writes with a vehicle attached.
2. Choose a future Manual window, preview it and inspect the date. Select **Time Mode** only after reviewing the existing schedule, which can take effect immediately. Press **Start**, verify all transitions on the KSEM and confirm the current permission. **Stop** restores the saved plan. Compare it with your export.
3. Preview Block and Flexible. Confirm selected quarters and prices independently. An incomplete price window may yield a Lock-only plan. Check the original mode and restore it manually after testing.
4. For regular operation, stop the test plan first, then clear the unplugged requirement in **Configure** only if you intend to allow commands and automated schedule writes with a vehicle connected. Preview and start a fresh plan. The backend checks it every five minutes with the browser closed. The KSEM can repeat the last weekly schedule during downtime.

## 5. Optional PLENTICORE discharge control

Use the built-in KOSTAL PLENTICORE integration. Verify the inverter already has a dedicated week of 672 quarters that block discharge and permit surplus charging. This package never creates that program. Enabling another program can have a completely different effect.

In **Configure**, enter the battery charging usage mode select entity ID. Check that it supports the exact options `None` and `Battery:TimeControl:Enable`. Other active modes disable the switch. Confirm the whole-house effect on the inverter while unplugged, then restore the original state. The dashboard shows the selected program, not measured battery current. Solar Pure has its own independent KSEM preference.

## Recovery and removal

If a write is unconfirmed or another editor changed the schedule, inspect the KSEM before continuing. Preserve the integration's stored plan. Restore the last acknowledged table if appropriate, return to Time Mode, press Stop and compare with the original export. If recovery is unavailable, disable the integration and restore directly on the devices. Check the battery separately. Remove the dashboard, integration entry and component directory only after verifying recovery. Restart Core. A Home Assistant backup cannot roll back a device schedule.
