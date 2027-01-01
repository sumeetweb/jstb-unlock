# JHS D200 v2 — Android 9 → Android 11.3.46 Upgrade Guide (Human)

## Result

| Item | Before | After |
|---|---|---|
| Box sticker | **JHS D200 v2** | JHS D200 v2 |
| Model / device | `JHSD200` / `franklin` | `JHSD200` / `franklin` |
| Serial | `<STB_SERIAL>` | `<STB_SERIAL>` |
| Android | **9 (API 28)** | **11 (API 30)** |
| Build | `STB-JHSD200-R2.4.5-24April2020` | `STB-JHSD200-11.3.46` |
| Build fingerprint | `Jio/franklin/franklin:9/2.4.5/20200424:user/dev-keys` | `Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys` |
| Build incremental | `20200424` | `20260917` |
| Security patch | `2018-08-05` | `2024-06-01` |
| Kernel | `4.9.113` armv7l | Android 11 kernel (flashed in OTA) |
| Partition scheme | non-dynamic (`/system`, `/vendor`, `/product`, `/odm` as separate eMMC partitions) | dynamic via `super` + `odm_ext` |

The upgrade used the official full block OTA for the **JHS D200 v2 (DIN995)** platform, package code **B002D_346**, firmware version **11.3.46**.

---

## 1. Saved firmware file

The exact upgrade package is saved in this repository at:

```
firmware\qdOdPlaXso.zip
```

| Property | Value |
|---|---|
| Original URL | `http://fota.slv.kai.jiophone.net/BHTS/DIN995/B002D_346/qdOdPlaXso.zip` |
| Package code | `B002D_346` |
| Size | `792,359,990` bytes (~755.7 MiB) |
| MD5 | `9ec379df1a064a7ea757ab9450a036ea` |
| SHA-256 | `e442afb93d36008cc69434e3e54b79d84c49fa37b4cd269aa90d45a755d786c6` |
| `post-build` | `Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys` |
| `post-sdk-level` | `30` |
| `post-security-patch-level` | `2024-06-01` |
| `pre-device` | `franklin` |
| `ota-type` | `BLOCK` |
| OTA signing cert | Bluebank release key (`META-INF/com/android/otacert`) |
| Cert SHA-256 prefix | `ab05b81e65defb62d066b4e1` — **matched** device `/system/etc/security/otacerts.zip` |

Checksums are also in `firmware\qdOdPlaXso.zip.sha256`.

Verify before using:
```powershell
Get-FileHash firmware\qdOdPlaXso.zip -Algorithm SHA256
Get-FileHash firmware\qdOdPlaXso.zip -Algorithm MD5
```

**Warning:** This is a cross-version full OTA that migrates the box from a non-dynamic Android 9 partition layout to Android 11 dynamic partitions. Do **not** power off or disconnect the box while it is flashing. A failed mid-migration flash can bootloop or hard-brick the box. There is no root/ADB partition-level backup on a stock Android 9 build.

Do **not** flash `B002D_346` onto a `JHS D200 v1` (Android 9 Droidlogic 5.7.1 line) or a different model; confirm the box sticker says **JHS D200 v2** and that the box reports `ro.product.device=franklin`.

---

## 2. Initial state on arrival

The new unit arrived on an old factory Android 9 build:

```
ro.product.model=JHSD200
ro.product.device=franklin
ro.product.manufacturer=Droidlogic
ro.product.brand=Jio
ro.build.version.release=9
ro.build.version.sdk=28
ro.build.display.id=STB-JHSD200-R2.4.5-24April2020
ro.build.fingerprint=Jio/franklin/franklin:9/2.4.5/20200424:user/dev-keys
ro.build.version.incremental=20200424
ro.build.version.security_patch=2018-08-05
ro.board.platform=amlogic
ro.boot.hardware=amlogic
uname -a: Linux localhost 4.9.113 #1 SMP PREEMPT Sat Apr 25 00:03:46 UTC 2020 armv7l
```

`/dev/block/by-name` contained separate `system`, `vendor`, `product`, `odm` partitions; **no** `/dev/block/super`, `/dev/block/oem`, or `/dev/block/odm_ext` yet. That is expected for the Android 11 OTA's staged migration path.

---

## 3. Unlock ADB over the Ethernet lab (Android 9)

