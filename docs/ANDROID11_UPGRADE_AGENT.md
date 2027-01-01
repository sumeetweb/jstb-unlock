# Agent Protocol — JHS D200 v2: Android 9 → Android 11.3.46 Full OTA Upgrade

**Scope:** Reproducible operational runbook for an autonomous agent upgrading a **JHS D200 v2 (franklin)** from factory Android 9 (`STB-JHSD200-R2.4.5-24April2020`) to official Android 11 (`STB-JHSD200-11.3.46`) using the saved full OTA `B002D_346` (`qdOdPlaXso.zip`) and the stock `com.iwedia.updateservice` package, over network ADB only.

**Risk class:** HIGH — partition-layout migration from non-dynamic Android 9 to Android 11 `super` dynamic partitions. Interruption or wrong-variant package can brick the device. No root/partition-level backup exists on stock Android 9. Require explicit human confirmation before the trigger step.

---

## 0. Constants (do not alter)

| Key | Value |
|---|---|
| Repo root | `C:\path\to\jiostb` |
| ADB binary | `.\adb.exe` (v1.0.41 at repo root) |
| Device model / codename | `JHSD200` / `franklin` |
| Required sticker | **JHS D200 v2** |
| Tested serial | `<STB_SERIAL>` |
| Old build | `STB-JHSD200-R2.4.5-24April2020` |
| Old fingerprint | `Jio/franklin/franklin:9/2.4.5/20200424:user/dev-keys` |
| Old SDK / patched level | 28 / Android 9 |
| New build | `STB-JHSD200-11.3.46` |
| New fingerprint | `Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys` |
| New SDK | 30 / Android 11 |
| New security patch | `2024-06-01` |
| OTA package code | `B002D_346` |
| Firmware file | `firmware\qdOdPlaXso.zip` |
| Firmware URL | `http://fota.slv.kai.jiophone.net/BHTS/DIN995/B002D_346/qdOdPlaXso.zip` |
| Firmware size | `792359990` bytes |
| Firmware MD5 | `9ec379df1a064a7ea757ab9450a036ea` |
| Firmware SHA-256 | `e442afb93d36008cc69434e3e54b79d84c49fa37b4cd269aa90d45a755d786c6` |
| OTA trusted cert hash | SHA-256 starts `ab05b81e65defb62d066b4e1` (Bluebank release key) |
| Ethernet lab target | `192.168.50.2:5555` (STB DHCP from `captive_lab.py`) |
| Lab PC Ethernet IP | `192.168.50.1/24` (static, created by `scripts/start-adb-ethernet.ps1`) |
| Lab ACS script | `mock_acs_universal.py` (offline standalone, dual-cert eMudhra + RILROOTCA) |
| Post-upgrade Wi-Fi IP | DHCP — observed `<STB_WIFI_IP>/24` on `<YOUR_WIFI_SSID>` |

**Hardware/partitions in old state:** separate `/dev/block/system`, `/vendor`, `/product`, `/odm`; **no** `/dev/block/super`, `/oem`, `/odm_ext`. `ro.debuggable=0`, `ro.secure=1`, no `su`, no root. USB-A port is host-only (PC never enumerates a USB ADB device); `adb reboot sideload` fails with `'adb root' is required for 'adb reboot sideload'`.

**Do not** flash this package to any other variant (e.g., JHS D200 v1 Android 9 Droidlogic 5.7.1 line, JHSC200, JMSD200A). Confirm the sticker and `ro.product.device=franklin`.

---

## 1. Preflight gates (stop if any fail)

Run from repo root, non-admin shell is enough for read-only checks.

### 1.1 Verify firmware file identity
```powershell
$f = Get-Item firmware\qdOdPlaXso.zip
$f.Length                                                          # must be 792359990
(Get-FileHash $f.FullName -Algorithm MD5).Hash.ToLower()           # 9ec379df1a064a7ea757ab9450a036ea
(Get-FileHash $f.FullName -Algorithm SHA256).Hash.ToLower()        # e442afb9...d45a755d786c6
```
If missing, download:
```powershell
curl.exe -L --retry 3 -sS -o firmware\qdOdPlaXso.zip "http://fota.slv.kai.jiophone.net/BHTS/DIN995/B002D_346/qdOdPlaXso.zip"
```

