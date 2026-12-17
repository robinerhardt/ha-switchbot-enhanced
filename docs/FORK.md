# Fork maintenance: tracking upstream

This integration (`switchbot_enhanced`) is a fork of Home Assistant core's
`switchbot` integration, slimmed to Meter Pro / Meter Pro CO2. The BLE
library comes from the `meter-pro-co2-weather-unset` branch of
`RReverser/pySwitchbot`, which is `mathismueller/pySwitchbot`'s
`feature/meter-pro-co2` branch (itself branched from `sblibs/pySwitchbot`)
plus a fix for the unset weather icon.
Upstream moves on both sides, so this file records where we stand and how
to pull upstream work in.

## Last synced state

| Upstream | State |
| --- | --- |
| `homeassistant/core` `switchbot/` component | Reviewed through `12f6a28` (2026-11-05). Ported: `None`-returning config entry methods, dropped `_set_confirm_only`. Already aligned: `connectivity`, `categories`, deferred-first-read polling, non-blocking migration, `ConfigType` import source, typed config entries. |
| `sblibs/pySwitchbot` (via our fork branch) | The private copy derives from `RReverser/pySwitchbot` commit `c1b07311efd344ed9c4f49e44b82195084af6c9f`. Its last recorded upstream sync was 3.1.0. Public releases have since added overlapping features (see below). |

## Upstream comparison, 2026-12-06

Home Assistant Core 2026.12.0 pins PySwitchbot 3.8.4. The public library's 3.15.1 release provides weather on the Meter Pro base class, comfort limits, temperature/humidity alarms, display settings, calibration, CO₂ USB intervals and air-quality thresholds. The enhanced integration imports a different private copy, so installing a newer public package does not change the models or methods exposed here. The public CO₂ air-quality thresholds control display color; the separate CO₂ reporting threshold and device history have no corresponding public methods in 3.15.1. [Core manifest](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/switchbot/manifest.json) · [Released library implementation](https://github.com/sblibs/pySwitchbot/blob/3.15.1/switchbot/devices/meter_pro.py)

For a library migration, compare individual methods and device behavior before switching imports. Preserve existing entity identifiers and the CO₂-only weather guard while this fork uses the current private implementation. Check the existing [integration weather PR](https://github.com/mathismueller/ha-switchbot/pull/3) before proposing overlapping work.

## Intentional divergences (do not "port back")

- Domain renamed `switchbot` → `switchbot_enhanced` (side-by-side with core).
- Only `METER_PRO` / `METER_PRO_CO2` supported; all other platforms, entity
  branches, services (`add_password`), translations, and icons removed.
- `async_migrate_entry` handles only `hygrometer_co2` → `METER_PRO_CO2`
  and never consults BLE (never blocks setup).
- `documentation` / `issue_tracker` point here, not at core docs.

Consequence for triage: upstream commits touching deleted files
(`climate.py`, `cover.py`, `lock.py`, …) or non-meter devices are
**auto-skip**. Only commits touching the shared core files below need
review: `__init__.py`, `config_flow.py`, `coordinator.py`, `entity.py`,
`manifest.json`, `sensor.py`, `binary_sensor.py`, `button.py`, `number.py`,
`select.py`, `switch.py`, `services.py`, `translations/en.json`.

## Sync SOP

Repeat for each side. The weekly `upstream-watch` workflow posts the
candidate lists, the pinned source SHA parsed from `_vendor/README.md`, and the
Meter Pro feature-branch HEAD into the tracking issue automatically. Review
source differences before copying files; the vendored package is not a runtime
dependency or git submodule. The steps below are for acting on candidates.

### A. HA core component

```bash
# 1. List what's new since the last review (replace SHA with the newest
#    commit from the previous round):
gh api "repos/home-assistant/core/commits?path=homeassistant/components/switchbot&per_page=30" \
  -q '.[] | .sha[0:7] + " " + .commit.author.date + " " + (.commit.message | split("\n")[0])'
# 2. For anything touching a shared file, read the diff:
gh api repos/home-assistant/core/commits/<FULL_SHA> \
  --jq '.files[] | select(.filename | test("switchbot/(__init__|config_flow|coordinator|entity|manifest|sensor|binary_sensor|button|number|select|switch|services)")) | "#### " + .filename + "\n" + .patch'
# 3. Port by hand (cherry-pick does not apply: domain and scope differ),
#    retain upstream copyright/license notices and prominent change notices in modified files,
#    keep the JSON modification list in custom_components/switchbot_enhanced/NOTICE current,
#    run hassfest + HACS validation, note the new HEAD SHA here.
```

### B. pySwitchbot library (upstream → fork branch → vendored copy)

```bash
# 1. In the pySwitchbot clone, check what's new upstream:
git fetch upstream
git log --oneline <LAST_SYNCED_UPSTREAM_SHA>..upstream/main
# 2. Rebase the feature branch, run its pytest suite:
git checkout feature/meter-pro-co2
git rebase upstream/main
cd pySwitchbot && ../.venv/bin/pytest tests/test_meter_pro.py tests/test_meter_pro_weather.py
git push --force-with-lease
# 3. Copy the switchbot package and MIT LICENSE from the reviewed commit
#    into custom_components/switchbot_enhanced/_vendor/.
#    Rewrite any absolute switchbot imports to the private namespace.
#    Review dependencies against HA constraints, update the pin above,
#    run tests and cut a release.
```

Do not add PySwitchbot back to manifest requirements. Core uses the public
`switchbot` package; this integration imports its private copy instead.

## The long-term fix

If the Meter Pro enhancements ever land in core + upstream pySwitchbot,
this fork can be retired. Until then, keep the divergence small: prefer
additive changes in our files over restructuring shared logic, so future
upstream diffs still read cleanly.
