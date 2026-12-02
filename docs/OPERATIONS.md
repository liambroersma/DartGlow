# Operations guide

## Files and permissions

- `~/.local/share/dartglow/releases/<content-hash>`: integration code and verified binaries.
- `~/.local/share/dartglow/current`: atomically switched active-release symlink.
- `~/.local/share/dartglow/previous`: previous release checkpoint.
- `~/.config/dartglow/config.json`: settings, mode 0600.
- `~/.config/dartglow/web-access.json`: web app password/session hashes and pairing code, mode 0600.
- `~/.config/systemd/user/dartglow-*`: integration user services only.
- `~/.config/systemd/user/dartglow-web.service`: the web app; enabled and started by the installer.
- `/etc/systemd/system/dartglow-poweroff.service`: integration shutdown service; installed by the installer.
- `~/.local/bin/dartglow`: menu; add `~/.local/bin` to PATH for the short command.

Run as the regular installation user with a working systemd user manager, for example
through a normal SSH login. Home paths containing spaces or special characters are
currently rejected. The installer takes an exclusive lock, downloads into staging and
verifies files before switching releases. Download/hash failures leave the active version
intact. An identical reinstall preserves settings and the active release. Updates preserve
settings and restart only previously active integration services. No global pip installation
or network-response-to-shell pipeline is used.

## Install and update from GitHub

The repository was renamed from `autodarts_wled` to `DartGlow`. GitHub forwards the old address,
so existing clones keep updating. To use the new address in an existing clone (optional):
`git -C "$HOME/dartglow" remote set-url origin https://github.com/liambroersma/DartGlow.git`.
Since the rename, the menu command is `~/.local/bin/dartglow`, the services are `dartglow-caller`,
`dartglow-lights`, `dartglow-signin` (timer and service) and `dartglow-web`, the folders are
`~/.config/dartglow` and `~/.local/share/dartglow`, and the shutdown unit is
`/etc/systemd/system/dartglow-poweroff.service`. The first update with this version moves an
installation that still uses the old names (`autodarts-wled`, `awled-*`): it moves both folders and
leaves a link at each old name, rewrites the release links, replaces the old units (services that
were running or enabled stay so) and the old menu command. Replacing the old shutdown unit needs
sudo, so after an update from the web app run `~/.local/bin/dartglow` once and choose 6; until then
the old shutdown unit keeps working through the folder link. A rollback to a release from before the
rename gets the old unit and command names back. If both an old and a new folder exist with content,
nothing is moved and the installer stops; move one aside by hand.

Follow the [README](../README.md#install-directly-from-github) on the Pi. Private downloads
require GitHub access. Do not copy credentials into URLs, project files or support logs.
The project is downloaded to `~/dartglow`; runtime data is stored separately.
A clone is not an installation and does not change the running services until install.sh runs.

For updates, fetch and review changes, then fast-forward and rerun the installer as shown
in the [update instructions](../README.md#update). Dependencies change only with `--deps`.
Upstream versions remain pinned; there are no automatic latest/nightly updates. On activation
failure, the installer attempts to restore the previous symlink, unit files and active services.
After power loss inspect `current`, services and diagnostics: this is not a full filesystem
transaction. Interrupted staging directories are never automatically activated.

## Migrate the original V3.1 integration

The installer refuses existing legacy integration services and occupied ports 8079/8088.
It does not stop or overwrite them. Make a complete private recovery backup first, record
original upstream versions, and preferably test on a second system. Do not modify
`autodarts.service`, whether installed as a user or system unit.

The explicit helper `scripts/legacy_migration.py` is separate from automatic installation.
Run it as the original user with `retire --backup <backup-directory>`. The directory must
be under `~/darts-backups` and contain `integratie.tar.gz` and `integratie.tar.gz.sha256`
with the original application, configuration and unit paths. These historical filenames
are intentionally unchanged. The helper verifies the hash and saves service files and
active/enabled states before changing anything.

`retire` stops only the original integration, disables its autostart and moves unit files
and drop-ins into the private backup directory. Original programs and tokens are retained;
Autodarts itself is not stopped. Stopping the old shutdown unit turns off the lights.
On failure, the helper attempts to restore the original services.

To restore, use the same script with `restore --backup <same-directory>`. If the new
integration has been installed, uninstall it first to avoid conflicting services. Restore
returns only the original integration services; it does not extract the entire archive or
overwrite tokens or Autodarts settings. The old WLED service may need Caller/proxy to finish
starting; the helper retries for up to 90 seconds. Check services and lighting afterwards.
The restored system shutdown unit is owned by root.

For a manual migration, preserve and disable original caller/WLED/proxy/auth and poweroff
services, move unit files and drop-ins outside systemd search paths, and reload both managers.
Check user and system units and confirm ports 8079/8088 are free. The new Caller can reuse
its existing token location; keep any backup private. Personal settings are not automatically
imported from the original backup.

## Rollback

Select menu option 9, or run as the installation user:

```bash
cd ~/.local/share/dartglow/current
python3 -m awled.linux rollback
```

Rollback restores the previous software and settings from before the update. Tokens are
excluded because Caller manages valid OAuth tokens. The first installation has no previous
release. A successful rollback consumes the checkpoint; the next update creates a new one.
For settings-only changes, select Restore settings, then Start/restart.

## Uninstall

Open `~/.local/bin/dartglow`, select **10 — Uninstall** and type **REMOVE**.
The menu describes what will be removed and retained. If the menu is unavailable:

```bash
cd ~/.local/share/dartglow/current
python3 -m awled.linux uninstall
```

This direct command uninstalls immediately without a confirmation prompt. Only recognized
integration units and the launcher are removed. Settings, releases, media and tokens are
retained. Stopping an active shutdown unit turns WLED off. Linger, shared apt dependencies
and Autodarts itself are preserved. Uninstall does not require valid configuration. Unknown
unit files or launchers are rejected before stopping anything. Stop failures preserve files
and report an error; retry after resolving the cause.

The installer also enables user linger and the shutdown service when they are not active yet
(sudo may ask for a password). If that fails, installation still completes and prints a note;
retry with menu option 6. Without linger, services start only after you log in.

For full cleanup afterwards, remove only the integration configuration/data directories
listed above. Do not delete the shared darts-caller token directory. Removing the downloaded
source checkout is optional and separate from uninstalling runtime services.

## Media and diagnostics

Stop integration services with option 5, then import existing voice packs with option 11 (into an
empty voice folder), or upload them later in the web app under *Maintenance → Caller voices*.
Original V3.1 directories are typically `~/darts-tools/media` and `~/darts-tools/media-shared`.
Tilde is expanded. Files are copied into the integration data directory without changing the
source. An occupied destination is rejected. The presence check does not guarantee upstream
will accept every supplied pack; verify actual service startup.

If `journalctl --user` is empty, inspect the central journal with sudo and filter on `_UID`
and `_SYSTEMD_USER_UNIT`. Never share tokens or temporary login codes. Menu diagnostics
report connectivity, LED count and service states without printing names, Board ID or IP.
For local investigation:

```bash
journalctl --user -u dartglow-lights -u dartglow-caller -u dartglow-web --since '-10 min'
```

Runtime/upstream logs may contain player names or temporary login information; redact them
before sharing. A repeated 401 with the same token triggers authentication recovery; DNS
or network failures do not. Caller waits up to 60 seconds for clock synchronization and
systemd retries afterwards. Check NTP if services keep restarting.

Boot animation waits for Caller/WLED, local board state and cloud state to stabilize.
Missing login can therefore intentionally leave the boot animation running.