### 1.2 Verify package metadata and signature trust
```powershell
python -c "import zipfile; z=zipfile.ZipFile(r'firmware\qdOdPlaXso.zip'); print(z.read('META-INF/com/android/metadata').decode())"
```
Expected:
```
ota-type=BLOCK
pre-device=franklin
post-build=Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys
post-sdk-level=30
post-security-patch-level=2024-06-01
```
Compare OTA cert against device trusted certs:
```powershell
.\adb.exe -s $SERIAL pull /system/etc/security/otacerts.zip "$env:TEMP\otacerts_device.zip"
python -c "import zipfile,os,hashlib; fw=zipfile.ZipFile(r'firmware\qdOdPlaXso.zip').read('META-INF/com/android/otacert'); z=zipfile.ZipFile(os.path.join(os.environ['TEMP'],'otacerts_device.zip')); print([(n, hashlib.sha256(z.read(n)).hexdigest()[:24], z.read(n).strip()==fw.strip()) for n in z.namelist()])"
```
Gate: at least one device cert must equal OTA `otacert` byte-for-byte (observed `releasekey.x509.pem`, hash prefix `ab05b81e65defb62d066b4e1`, MATCH).

### 1.3 Verify device state
```powershell
.\adb.exe devices -l
.\adb.exe -s $SERIAL shell "getprop ro.product.model; getprop ro.product.device; getprop ro.build.display.id; getprop ro.build.version.release; getprop ro.build.version.sdk; getprop ro.build.fingerprint"
```
Gate: `JHSD200`, `franklin`, old build `STB-JHSD200-R2.4.5-24April2020`, Android 9/SDK 28, fingerprint `Jio/franklin/franklin:9/2.4.5/20200424:user/dev-keys` (or confirmed compatible Android 9 state), ADB state `device`, not `unauthorized`.

### 1.4 Verify free space
```powershell
.\adb.exe -s $SERIAL shell "df -h /data /cache /storage/emulated/0"
```
Gate: `/cache` free >= ~850 MB (observed 1.0 GB free), `/data` free >= ~850 MB (observed 2.0 GB free). `/cache/recovery/update.zip` must be copied into `/cache` and entered from emulated `/data`.

### 1.5 Identify active target serial
Never assume: use `adb -s <serial>`. If both Ethernet (`192.168.50.2:5555`) and Wi-Fi transports are present, select only the intended authorized `device` transport. If `unauthorized`, stop and obtain TV approval.

---

## 2. Phase A — Unlock ADB on Android 9 (Ethernet lab)

Use when device is locked/new. If already authorized, skip to Phase B.

1. Connect PC Ethernet to STB; run elevated:
   ```powershell
   .\UNLOCK_ADB_ETHERNET.bat
   ```
   Choose `1` (Universal Auto-Detect; `mock_acs_universal.py --model universal`).
   Or directly:
   ```powershell
   Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File "C:\path\to\jiostb\scripts\start-adb-ethernet.ps1" -AcsScript mock_acs_universal.py -Model universal'
   ```
   Script: cleans stale python lab processes; disables w32time StartupType; stops SharedAccess; assigns PC `192.168.50.1/24` + aliases `8.8.8.8`, `142.250.190.46`, `49.44.112.10`; adds `LocalLab*` firewall rules; launches mock ACS on `7443/7547/8080/8443/9443` and `captive_lab.py` on UDP 53/67/123 + HTTP 80.
2. Cold power-cycle STB (unplug 5 s → replug). Confirm in `mock_acs.log`:
   - `TLS ok ... [eMudhra]`
   - `[INFORM] ... SerialNumber=<SERIAL>`
   - `SUCCESS! STB ACCEPTED Device.JioSTB.USB.USBDebugging`
   - `SUCCESS: JIO STB ADB IS FULLY UNLOCKED!`
   - `Device.JioSTB.FOTA.Disable` returns SOAP Fault 9005 (`Invalid parameter name`) — expected/normal on this schema.
3. Connect:
   ```powershell
   .\adb.exe connect 192.168.50.2:5555
   .\adb.exe devices -l
   ```
4. If `unauthorized`: TV must approve "Allow USB debugging?" → check "Always allow from this computer" → OK. Do not repeatedly disconnect/kill-server (dismisses pending dialog); hold connection and wait; cold power-cycle re-arms dialog. Key lives at `%USERPROFILE%\.android\adbkey`.
5. Optional pre-upgrade post-ADB setup may be run; it preserves user apps/accessibility across this OTA (observed), but default Home is cleared by the OTA and must be re-applied afterward. It saves `device_credentials.json` for the serial.

