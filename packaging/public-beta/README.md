# Felis OHM A2DP Fix 0.3.2-1

Unofficial experimental public beta. Owner-device QA completed on Sailfish OS
5.2.0.23; approved for release. Remove before any Sailfish OS update.
Do not bypass RPM scriptlet guards. Keep recovery access.

## Compatibility

- Jolla Phone 2026, Sailfish OS 5.2.0.23, aarch64.
- Exact stock OHM package: `1.13.0-1.13.1.jolla`.
- Original library SHA256: `a23c26de00dd7eee34d71df79e669e41c79809f4fbc88fa4335fbbc68fda878f`.
- Patched library SHA256: `919d91e09354b70db8e2ab770ffb72a6f140c8944d4c52eede0ea049afb439b0`.
- Source: OHM 1.13.0 upstream commit `8cce92d2f19c7354dbc77b68e0a2e2b03e7226ed`,
  with the UUID recovery patch at `93c5ca0137910c140c7d901342977775d8e286f0`.
- Stock failure reproduced on 5.2.0.23: Bluetooth card available but profile
  off and no A2DP sink; restarting only OHM restored playback.
- Preserves vendor configuration including wired=false.
- No in-place upgrades; remove previous beta and restore the appropriate stock
  library before updating the OS or installing a new beta.
- New backups live in `/var/lib/felis-ohm-a2dp-fix/1.13.0-1.13.1.jolla/`.
  Earlier unversioned backups are not used or modified.

## Build and tests

Build the OHM source with the Sailfish SDK aarch64 target using
`sfdk -c no-fix-version build`. Extract the accessories library from the
resulting RPM without installing that vendor-named RPM.

Run the fixture tests before packaging:

```sh
python3 -m unittest discover -s tests -p test_public_beta.py -v
sh packaging/public-beta/build.sh /absolute/path/to/validated/libohm_accessories.so
```

The packaging script accepts only the pinned AArch64 release library bytes and
verifies the RPM payload and helper after extraction. It does not install
anything. The source RPM packages the prebuilt ELF and helper; the complete
corresponding OHM source is in this repository. The upstream C-only PR remains
https://github.com/sailfishos/ohm-plugins-misc/pull/11.

## Completed QA — 18–19 December 2026

- Sailfish SDK target: SailfishOS-5.1.0.11-aarch64; OHM 1.13.0 built with
  no-fix-version. Source patch: 145 insertions, 6 deletions.
- AArch64 ELF, SONAME, dynamic dependencies, exported and imported dynamic
  symbols matched stock. NX, partial RELRO and stack protector matched stock;
  neither library has BIND_NOW or RPATH/RUNPATH. The patched ELF retains debug
  information.
- All 16 isolated packaging guard tests passed.
- Binary RPM: `felis-ohm-a2dp-fix-0.3.2-1.aarch64.rpm`.
  SHA256: `453f245fbe39294ccf23a3d63b793c74a0eb28cba86626788a704da31338f866`.
- Stock reconnect failure reproduced on the updated phone; BlueZ device
  connected, PulseAudio card profile off, no Bluetooth audio sink.
  Restarting ohmd alone restored playback.
- Patched RPM installed with verified hashes. Repeated Soundcore Liberty 5
  reconnects, automatic audio routing, reboot/reconnect and media playback
  passed on the owner's phone.
- Outgoing call from Bluetooth music, switching to handset and speakerphone,
  and return to Bluetooth music passed.
- Marshall Major IV media/connectivity tests passed. FelisBTBattery 1.0.2-1
  GUI displayed both devices' battery values and supported connect/disconnect;
  oFono plugin 0.2.2 reported registered provider, 10 battery reports,
  8/8 successful resolutions and zero handler failures. No battery-plugin
  rebuild needed. BIEV reports were not observed in this run.
- Uninstallation restored the exact stock SHA256; vendor RPM verification
  differed only by modification time. Both original backups retained their
  hashes. Reinstallation and a subsequent functional test passed.
- Final state: patched RPM installed, OHM active, zero failed system units.
- LAMAX and APW devices were not retested for this release. Incoming calls
  and other untested scenarios are not claimed as validated.

The owner approved release after the post-reinstallation functional test.
This remains an experimental, unofficial patch for the exact supported
OS and OHM build only. A successful build alone does not publish artifacts.
