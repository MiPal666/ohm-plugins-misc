# Felis OHM A2DP Fix 0.3.2-1 — release candidate

Unofficial experimental system modification. Device QA pending; do not treat
this candidate as a validated release. Remove before any Sailfish OS update.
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

## Candidate build and tests

Build the OHM source with the Sailfish SDK aarch64 target using
`sfdk -c no-fix-version build`. Extract the accessories library from the
resulting RPM without installing that vendor-named RPM.

Run the fixture tests before packaging:

```sh
python3 -m unittest discover -s tests -p test_public_beta.py -v
sh packaging/public-beta/build.sh /absolute/path/to/validated/libohm_accessories.so
```

The packaging script accepts only the pinned AArch64 candidate bytes and
verifies the RPM payload and helper after extraction. It does not install
anything. The source RPM packages the prebuilt ELF and helper; the complete
corresponding OHM source is in this repository. The upstream C-only PR remains
https://github.com/sailfishos/ohm-plugins-misc/pull/11.

## Device QA required before release

Verify RPM digest, installation, active and backup SHA256, service health,
reconnects, reboot/reconnect, HFP calls and media routing, FelisBTBattery,
then uninstall and verify exact stock restoration, and finally reinstall.
No release, website or forum publication is authorized by the build.