---

## 3. Phase B — Why only the UpdateService route is used

Do not waste time on these (tested and blocked on this unit):
- `adb reboot sideload` → `'adb root' is required for 'adb reboot sideload'.`
- `adb devices` over USB cable → no USB device enumerates (host-only port/charge cable).
- Direct ACS from non-Jio ISP → `49.40.134.113:8443` timeout; `acs.oss.jio.com` resolves `49.40.8.93`/IPv6 but TCP 8443 times out.

Use stock `com.iwedia.updateservice` (`/system/priv-app/UpdateService/UpdateService.apk`, sharedUserId `android.uid.system`, holds `android.permission.RECOVERY`):

Decompiled behavior (verified):
- `BootReceiver` on `BOOT_COMPLETED` starts foreground `UpdateService`.
- `UpdateManager` registers receiver for `android.intent.action.MEDIA_MOUNTED` (dataScheme `file`) and `ota_rcu_upgrade_service`.
- On `MEDIA_MOUNTED`, gets path via `intent.getData().getPath()`; looks for `<path>/forced_update.zip`.
- Copies it to `/cache/recovery/update.zip`, logs `Copying archive ..`, then `Done, applying update`, sleeps 5 s, calls `RecoverySystem.installPackage(context, new File("/cache/recovery/update.zip"))`.
- Note: `am broadcast -a android.intent.action.MEDIA_MOUNTED ...` from shell fails with SecurityException (protected broadcast, uid 2000). Shell cannot read/write `/cache/recovery` directly (`Permission denied`).

---

## 4. Phase C — Flash procedure

**Preconditions:** Phase 1 gates passed; human confirmed flashing risk; STB powered stably; do not power off until Android 11 boots and ADB returns.

### 4.1 Enable and start service
```powershell
$d = "192.168.50.2:5555"
.\adb.exe -s $d shell "pm enable com.iwedia.updateservice"
.\adb.exe -s $d shell "dumpsys package com.iwedia.updateservice | grep -E 'User 0:.*installed=' | head -1"
# expect enabled=1 installed=true
.\adb.exe -s $d shell "am startservice -n com.iwedia.updateservice/.UpdateService -a com.iwedia.updateservice.UpdateService.START_SERVICE"
Start-Sleep -Seconds 2
.\adb.exe -s $d shell "dumpsys activity services com.iwedia.updateservice | grep -E 'isForeground|ProcessRecord' | head -4"
```
Expected: `Starting service: Intent {...}`, service active, `isForeground=true`, process uid 1000.

### 4.2 Stage OTA as `forced_update.zip`
```powershell
.\adb.exe -s $d push "firmware\qdOdPlaXso.zip" "/storage/emulated/0/forced_update.zip"
.\adb.exe -s $d shell "ls -l /storage/emulated/0/forced_update.zip; md5sum /storage/emulated/0/forced_update.zip"
```
Expected on-device: size 792359990; md5 `9ec379df1a064a7ea757ab9450a036ea`; matches host MD5. Over 100 Mbps Ethernet push observed 9.1 MB/s (~83 s).

### 4.3 Trigger `MEDIA_MOUNTED` via volume remount
```powershell
.\adb.exe -s $d shell "logcat -c"
.\adb.exe -s $d shell "sm unmount emulated"
Start-Sleep -Seconds 3
.\adb.exe -s $d shell "sm mount emulated"
```
- `sm unmount emulated` / `sm mount emulated` succeed as shell; mount blocks ~10 s waiting for FUSE.
- This emits real `MEDIA_MOUNTED` for `file:///storage/emulated/0`.
- UpdateService copies archive; watch:
```powershell
.\adb.exe -s $d shell "logcat -d -v time | grep -iE 'UpdateService|RecoverySystem|Copying archive|Done, applying|Applying update|Error installing' | tail -20"
```
Expected log sequence:
```
D/UpdateServiceUpdateManager: Copying archive ..
...
D/UpdateServiceUpdateManager: Done, applying update
```
Observed timing: trigger `20:20:36`, `Copying archive ..` `20:20:36`, `Done, applying update` `20:21:16` (~40 s copy due 1 KB loop), ADB disconnected `20:21:25`, ADB returned `20:25:32` with Android 11.

