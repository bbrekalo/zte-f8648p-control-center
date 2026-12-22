# ZTE F8648P Control Center

[![License: GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)

A native Windows desktop app for monitoring and managing a ZTE ZXHN F8648P home network. See which devices are active, follow bandwidth usage over time, inspect mesh connections and check fiber and Ethernet health.

**Independent community project.** This software is unofficial and is not affiliated with or endorsed by ZTE.

> **Compatibility** — Tested on the F8648P with firmware `V2.0.12P9N5H`. ISP customizations, firmware revisions and account permissions can affect available functions. Other router models are untested.

## Screenshots

All seven tabs are shown with simulated data. Select any screenshot to view it at full size.

### Monitor

[![Monitor showing a demo laptop’s download and upload graph alongside observed destinations](docs/screenshots/monitor.png)](docs/screenshots/monitor.png)

| Devices | Topology |
| --- | --- |
| [![Devices with signal quality, link speed and trust status](docs/screenshots/devices.png)](docs/screenshots/devices.png) | [![Topology tree grouping devices by router and mesh node](docs/screenshots/topology.png)](docs/screenshots/topology.png) |
| **History** | **Router** |
| [![History of received and sent data by device](docs/screenshots/history.png)](docs/screenshots/history.png) | [![Router health trends, optical readings and Ethernet port statistics](docs/screenshots/router.png)](docs/screenshots/router.png) |
| **Events** | **Settings** |
| [![Events showing device arrivals, departures and IP changes](docs/screenshots/events.png)](docs/screenshots/events.png) | [![Settings for sign-in, notifications, access controls and storage](docs/screenshots/settings.png)](docs/screenshots/settings.png) |

## Quick start

1. Install [Python for Windows](https://www.python.org/downloads/windows/) with the Python launcher. Development and testing use Python 3.14.
2. Install [Wireshark](https://www.wireshark.org/download.html) in the default Windows location with TShark, dumpcap and Npcap.
3. [Download the source ZIP](https://github.com/bbrekalo/zte-f8648p-control-center/archive/refs/heads/main.zip) and extract it, or clone [the repository](https://github.com/bbrekalo/zte-f8648p-control-center).
4. Open PowerShell in the extracted project directory and run the following command.

```powershell
py -m pip install -r requirements.txt
```

5. Double-click **ZTE F8648P Control Center.cmd**. Enter the private IPv4 address and credentials for a router you administer.

The desktop interface runs locally. The router uses HTTP, so connect only over a trusted network. **Router rates** cover clients reported by the F8648P. **Live capture** shows only packets visible to the selected adapter. Full destination visibility across other devices generally requires a mirrored network feed.

## Sign-in and local data

- **Remember IP, username and password on this PC** is optional. Windows DPAPI encrypts all three fields for the current Windows account in `login.dpapi`. A successful sign-in with this option unchecked clears saved credentials.
- Use **Settings → Change sign-in** to switch routers or accounts. **Forget saved sign-in** keeps the current session connected. To force a fresh prompt from PowerShell, run `& ".\ZTE F8648P Control Center.cmd" --reset`.
- Data files live in `%LOCALAPPDATA%\ZTE F8648P Control Center\`. History and device metadata are shared across sign-ins on the same Windows account. They can contain identifying information. Do not publish this directory.
- **Upgrading** — Close the previous version before launching the new one. On first launch the app moves existing history, device names, vendor cache and encrypted sign-in into the new directory. Older password-only profiles require a fresh sign-in.
- Pause freezes the view while collection continues. Close the window to stop polling and capture.

## Reading the dashboard

Click a Rate or Bytes column to sort low to high. Click again to reverse. Sorting persists across live updates. Toggle the colored rate buttons to isolate a graph series.

* **Router** mode polls about every 3–5 seconds. For clients with Wi-Fi counters, it calculates rates from successive samples (access point TX as client download, RX as upload). Where counters are missing or reset it uses topology estimates which can repeat for about 30 seconds. Local transfers may count at both ends. Green means a nonzero rate.
* Live mode samples visible packets every second. The client table always shows router rates. Click a device to filter the chart and peers. Press Escape to clear. Changing adapters clears the chart and peer list.
* Peers include inbound traffic and multicast. Groups use local IP, remote IP, remote port and transport. The time filter applies to last activity. Bytes accumulate until five minutes of inactivity or eviction at 5,000 groups. TLS names and reverse DNS are approximate. Double-click to copy a name or address. No URL paths or browser history are collected.
* Attribution uses the network of the local adapter matching the entered router IP, falling back to a /24 subnet if no matching adapter is found. Known client IPv6 addresses are also included. Router management HTTP is excluded. No packet files are saved. The graph holds up to 900 samples in memory.

## Navigation

* **Monitor** shows traffic rates, a time graph and the destinations visible on the selected interface.
* **Devices** shows the known inventory, connection quality, SNR, band and speed. Signal labels are approximate. Select a row to trust it. Trusted devices still appear in the event log. Right-click for actions.
* **Topology** groups clients by their reported parent. Expand or collapse branches and double-click a client to inspect it in Monitor.
* **History** groups usage by device or time period. SQLite stores minute totals in `history.sqlite3`. Values include LAN traffic. Filtering is by local time. No usage is reconstructed while the app is closed.
* **Router** shows CPU cores, RAM, optical readings, uptime and port counters. IF identifiers are the firmware's Ethernet identifiers. Trends use the most recent 60 recorded minute samples. A partial response means the optical endpoint reported an error alongside readings.
* **Events** records initial observations, arrivals, IP changes and departures after an eight-second grace period. A quiet first inventory avoids a notification burst. A new randomized MAC can appear as a new device. Windows notification settings can suppress banners.
* **Settings** toggles notifications, manages reservations and access rules, and clears stored traffic, events and diagnostics. Names and trust survive clearing. Logs stay local until cleared.
* To create a reservation, right-click an online client and reserve its current address. To schedule internet restrictions, choose weekdays and a same-day time interval in router time. No overlapping rules for the same client are created. Use the block list to remove a schedule.

## Whole-network coverage

The user menus on V2.0.12P9N5H exposed topology, ping, traceroute and service simulation, but no mirror or flow export. Ask the ISP whether LAN-side mirroring including both Wi-Fi radios and mesh clients before NAT is available. If enabled, connect the mirror output to a dedicated Ethernet adapter and select it in the adapter menu.

An alternative is a managed switch between the F8648P and all clients, with separate access points for Wi-Fi. Mirror both directions of the router-facing switch port to the dedicated capture adapter. Devices connected directly to the F8648P bypass that switch. This covers internet traffic traversing the uplink, not local traffic switched entirely inside an access point. Verify with a known connection from each wired and Wi-Fi segment.

## Automatic device identification

At startup and on each router poll, the app checks connected MAC addresses against saved results and DHCP information. It listens continuously for mDNS TXT records, DHCP client messages and SSDP announcements on the selected adapter. A UPnP device description is requested only from an advertised HTTP URL on the matching client IP, without redirects. Devices that stay silent or whose broadcasts are isolated may never supply a model.

Select a client to see the strongest saved result and its source. Advertised names and device families are clues, not verified model numbers. Custom names override automatic display names. Double-click to edit or clear an alias. When no name is available the app tries local reverse lookup, then the MAC vendor and last four MAC digits.

`devices.json` stores the best name per MAC with source, confidence rank and timestamp. It persists until removed. Close the app before clearing the file. MAC randomization can result in a new identity. Aliases and the IEEE MA-L cache are saved separately as `aliases.json` and `oui.json`.

## Router access controls

Right-click an online client to block Wi-Fi or internet access. Check the name, IP and MAC in the confirmation. Cancel is the default. Local adapter addresses are protected.

* Wi-Fi uses the F8648P deny list on SSID1 and SSID5. It enables deny-list mode if disabled and leaves that mode enabled when rules are removed. Existing allow lists and dormant entries prevent automatic activation. Enforcement by mesh access points depends on the router.
* Internet access uses the router's everyday 00:00–23:59 parental-control schedule. LAN access can continue. A device using another MAC may appear as a different client.
* Block list reads router rules on demand, including rules created outside the app. Select one row and confirm Unblock selected rule. Remove both band entries to undo a two-band Wi-Fi block. Refresh after errors because router updates are separate operations. The list verifies rule storage, not packet enforcement.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The launcher closes immediately | Run `py control_center.pyw` from PowerShell to see startup errors. Check the dependencies above. |
| Sign-in fails | Check the router address, account permissions and firmware compatibility. |
| No destination data | Confirm Npcap is installed, check the selected network adapter and verify capture permissions. |
| A router change fails | Refresh the relevant rule list and check the router interface for partial changes before retrying. |

## Development

Run the offline suite on Windows with `py -m unittest discover`. It covers credential storage, migration, discovery, telemetry and simulated router rule changes. The GitHub Actions workflow runs these tests without router access.

For live checks, close the app and run `py test_ui.py` and `py test_pages.py` separately. These open the desktop app and require a compatible router login. The tests read live data. Network-wide enforcement of access rules and reservations has not been verified on live devices.

When reporting a problem, include your firmware version and reproduction steps. Remove credentials, IP and MAC addresses, device names and serial numbers from logs or screenshots before sharing them.

## License

ZTE F8648P Control Center is free software licensed under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). You may use, modify and redistribute it under those terms. The software comes without warranty, to the extent permitted by law.

Third-party dependencies retain their own licenses. Wireshark and Npcap are installed separately and are not included in the source archive.