1. Connect PC Ethernet port to the STB Ethernet port.
2. Run `UNLOCK_ADB_ETHERNET.bat` (accept UAC) and choose **Option 1** (Universal Auto-Detect, `mock_acs_universal.py`, offline standalone).
3. Let the script assign PC address `192.168.50.1/24`, start DHCP/DNS/NTP captive lab, and start the mock ACS on ports `7443`, `7547`, `8080`, `8443`, `9443`.
4. **Cold power-cycle the STB** (unplug 12 V, wait 5 s, replug).
5. On boot, the STB contacts `192.168.50.1:8443` (TLS with forged trust chain). The mock ACS answered the TR-069 Inform and injected:
   - `Device.JioSTB.USB.USBDebugging = true`
   - `Device.JioSTB.USB.DebugValidityDate = 2037-12-31T23:59:59.000Z`
   - `Device.JioSTB.FOTA.Disable = true` → SOAP Fault 9005 (`Invalid parameter name`) on this model, normal and ignored.
6. The STB accepted `USBDebugging=true`; log showed `ADB IS FULLY UNLOCKED!`. ADB appeared at `192.168.50.2:5555`.
7. On the TV, approve the **"Allow USB debugging?"** prompt with **"Always allow from this computer"** → **OK**.
8. Verify:
   ```powershell
   .\adb.exe connect 192.168.50.2:5555
   .\adb.exe devices -l
   .\adb.exe -s 192.168.50.2:5555 shell getprop ro.build.display.id
   ```
   It must show `device` (not `unauthorized`).

At this point a 1-click post-ADB setup (`1CLICK_POST_ADB_SETUP.bat`, arbitrary launcher) was optionally run on Android 9. That installed utilities and saved `device_credentials.json` for this serial. Most of that user data survived the upgrade.

---

## 4. Why we did not use fastboot / `adb sideload`

We tested the normal manual routes first and ruled them out:

- **No USB ADB interface:** plugging a USB cable PC↔STB did not enumerate any Android/Amlogic/ADB device on Windows (only the laptop's own webcam, Bluetooth/Wi-Fi combo and HID device). The STB USB-A port is host-only (or the cable is charge-only). No `adb devices` USB transport appeared.
- **`adb reboot sideload` blocked:** running it over network ADB on this `user` build returned:
  `'adb root' is required for 'adb reboot sideload'.`
  The Android 9 build has `ro.debuggable=0`, `ro.secure=1`, and no `su`, so `adb root`/recovery sideload was unavailable.
- **Direct Jio ACS query unavailable:** `acs.oss.jio.com` resolved to `49.40.8.93` (and IPv6 `2405:200:1601:c0e1:49:40:8:93`) but TCP 8443 timed out from this non-Jio ISP. The hardcoded `49.40.134.113` in `query_acs_direct.py` also timed out.

So we used the stock **UpdateService** app's built-in external-storage update path, entirely over network ADB. This runs as `android.uid.system` and has the signature `android.permission.RECOVERY` needed to call `RecoverySystem.installPackage()`.

---

## 5. How the stock UpdateService path works (verified by decompile)

APK pulled from `/system/priv-app/UpdateService/UpdateService.apk`:

- `BootReceiver` on `BOOT_COMPLETED` starts `UpdateService` foreground service.
- `UpdateManager` registers a runtime receiver for:
  - `android.intent.action.MEDIA_MOUNTED` (data scheme `file`)
  - `ota_rcu_upgrade_service`
- On `MEDIA_MOUNTED`, it takes `intent.getData().getPath()` and looks for:
  ```
  <mount-path>/forced_update.zip
  ```
- If found it:
  1. Logs `Copying archive ..` / toast `Copying update archive from external storage...`
  2. Copies the file to `/cache/recovery/update.zip` using a 1 KB-buffered copy loop
  3. Logs `Done, applying update`
  4. Waits 5 seconds
  5. Calls `RecoverySystem.installPackage(context, new File("/cache/recovery/update.zip"))`
- `RecoverySystem.installPackage()` writes the recovery command and reboots into recovery, where the package's own `update-binary` / `updater-script` performs the partition migration.

---

## 6. Flash procedure used (exact commands)

Connection target over Ethernet lab: `192.168.50.2:5555`.

### 6.1 Enable and start the stock UpdateService

We had earlier disabled it during debloat. Re-enable it temporarily:
```powershell
.\adb.exe -s 192.168.50.2:5555 shell pm enable com.iwedia.updateservice
.\adb.exe -s 192.168.50.2:5555 shell dumpsys package com.iwedia.updateservice | Select-String "User 0"
.\adb.exe -s 192.168.50.2:5555 shell am startservice -n com.iwedia.updateservice/.UpdateService -a com.iwedia.updateservice.UpdateService.START_SERVICE
```
Confirmed running as foreground:
`ProcessRecord{... com.iwedia.updateservice/1000} isForeground=true`.

### 6.2 Stage the firmware on internal storage

Free space before staging: `/data` 2.0 GB free, `/cache` 1.0 GB free. The 792 MB zip fits in both.

```powershell
.\adb.exe -s 192.168.50.2:5555 push "firmware\qdOdPlaXso.zip" "/storage/emulated/0/forced_update.zip"
.\adb.exe -s 192.168.50.2:5555 shell "ls -l /storage/emulated/0/forced_update.zip; md5sum /storage/emulated/0/forced_update.zip"
```
Expected on device:
- size `792359990`
- MD5 `9ec379df1a064a7ea757ab9450a036ea` (matched host)

### 6.3 Trigger the `MEDIA_MOUNTED` broadcast safely

Shell UID 2000 is **not allowed** to send `android.intent.action.MEDIA_MOUNTED` directly:
`Security exception: Permission Denial: not allowed to send broadcast ... uid=2000`.

Instead, use Android's volume manager to genuinely unmount/remount emulated storage, which makes `vold`/framework emit the real broadcast with data path `file:///storage/emulated/0`:

```powershell
.\adb.exe -s 192.168.50.2:5555 shell "logcat -c"
.\adb.exe -s 192.168.50.2:5555 shell "sm unmount emulated"
Start-Sleep -Seconds 3
.\adb.exe -s 192.168.50.2:5555 shell "sm mount emulated"
```
`sm mount emulated` takes ~10 s while FUSE spins up, then logs:
`MediaScannerReceiver: action: android.intent.action.MEDIA_MOUNTED path: /storage/emulated/0`.

The UpdateService receiver fired and looked for `/storage/emulated/0/forced_update.zip`.

### 6.4 Observed flash timeline

- `20:20:36` — `UpdateServiceUpdateManager: Copying archive ..`
- `20:21:16` — `UpdateServiceUpdateManager: Done, applying update` (copy took ~37–40 s because of the 1 KB Java buffer)
- `20:21:25` — ADB disconnected (device rebooted into recovery)
- `20:25:32` — ADB port 5555 returned; device was on Android 11:
  ```
  Android version: 11
  Build: STB-JHSD200-11.3.46
  Model: JHSD200
  Serial: <STB_SERIAL>
  ```
Total recovery/flash time ~4 minutes.

### 6.5 What the OTA updater-script did

From `META-INF/com/google/android/updater-script`:

- When `ota_zip_check() == "1"` (staged migration path):
  - copies `dt.img` → `/cache/recovery/dtb.img` and `recovery.img` → `/cache/recovery/recovery.img`
  - sets bootloader env `upgrade_step=3`
  - writes `bootloader.img` via `write_bootloader_image(...)`
  - sets `recovery_from_flash=defenv_reserv;saveenv;reset`
  - writes dtb and recovery → `/dev/block/recovery`
  - `reboot_recovery()`
- Normal branch after reboot into new recovery:
  - formats `/dev/block/metadata` as ext4 `/metadata`
  - writes `super_empty_all.img` → `/dev/block/super`
  - `update_dynamic_partitions(dynamic_partitions_op_list)` creates group `amlogic_dynamic_partitions` (1,837,105,152 bytes) and partitions:
    - `system` 1,265,491,968 bytes
    - `vendor` 203,067,392 bytes
    - `product` 217,030,656 bytes
    - `odm` 954,368 bytes
  - patches `system`, `vendor`, `product`, `odm`, `odm_ext` from `*.new.dat.br` + transfer lists
  - writes `boot.img`, `logo.img`, `dtbo.img`, `dt.img`, `vbmeta.img`, `bootloader.img`, and (if `get_update_stage()==2`) `oem.img`
  - sets `upgrade_step=1` and `force_auto_update=false`.

Package content listing:
`boot.img`, `bootloader.img`, `recovery.img`, `dt.img`, `dtbo.img`, `logo.img`, `vbmeta.img`, `oem.img`, `super_empty_all.img`, `dynamic_partitions_op_list`, `system/vendor/product/odm/odm_ext.new.dat.br`, transfer lists, `update-binary`, `updater-script`, `metadata`, `otacert`.

---

## 7. Verification immediately after upgrade

```powershell
.\adb.exe connect 192.168.50.2:5555
.\adb.exe -s 192.168.50.2:5555 shell "getprop ro.product.model; getprop ro.product.device; getprop ro.build.version.release; getprop ro.build.version.sdk; getprop ro.build.display.id; getprop ro.build.fingerprint; getprop ro.serialno; getprop ro.acsdata"
```
Observed:
```
JHSD200
franklin
11
30
STB-JHSD200-11.3.46
Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys
<STB_SERIAL>
<RO_ACSDATA>
```

User data survived (sideloaded APKs, accessibility list, dark mode etc.), but:
- Default Home had been cleared → `ResolverActivity` was resolving Home. This made the remote appear dead because `com.jio.controlcentre`/`com.jio.profileutility` held focus and dropped keys as `Unhandled key`.
- OTA packages were back / enabled; `com.iwedia.updateservice` was enabled from the flash trigger.
- The stock Jio launcher remained uninstalled for user 0.

Fix: re-ran the 1-click post-ADB setup with choice **1 (Full Setup)** and launcher **2 (Monet)**. Note: when automating `post_adb_setup.py` via stdin/file redirect was attempted, `adb shell` subprocesses inherited and consumed stdin causing `EOFError: Aborted`; it was run via a small Python wrapper that monkeypatches `builtins.input` to return `["1", "2", "", ...]`. After that, Monet was set as default Home and focused, and remote key events flowed to `com.klevico.monet/.HomeActivity`.

---

## 8. Hardening applied after Android 11

### 8.1 OTA hard freeze (`pm uninstall --user 0`, survives cold boot better than `pm disable-user`)
```powershell
foreach ($p in 'com.iwedia.updateservice','com.iwedia.httpupdate','com.iwedia.pvodupdateservice','com.iwedia.updatercuotaservice','com.rjil.jio.stb.commandreceiver') {
    .\adb.exe -s <STB_WIFI_IP>:5555 shell "pm uninstall --user 0 $p"
}
```
- Verified `User 0: ... installed=false` for all five.
- **Kept enabled:** `com.jio.tr069client` (reopens ADB port 5555 on cold boot), `com.jio.store` initially (later disabled at user request), `com.media.jio.sso.stb` (OTT login).
- Reversible with `cmd package install-existing <pkg>`.

### 8.2 JioStore disabled and its apps removed
Identified JioStore-installed apps by:
```powershell
.\adb.exe -s <STB_WIFI_IP>:5555 shell 'for p in $(pm list packages -3 | cut -d: -f2); do if dumpsys package $p | grep -q "installerPackageName=com.jio.store"; then echo $p; fi; done'
```
Removed all 28 with `pm uninstall <pkg>` (JioTV, SonyLIV, Zee5, Hotstar, Voot, JioCinema/ondemand, JioGames, JioSaavn/Beats, Prime Video, MX Player, JioWeb, tutorials/recipes/News18, etc.). Then disabled JioStore:
```powershell
.\adb.exe -s <STB_WIFI_IP>:5555 shell pm uninstall --user 0 com.jio.store
```

### 8.3 Projectivy removed; Monet remains default
```powershell
.\adb.exe -s <STB_WIFI_IP>:5555 shell pm uninstall com.spocky.projengmenu
.\adb.exe -s <STB_WIFI_IP>:5555 shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME
```
Returns `com.klevico.monet/.HomeActivity`.

### 8.4 Allow all apps to install APKs
```powershell
.\adb.exe -s <STB_WIFI_IP>:5555 shell 'for p in $(pm list packages | cut -d: -f2); do appops set $p REQUEST_INSTALL_PACKAGES allow 2>/dev/null; done; settings put global install_non_market_apps 1'
```
Verified `REQUEST_INSTALL_PACKAGES: allow` for TV Bro, Aptoide TV, OpenShelf, TVHome, Shevery, Monet, Settings shortcuts, etc.

---

## 9. Wi-Fi issue and fix

After the upgrade Wi-Fi hardware existed (`wlan0`, `wificond`, `wpa_supplicant`, HAL `rtl8822cs`, region IN) but Settings could not connect; scans returned timeouts:
`E/WifiThreadRunner: WifiThreadRunner.call() timed out!`
and `cmd wifi status` showed Wi-Fi enabled/not connected; toggling Wi-Fi didn't help because the same worker thread was blocked. A **reboot** (`adb reboot`) re-initialized HAL/wpa_supplicant cleanly; after boot Wi-Fi scans returned networks and the box connected to `<YOUR_WIFI_SSID>` (5 GHz, RSSI -50, 526 Mbps).
Result:
- `wlan0`: `<STB_WIFI_IP>/24`, gateway/DNS `<ROUTER_IP>` (DHCP from home router)
- Android validated Wi-Fi as active default network; ping `8.8.8.8` OK.
- Ethernet lab address `192.168.50.2/24` was **DHCP from the PC lab**, not static on the STB. The PC's Ethernet adapter `192.168.50.1/24` was the only static side.

---

## 10. Teardown / cleanup

1. Stop all lab services:
   - Double-click `STOP_ALL_LABS.bat` (UAC) — or elevated:
     `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop-labs.ps1`
   - Kills Python lab processes on ports `53,67,80,443,7443,7547,8080,8443,9443`, removes `LocalLab*` firewall rules, restarts `w32time` if possible.
2. If `w32time` remains stopped/Disabled (the Ethernet lab script sets StartupType Disabled), fix it:
   ```powershell
   Set-Service w32time -StartupType Manual
   Start-Service w32time
   ```
3. Restore PC Ethernet adapter from lab static config to DHCP:
   ```powershell
   netsh interface ip set address name="Ethernet" source=dhcp
   netsh interface ip set dns name="Ethernet" source=dhcp
   ```
   (Removes static `192.168.50.1`, `8.8.8.8`, `142.250.190.46`, `49.44.112.10`.)
4. Unplug lab Ethernet from STB.
5. Connect ADB over Wi-Fi:
   ```powershell
   .\adb.exe kill-server
   .\adb.exe start-server
   .\adb.exe connect <STB_WIFI_IP>:5555
   .\adb.exe devices -l
   ```
   Use `adb disconnect 192.168.50.2:5555` if an offline Ethernet transport lingers.

---

## 11. Quick troubleshooting reference

| Symptom | Cause | Fix |
|---|---|---|
| `failed to authenticate` / `unauthorized` | TV prompt not approved | Approve **Allow USB debugging?** with **Always allow**; don't repeatedly disconnect (dismisses dialog); cold power cycle to re-arm; toggle USB debugging off/on under Settings → Developer options |
| `'adb root' is required for 'adb reboot sideload'` | `ro.debuggable=0` user build, no root | Use UpdateService `forced_update.zip` path instead |
| No USB device enumerated | STB USB-A is host-only / charge-only cable | Use network ADB; no USB flashing route |
| `Permission Denial: not allowed to send broadcast MEDIA_MOUNTED` | Protected broadcast, shell UID | Use `sm unmount emulated` then `sm mount emulated` |
| UpdateService doesn't react | Package disabled or service not running | `pm enable com.iwedia.updateservice`; `am startservice -n com.iwedia.updateservice/.UpdateService -a com.iwedia.updateservice.UpdateService.START_SERVICE` |
| No `forced_update.zip` found | Wrong mount path / not at `/storage/emulated/0` | Push exact name `forced_update.zip`; verify MD5 |
| Remote appears dead | No default Home (`ResolverActivity`) / Jio overlay holds focus | Set Monet: `cmd package set-home-activity com.klevico.monet/.HomeActivity`; `am start -n com.klevico.monet/.HomeActivity` |
| Wi-Fi scans time out (`WifiThreadRunner.call() timed out`) | Wi-Fi worker thread wedged | Reboot STB (`adb reboot`), wait ~30–40 s, connect |
| Post-ADB setup `[!] Aborted.` with piped input | `adb shell` subprocess consumes stdin | Run interactively or monkeypatch `builtins.input` in a wrapper |
| ACS timeout `49.40.134.113:8443` | Not on a Jio ISP / stale IP | Use catalog firmware URL; direct ACS only from Jio network |
| `STOP_ALL_LABS` leaves w32time stopped | Lab set `w32time` StartupType Disabled | `Set-Service w32time -StartupType Manual; Start-Service w32time` |

---

## 12. Final verified state

- Android 11, build `STB-JHSD200-11.3.46`, model `JHSD200`/`franklin`, serial `<STB_SERIAL>`
- Monet Launcher default Home, Projectivy removed
- OTA packages hard-frozen via `pm uninstall --user 0`
- JioStore disabled and all 28 JioStore-installed apps removed
- All packages granted `REQUEST_INSTALL_PACKAGES=allow`
- Wi-Fi connected to `<YOUR_WIFI_SSID>`, IP `<STB_WIFI_IP>`, ADB over Wi-Fi only
- Lab stopped; PC Ethernet restored to DHCP; `w32time` running