### 4.4 Failure handling / monitoring
- If no `Copying archive ..` within ~10 s: check service is running, filename exact, path `/storage/emulated/0/forced_update.zip`, logcat for `No update archive found` / toast; re-check `sm list-volumes all` is `emulated mounted`; retry unmount/mount only if needed.
- After `Done, applying update`, device reboots into recovery. Do **not** issue commands or power-cycle. Network ADB port 5555 will be closed during recovery.
- Poll for return up to 300 s:
  ```powershell
  $deadline=(Get-Date).AddSeconds(300)
  while((Get-Date) -lt $deadline){
    try {
      $c=New-Object Net.Sockets.TcpClient; $t=$c.ConnectAsync('192.168.50.2',5555)
      if($t.Wait(600) -and $c.Connected){ $c.Close(); .\adb.exe connect 192.168.50.2:5555; $devs=.\adb.exe devices 2>&1 | Out-String; if($devs -match '192\.168\.50\.2:5555\s+device'){ break } }
      if($c){$c.Close()}
    } catch {}
    Start-Sleep -Seconds 5
  }
  ```
  If it returns `unauthorized`, TV approval may be needed; do not assume failure. If no ADB after ~10 min, inspect TV screen; do not cold-cycle during possible flash.
- Do not attempt to flash state rollback manually; no backup of old partitions exists. Recovery requires external Amlogic burn tooling not covered by this protocol.

---

## 5. Phase D — Verify Android 11 and re-apply post-ADB setup

### 5.1 Verify build
```powershell
.\adb.exe -s $d shell "getprop ro.product.model; getprop ro.product.device; getprop ro.build.version.release; getprop ro.build.version.sdk; getprop ro.build.display.id; getprop ro.build.fingerprint; getprop ro.serialno; getprop ro.acsdata"
```
Expected:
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
Post-upgrade observations to expect:
- `/storage/emulated/0/forced_update.zip` still exists unless `-` removed; remove it after verifying.
- Default Home cleared → `cmd package resolve-activity ... HOME` returns `ResolverActivity`; apps/accessibility persist; stock launcher still `installed=false` for user 0.
- OTA packages (`com.iwedia.*`) re-enabled/replaced; `com.iwedia.updateservice` enabled=1 from trigger.
- `com.jio.controlcentre`/`com.jio.profileutility` may hold focus; remote key events logged as `Unhandled key` until a Home activity is focused. This is not a broken remote.

### 5.2 Re-run 1-click setup with Monet
Prompt-aware execution (important pitfall): `post_adb_setup.py`'s `adb shell` subprocesses inherit stdin and consume piped answers, causing `EOFError` / `[!] Aborted.` when feeding stdin via pipe/redirect. Run interactively, or use a Python wrapper that monkeypatches `builtins.input`:
```python
# temp wrapper pattern
import builtins, sys
sys.path.insert(0, r"C:\path\to\jiostb")
import post_adb_setup as setup
answers = iter(["1", "2", "", "", "", ""])  # 1=Full Setup, 2=Monet
def fake_input(prompt=""):
    print(prompt, end="", flush=True)
    try: v = next(answers)
    except StopIteration: v = ""
    print(v); return v
builtins.input = fake_input
setup.main()
```
Observed result: all 13 APKs installed (`SUCCESS` each), stock launcher deactivated/uninstalled user 0, Monet default Home & resumed, dark mode `ui_night_mode=2`, animation scales `0.75`, credentials saved to `device_credentials.json`.
Verify:
```powershell
.\adb.exe -s $d shell "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME | tail -1"
.\adb.exe -s $d shell "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp' | head -2"
```
Expected `com.klevico.monet/.HomeActivity`.

### 5.3 Hard freeze OTA packages (Android 11)
Use `pm uninstall --user 0` for reboot-resistant freeze (keep APK in `/system`, reversible):
```powershell
foreach ($p in 'com.iwedia.updateservice','com.iwedia.httpupdate','com.iwedia.pvodupdateservice','com.iwedia.updatercuotaservice','com.rjil.jio.stb.commandreceiver') {
  .\adb.exe -s $d shell "pm uninstall --user 0 $p"
}
```
Verify `User 0: ... installed=false` for each. **Do not disable/uninstall `com.jio.tr069client`** — it keeps ADB port 5555 alive on cold boot. Do not remove `com.media.jio.sso.stb` (OTT login).

