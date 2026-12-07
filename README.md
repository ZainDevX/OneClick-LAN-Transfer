<div align="center">

<br/>

<img src="assets/logo.svg" alt="OneClick LAN Transfer Logo" width="120" height="120" />

<h1>OneClick LAN Transfer</h1>

<p><strong>Direct, offline, Gigabit-speed file transfers between two Windows PCs over a single Ethernet cable.</strong><br/>
No Windows passwords. No SMB sharing headaches. No internet or cloud required.</p>

<br/>

<a href="https://github.com/ZainDevX/OneClick-LAN-Transfer/releases/latest/download/OneClickLAN-win64.zip">
  <img src="assets/download-button.svg" alt="Download OneClick LAN Transfer for Windows" width="320" />
</a>

<p>
  <sub>
    Unpack <code>OneClickLAN-win64.zip</code> and run <code>OneClickLAN\OneClickLAN.exe</code> · Keep the <code>_internal</code> folder next to the <code>.exe</code> · <a href="https://github.com/ZainDevX/OneClick-LAN-Transfer/releases">All Releases</a>
  </sub>
</p>

<p>
  <a href="https://github.com/ZainDevX/OneClick-LAN-Transfer/releases/latest"><img src="https://img.shields.io/github/v/release/ZainDevX/OneClick-LAN-Transfer?label=Release&color=00754A&style=flat-square" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(64--bit)-1E3932?style=flat-square&logo=windows" alt="Windows 10/11 64-bit" />
  <img src="https://img.shields.io/badge/Security-TLS%201.2%2B%20%26%20HMAC--SHA256-006241?style=flat-square" alt="TLS 1.2+ and HMAC-SHA256" />
  <img src="https://img.shields.io/badge/Integrity-SHA--256%20Verified-2C6A56?style=flat-square" alt="SHA-256 Verified" />
  <img src="https://img.shields.io/badge/Runtime-Portable%20(No%20Python%20Needed)-1E3932?style=flat-square" alt="Portable No Python Required" />
</p>

<p>
  <a href="#quick-start">Quick Start</a> •
  <a href="#key-features">Features</a> •
  <a href="#step-by-step-guide">Usage Guide</a> •
  <a href="#security--networking">Security</a> •
  <a href="#troubleshooting">Troubleshooting</a> •
  <a href="#developer-guide">Developers</a>
</p>

</div>

---

## Why OneClick LAN Transfer?

Moving massive files—**100 GB+ games, disk images, ISOs, video projects, or full backups**—between two Windows PCs shouldn't require fighting Windows SMB credentials, buying huge flash drives, or waiting hours for cloud uploads.

| Method | Typical Speed | Setup Effort | Privacy & Offline | 100 GB+ Friendly |
| :--- | :---: | :---: | :---: | :---: |
| **OneClick LAN Transfer** | **~110–125 MB/s (1 Gbps)**<br/><sub>Up to 2.5 Gbps on 2.5GbE</sub> | **1 Click + 6-Digit Code** | **100% Offline & TLS Encrypted** | **Yes (Resume + SHA-256)** |
| Windows SMB File Sharing | ~100–115 MB/s | High (passwords, permissions, subnet setup) | Offline | No built-in resume |
| USB Flash Drive | ~30–150 MB/s (copy twice) | Medium (copy out, then copy in) | Offline | Limited by drive size |
| Cloud Storage | Limited by internet upload | Low | Uploaded to third-party servers | Slow & quota-limited |

---

## Key Features

- **One-Click Network Automation** — Automatically detects physical Ethernet adapters (ignoring Wi-Fi, WSL, Hyper-V, VMware, and virtual NICs), assigns static IPs (`192.168.50.1` on Host, `192.168.50.2` on Client), switches the link to the `Private` profile, and configures an isolated firewall rule.
- **Zero Windows Passwords (No SMB)** — Connects over an independent TLS 1.2+ encrypted channel authenticated with a dynamic **6-digit pairing code** and mutual **HMAC-SHA256** challenge-response. No Windows accounts, passwords, or shared folder permissions are ever touched.
- **Built for 100 GB+ Transfers** — Streams files and nested folder hierarchies in memory-efficient 2 MB chunks to saturate 1 Gbps and 2.5 Gbps Ethernet links.
- **Automatic Resume & SHA-256 Verification** — Downloads write to `.oneclick.part` files so interrupted transfers resume from the exact byte offset. Every file is verified with a **SHA-256** checksum before being finalized.
- **Safe, Non-Destructive Network Restoration** — Snapshots your original adapter configuration (DHCP/static IP, gateway, DNS) before making changes and automatically restores it when you finish or exit, removing only the app's own firewall rule.
- **Clean, Modern Desktop UI** — Built with PySide6 (Qt6) with Light and Dark themes, live link-speed warnings, real-time throughput (MB/s), and ETA tracking.

