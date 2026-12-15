# HA Kiosk

A local push Home Assistant integration for tablets already running the HA Kiosk agent. This integration does not install an operating system or an agent.

## Install and pair

Add the public integration repository in Settings  ->  Marketplace  ->  Add from link as an integration. Install it and follow any Home Assistant restart prompt. Go to Settings  ->  Devices & services and select the discovered HA Kiosk device or add HA Kiosk manually. Enter the tablet hostname or IPv4 address.

On a v0.2.0 tablet with the built-in dashboard, hold the daytime clock for three seconds. Choose one option in Home Assistant.

- **Approve on tablet**. Compare the eight digits on both devices. If they match, tap Approve on the tablet, then submit in Home Assistant.
- **Scan QR code**. Open the scanner on a phone with access to the configured HTTPS Home Assistant URL. Allow camera access. Only the temporary code is sent to your HA server. If the webview blocks the camera, enter the PIN on the scanner page.
- **PIN**. Type all eight digits, including any leading zeros.
- **Existing pairing key**. For older agents, remote dashboards, or recovery, retrieve the full key with kiosk-pair over SSH.

Pairing closes after five minutes, three rejected attempts, cancellation, or success. Use a trusted network and permit TCP 8097 from the HA server. The integration uses TLS certificate pinning and stores the pairing credential in the config entry. Treat backups as sensitive.

## Updates

Existing v0.1.0 pairings remain valid. Use Settings  ->  Updates for new integration versions after Marketplace installation. Follow any restart prompt. Older tablets need a one-time local v0.3.0 agent bootstrap with the updater and publisher verification key. Existing pairings survive. On diskless tablets save the bootstrap to the Alpine overlay before rebooting.

Starting with v0.3.0 this integration includes signed software for the agent and display service. Install the Marketplace update first, then use the tablet's **Tablet software** update entity when a newer version is available. The tablet verifies the package and checks the local connection before saving the new version. The original dashboard, update broker and Alpine itself stay separate. This release does not reflash tablets.

The clock delay and screen-off delay are seconds from last activity. Zero disables that stage. The brightness limit caps the active and idle levels. Home Assistant restores these four settings on reconnect. Reboot is disabled by default. Save pending diskless changes before using it.

## Dependencies

QR decoding runs locally with [jsQR](https://github.com/cozmo/jsQR), distributed under Apache 2.0. Its license is in custom_components/ha_kiosk/jsQR.LICENSE.txt.

## Reliability in 0.4.0

Update the integration, restart Home Assistant when prompted, then install Tablet software.
Open Dashboard health in the device diagnostics to see the eight most recent monitor events.
The list and restart count reset with the display service. Browser memory sums resident
pages across WebKit or Chromium processes, so shared pages can be counted more than once.

- An older dashboard reports stream connectivity. Only dashboards sending the optional
  local heartbeat can detect a stalled JavaScript event loop while the stream stays open.
- The monitor tries a reload before requesting a browser restart. It waits for inactivity
  and avoids recovery while the screen is off or software is installing. At most two
  automatic restarts per hour are requested per monitor session.
- Low memory recovery requires both under 96 MiB available and over 384 MiB browser RSS.
- After sustained loss of wireless carrier, the monitor asks wpa_supplicant to reassociate
  only if it reports DISCONNECTED. It leaves connected radios alone.
- Battery charge limit appears only with a supported writable Linux end threshold.
  No threshold changes until you configure a value. Do not set a limit below an existing
  start threshold. Restore the original limit before removing the integration.

The managed dashboard extension includes a heartbeat from 0.5.0 onward. Boot verification
still requires a compatible broker on diskless installations.

## Manage a dashboard in 0.5.0

Update both components first. Under Settings → Devices & services → HA Kiosk, open
Configure for the tablet. Select a name, up to seven lights, fans, switches or input
booleans in display order, and optional temperature, humidity, weather and climate
entities. Saving changes reloads the built-in dashboard and can interrupt an active view.

- Selected controls replace the default room’s fixture row. Blank slots collapse in order.
  Leave the whole row empty to inherit the original controls. Other room tabs stay intact.
- Room temperature and humidity apply to the default room. Weather and thermostat
  selections apply across rooms. The dashboard account needs access to each entity.
- Restore original dashboard settings removes these overrides without changing display
  settings or the local configuration file.
- Home Assistant saves confirmed options and sends them on reconnect. The tablet keeps a
  runtime cache through connection loss and service restarts. A diskless cold boot falls
  back to the built-in layout until Home Assistant reconnects.
- Dashboard configuration shows local, managed, external or incompatible. Only the
  built-in dashboard supports managed settings. External pages stay unchanged.
- Signed tablet updates carry the generic extension inside the display service. The
  existing dashboard still uses its local Home Assistant credentials.