### 5.4 Optional post-upgrade customization (only if human asks)
- Disable JioStore & remove its apps:
  ```powershell
  .\adb.exe -s $d shell 'for p in $(pm list packages -3 | cut -d: -f2); do if dumpsys package $p | grep -q "installerPackageName=com.jio.store"; then pm uninstall $p; fi; done'
  .\adb.exe -s $d shell "pm uninstall --user 0 com.jio.store"
  ```
  On this box removed 28 apps (JioTV, SonyLIV, Zee5, Hotstar, Voot, JioCinema/ondemand, JioGames, JioBeats, Prime Video, MX Player, JioWeb, News18, etc.). Reversible for JioStore via `cmd package install-existing com.jio.store`; app data/APKs of uninstalled user apps are gone.
- Remove Projectivy: `adb shell pm uninstall com.spocky.projengmenu` (keep Monet default).
- Allow all apps to install APKs:
  ```powershell
  .\adb.exe -s $d shell 'for p in $(pm list packages | cut -d: -f2); do appops set $p REQUEST_INSTALL_PACKAGES allow 2>/dev/null; done; settings put global install_non_market_apps 1'
  ```
  Verify with `appops get <pkg> REQUEST_INSTALL_PACKAGES` → `allow`.
- Remove staged OTA: `adb shell rm -f /storage/emulated/0/forced_update.zip` (note `/cache/recovery/update.zip` stays root-only; harmless after updater removed).

---

## 6. Phase E — Wi-Fi recovery if scan/connect timeouts

Symptom after upgrade:
```
cmd wifi status → Wifi is enabled / Wifi is not connected
logcat → E/WifiThreadRunner: WifiThreadRunner.call() timed out!
```
Check HAL exists: `wlan0`, `wificond`, `wpa_supplicant`, `android.hardware.wifi@1.0-service.droidlogic`, driver `rtl8822cs`, `ro.boot.wificountrycode=IN`; `pm list features` has wifi/wifi.direct/passpoint. If `WifiThreadRunner` is wedged:
1. Reboot the box: `.\adb.exe -s $d reboot` (do not use `reload`/power cut; plain adb reboot works).
2. Wait for boot_completed and ADB return (~25 s on Ethernet; Wi-Fi ADB may return after Wi-Fi reconnects).
3. Wait ~10–15 s after `sys.boot_completed=1` for Wi-Fi auto-enable to finish; then:
   ```powershell
   .\adb.exe -s $d shell "cmd wifi status"
   .\adb.exe -s $d shell "cmd wifi start-scan; sleep 5; cmd wifi list-scan-results | head -30"
   ```
   A scan issued while Wi-Fi is mid-enable can time out once; retry after status is `Wifi is enabled`.
4. Confirm connection: `wlan0` gets router DHCP (`ip -4 addr show wlan0`), `dumpsys connectivity` shows `VALIDATED` Wi-Fi active default network, `ping -c 2 8.8.8.8` succeeds.
5. Ethernet lab IP is **DHCP on the box** (`192.168.50.2` from PC lab); only PC Ethernet is static `192.168.50.1/24`. Do not configure static IP on the box.

---

## 7. Phase F — Teardown and cleanup

After flashing and optional Wi-Fi switch:

1. Stop labs (must be elevated):
   - Preferred: run `STOP_ALL_LABS.bat` and accept UAC; or:
     ```powershell
     Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\path\to\jiostb\scripts\stop-labs.ps1' -PassThru -Wait
     ```
   - Caution: the batch invocation `cmd /c "echo.| STOP_ALL_LABS.bat"` via `Start-Process -Verb RunAs` failed to execute the script in testing; prefer direct `stop-labs.ps1` elevation. Verify exit code 0.
2. Verify ports freed: UDP 53/67/123; TCP 53/80/443/7443/7547/8080/8443/9443; Python lab processes gone; `LocalLab*` firewall rules gone.
3. **Restore `w32time`:** `start-adb-ethernet.ps1` sets `w32time` StartupType `Disabled`; `stop-labs.ps1`'s `Start-Service` silently fails while disabled. Fix:
   ```powershell
   Set-Service w32time -StartupType Manual
   Start-Service w32time
   ```