---

## Quick Start

All you need is **two Windows 10/11 PCs** and **one Cat5e/Cat6 Ethernet cable**.

1. **Download** [`OneClickLAN-win64.zip`](https://github.com/ZainDevX/OneClick-LAN-Transfer/releases/latest/download/OneClickLAN-win64.zip) on both PCs and extract it (keep the `_internal` folder next to `OneClickLAN.exe`).
2. **Connect** the two PCs directly with an Ethernet cable.
3. **Run `OneClickLAN.exe`** on both PCs and follow the 4 steps below:

```text
  HOST PC (Sender)                                      CLIENT PC (Receiver)
  ───────────────────────────────────────────────────────────────────────────────
  1. Choose "Host Mode"                                 1. Choose "Client Mode"
  2. Pick Ethernet adapter → Click "Start Host"         2. Pick Ethernet adapter → Click "Configure Network"
  3. Share files or folders; note the 6-digit code      3. Enter the 6-digit code → Click "Connect & Authenticate"
  4. Monitor live speed & progress                      4. Select files → Click "Start Download"
  ───────────────────────────────────────────────────────────────────────────────
        Transfers stream directly at ~110–125 MB/s over TLS 1.2+ with SHA-256 verification
```

> [!TIP]
> **Want full Gigabit speed (~115 MB/s)?** Make sure you use an 8-wire Cat5e/Cat6 cable and Gigabit Ethernet ports on both PCs. OneClick LAN Transfer automatically displays your negotiated link speed and warns you if the link drops to 100 Mbps (~11.5 MB/s cap).

---

## Step-by-Step Guide

### Host PC (Sender)

1. Launch **`OneClickLAN.exe`** and select **Host Mode** on the dashboard.
2. Select your physical Ethernet adapter (e.g., *Realtek PCIe GbE Family Controller*) from the dropdown.
3. Click **Start Host**:
   - The app backs up your current network settings, assigns static IP **`192.168.50.1`** (`255.255.255.0`), and opens inbound TCP port **`52428`** on the Private firewall profile.
   - A temporary **6-digit pairing code** (e.g., `748-219`) appears on screen.
4. Click **Add Files...** or **Add Folder...** to queue the files you want to send.
5. Wait for the Client PC to connect, then monitor live transfer speed, progress, and ETA.
6. When finished, click **Stop Host Service** or close the app—your original network settings and firewall rules are restored automatically.

### Client PC (Receiver)

1. Launch **`OneClickLAN.exe`** and select **Client Mode** on the dashboard.
2. Select your physical Ethernet adapter and click **Configure Network (192.168.50.2)**.
3. Verify the Host IP is **`192.168.50.1`**, type the **6-digit pairing code** shown on the Host PC, and click **Connect & Authenticate**.
4. Check the files you want to receive from the Host's file list and confirm your destination folder (defaults to `Downloads\OneClickLAN_Transfers`, with live free-space checking).
5. Click **Start Download**.
6. You can pause or resume anytime. If the cable is unplugged mid-transfer, reconnect it and start again—the app detects the partial `.oneclick.part` file and resumes right where it left off.

---

## Security & Networking

OneClick LAN Transfer operates completely independently of Windows File Sharing (SMBv2/v3):

- **Transport Encryption:** Every session generates an ephemeral **2048-bit RSA** keypair and establishes a **TLS 1.2+** encrypted socket.
- **Mutual Authentication:** Both Host and Client exchange random 32-byte nonces and prove knowledge of the 6-digit pairing code using **HMAC-SHA256**. Invalid codes are rejected immediately.
- **Zero Credential Exposure:** Windows usernames, password hashes, and NTLM/Kerberos tokens are never requested or transmitted.
- **Minimal Firewall Footprint:** Creates a single inbound Windows Firewall rule (`OneClickLAN_Direct_Transfer`) scoped strictly to TCP port `52428` on the `Private` profile, and deletes it on cleanup.
- **Non-Destructive Network Snapshots:** Before changing any adapter IP, the app saves a JSON snapshot of your DHCP state, IP address, subnet mask, gateway, and DNS servers to:
  ```text
  %LOCALAPPDATA%\OneClickLAN\backups\
  ```
  Restoring happens automatically on exit (when enabled) or anytime via **Restore Original Network Settings** in Settings or on the Dashboard.

---

## Configuration & Storage Locations

You can customize defaults directly in the **Settings** view. Preferences and logs are stored locally per user:

| Setting | Default Value | Description |
| :--- | :--- | :--- |
| `host_ip` | `192.168.50.1` | Static IP applied to the Host PC's Ethernet adapter |
| `client_ip` | `192.168.50.2` | Static IP applied to the Client PC's Ethernet adapter |
| `port` | `52428` | TCP port used for TLS authentication and streaming |
| `default_save_dir` | `%USERPROFILE%\Downloads\OneClickLAN_Transfers` | Default destination folder for downloaded files |
| `verify_sha256` | `true` | Verifies full SHA-256 hash before finalizing received files |
| `auto_restore_network` | `true` | Automatically restores original DHCP/IP settings on exit |
| `auto_retry_count` | `5` | Automatic retry attempts on transient network interruptions |
| `theme` | `dark` | UI appearance (`light` or `dark`) |

- **Settings file:** `%LOCALAPPDATA%\OneClickLAN\settings.json`
- **Network backups:** `%LOCALAPPDATA%\OneClickLAN\backups\`
- **Application logs:** `logs\oneclicklan.log`

---

## Troubleshooting

Every error dialog in OneClick LAN Transfer explains **what happened**, **why it happened**, and **how to fix it**. Quick reference for common error codes:

<details>
<summary><strong>Click to view full Error Code Reference (15 codes)</strong></summary>

<br/>

| Error Code | Title | Cause | How to Fix |
| :--- | :--- | :--- | :--- |
| `CABLE_DISCONNECTED` | Ethernet Cable Disconnected | Physical link is down on the selected adapter. | Seat the Cat5e/Cat6 cable firmly on both PCs and verify link LEDs. |
| `NO_ETHERNET_ADAPTER` | No Ethernet Adapter Found | No active physical Ethernet NIC detected. | Plug in a USB-to-Ethernet adapter or enable the NIC in Device Manager. |
| `MULTIPLE_ETHERNET_ADAPTERS` | Multiple Adapters Detected | PC has onboard LAN plus a dock or USB adapter. | Choose the specific adapter connected to the cable from the dropdown. |
| `IP_CONFLICT` | Subnet Conflict Detected | Another interface/VPN already uses `192.168.50.x`. | Disconnect the conflicting VPN or change the IPs in Settings. |
| `STATIC_IP_FAILED` | Static IP Configuration Failed | Insufficient privileges for PowerShell / `netsh`. | Approve the Administrator (UAC) prompt when configuring the network. |
| `HOST_UNREACHABLE` | Host Unreachable | Client cannot reach `192.168.50.1:52428`. | Confirm Host Mode is started and both adapters show connected. |
| `FIREWALL_BLOCKED` | Windows Firewall Blocked | Inbound traffic on port `52428` was blocked. | Allow the app in Windows Firewall or re-apply firewall rules in Settings. |
| `AUTH_FAILED` | Authentication Failed | Pairing code HMAC verification failed. | Re-enter the exact 6-digit code shown on the Host PC. |
| `INVALID_PAIRING_CODE` | Invalid Pairing Code | Code field is empty or malformed. | Enter all 6 digits displayed on the Host screen. |
| `TLS_FAILED` | TLS Handshake Failed | SSL/TLS negotiation error or dropped socket. | Restart Host Mode; check third-party antivirus SSL/HTTPS scanning. |
| `INSUFFICIENT_DISK_SPACE` | Insufficient Disk Space | Destination drive does not have enough free space. | Choose a destination folder on a drive with enough capacity. |
| `FILE_ACCESS_DENIED` | File Access Denied | Source file is locked or unreadable. | Close programs holding the file open (e.g., ISO mounters) and retry. |
| `TRANSFER_INTERRUPTED` | Transfer Interrupted | Cable unplugged or connection reset mid-stream. | Reconnect the cable and resume—partial `.oneclick.part` data is kept. |
| `HASH_MISMATCH` | SHA-256 Verification Failed | Final checksum did not match the Host's source file. | Click retry to re-stream the file safely. |
| `PORT_IN_USE` | Port Already in Use | Another process is already listening on port `52428`. | Close duplicate instances or change the TCP port in Settings. |

</details>

---

## Developer Guide

End users should download the pre-built portable ZIP from [GitHub Releases](https://github.com/ZainDevX/OneClick-LAN-Transfer/releases/latest) (no Python required). Follow these steps if you want to run, test, or build from source.

### Prerequisites

- Windows 10 or 11 (64-bit)
- Python 3.10+ (CI builds on Python 3.14)

### Run from Source

```powershell
git clone https://github.com/ZainDevX/OneClick-LAN-Transfer.git
cd OneClick-LAN-Transfer
pip install -r requirements.txt
python main.py
```

### Run the Test Suite

```powershell
python -m unittest discover tests
```

The test suite covers:
- `tests/test_authentication.py` — Pairing code format, ephemeral RSA/TLS cert generation, mutual HMAC-SHA256 handshake (valid & invalid codes)
- `tests/test_integrity.py` — Chunked SHA-256 hashing, corruption detection, byte-offset resume hashing
- `tests/test_transfer.py` — End-to-end TLS binary streaming, `.oneclick.part` resume from byte offset
- `tests/test_network.py` — Subnet mask conversion, Windows physical adapter detection/filtering, JSON backup & restore
- `tests/test_startup_and_verify.py` — Startup and verification checks

### Build the Portable Windows Executable

Run the included build script:

```cmd
build.bat
```

Or invoke PyInstaller directly:

```cmd
pyinstaller --clean OneClickLAN.spec
```

Build outputs:
- Standalone folder: `dist\OneClickLAN\OneClickLAN.exe` (keep `_internal\` alongside the `.exe`)
- Portable archive: `dist\OneClickLAN-win64.zip`

> [!NOTE]
> Every push to `main` automatically runs [`.github/workflows/release.yml`](.github/workflows/release.yml) on `windows-latest`, builds `OneClickLAN-win64.zip`, and publishes it as the latest GitHub Release.

### Project Structure

```text
OneClick-LAN-Transfer/
├── main.py                     # Application entry point
├── app/                        # Core engine & Windows networking
│   ├── adapter_detection.py    # Physical Ethernet NIC discovery & filtering
│   ├── authentication.py       # Ephemeral TLS + mutual HMAC-SHA256 pairing
│   ├── host.py / client.py     # Host server & Client receiver services
│   ├── transfer_engine.py      # High-speed chunked streaming & resume engine
│   ├── integrity.py            # SHA-256 hashing & offset verification
│   ├── network_manager.py      # Static IP assignment & JSON backup/restore
│   ├── firewall_manager.py     # Isolated Windows Firewall rule management
│   ├── permissions.py          # On-demand UAC elevation helpers
│   ├── settings_manager.py     # Persistent user settings & transfer history
│   └── error_handler.py        # Structured error codes & actionable fixes
├── ui/                         # PySide6 (Qt6) desktop interface
│   ├── dashboard.py            # Home screen (Host / Client cards & status)
│   ├── host_view.py            # Host workflow UI
│   ├── client_view.py          # Client workflow UI
│   ├── settings_view.py        # Preferences, themes & network restore
│   ├── chrome.py / styles.py   # Custom window chrome & Light/Dark themes
│   └── icons.py                # Resolution-independent painted vector icons
├── assets/                     # App icon, SVG logo & README assets
├── tests/                      # Automated unit & integration tests
├── build.bat                   # One-command Windows portable build script
└── OneClickLAN.spec            # PyInstaller specification
```