4. **Restore PC Ethernet adapter to DHCP** (removes lab static IP 192.168.50.1 and aliases 8.8.8.8 / 142.250.190.46 / 49.44.112.10):
   ```powershell
   netsh interface ip set address name="Ethernet" source=dhcp
   netsh interface ip set dns name="Ethernet" source=dhcp
   ```
5. Unplug lab Ethernet from STB if using Wi-Fi internet. Disconnect stale Ethernet ADB transport:
   ```powershell
   .\adb.exe disconnect 192.168.50.2:5555
   ```
6. Connect ADB over Wi-Fi:
   ```powershell
   .\adb.exe kill-server
   .\adb.exe start-server
   .\adb.exe connect <stb-wifi-ip>:5555
   .\adb.exe devices -l
   ```
   Expected: one `device` entry over Wi-Fi (observed `<STB_WIFI_IP>:5555 device product:UHDHybridSTB model:JHSD200 device:franklin`).

---

## 8. Acceptance checklist

- [ ] Firmware `firmware\qdOdPlaXso.zip` size 792359990; MD5/SHA-256 match §0; OTA cert matches device `otacerts.zip`.
- [ ] Device is JHS D200 v2 (`franklin`), old build `STB-JHSD200-R2.4.5-24April2020`, Android 9/API 28.
- [ ] `com.iwedia.updateservice` enabled and foreground; `forced_update.zip` MD5 matches on device.
- [ ] `MEDIA_MOUNTED` emitted via `sm unmount/mount emulated`; log shows `Copying archive ..` then `Done, applying update`.
- [ ] Device reboots recovery, returns with Android 11/API 30, build `STB-JHSD200-11.3.46`, fingerprint `Jio/UHDHybridSTB/franklin:11/11.3.46/20260917:user/release-keys`, same serial.
- [ ] Monet default Home; focus on `com.klevico.monet/.HomeActivity`; remote key events delivered.
- [ ] OTA packages `installed=false` for user 0; `com.jio.tr069client` remains active.
- [ ] Optional customizations verified (JioStore disabled/apps removed; Projectivy removed; `REQUEST_INSTALL_PACKAGES=allow` for all packages).
- [ ] Wi-Fi connected with validated internet; ADB over Wi-Fi works; labs stopped; PC Ethernet restored to DHCP; `w32time` Running/Manual.
- [ ] Saved artifacts: `firmware\qdOdPlaXso.zip`, `firmware\qdOdPlaXso.zip.sha256`, `docs\ANDROID11_UPGRADE_HUMAN.md`, `docs\ANDROID11_UPGRADE_AGENT.md`, `device_credentials.json` (this serial), `backups/` old-device archive preserved.

---

## 9. Known pitfalls (do not repeat)

1. **Piped stdin into `post_adb_setup.py`** fails (`[!] Aborted.`) because `adb shell` children inherit and drain stdin. Use interactive terminal or monkeypatch `builtins.input`.
2. **`pm disable-user` alone** may not survive cold boots due Jio PMS `Relax SCAN_REQUIRE_KNOWN`; use `pm uninstall --user 0` for OTA/launcher persistence (reversible with `install-existing`).
3. **Do not use `adb disconnect`/`adb kill-server` repeatedly** while waiting for the Android 9 "Allow USB debugging?" dialog; it dismisses the pending prompt. Hold transport open; cold power-cycle to re-arm.
4. **PowerShell `$p:` interpolation error:** in double-quoted `adb shell` loops use `echo "== ${p}:"` or avoid `$p:` adjacent punctuation.
5. **`STOP_ALL_LABS.bat` elevated via `cmd /c "echo.| ..."`** may open/close without running `stop-labs.ps1`; run the `.ps1` elevated directly and verify exit code 0 and ports.
6. **`w32time` stays Disabled** after Ethernet lab; re-enable startup type before starting.
7. **PowerShell 5 `Invoke-WebRequest -SkipCertificateCheck` unavailable**; use Python `requests`/OpenSSL for TLS checks.
8. **Direct Jio ACS unreachable outside Jio network**; do not treat as credential failure.
9. **Do not call `adb reboot sideload` expecting recovery sideload**; requires root and no USB ADB exists on this unit.
10. **Do not cross-flash `B002D_346` onto JHS D200 v1/JHSC200/JMSD200A**; cert/device mismatch can brick or fail AVB.
