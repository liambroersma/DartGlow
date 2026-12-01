# Debian systemd testing in WSL

WSL tests the Linux software on a Windows computer; it is not native Windows support.
Physical Pi reboot, arm64 and WLED shutdown require separate hardware acceptance.

## Create a test environment

From PowerShell:

```powershell
wsl --install -d Debian
```

Create a regular Linux user, for example `awledtest`, with a local sudo password. Do not share
it. Do not delete or overwrite an existing Debian distribution; inspect it before using it as
a disposable test environment. This is separate from Docker Desktop and does not use the Pi.

## Check the environment

In the Debian terminal:

```bash
cat /etc/os-release
uname -m
ps -p 1 -o comm=
systemctl --user show-environment >/dev/null && echo 'User services available'
```

Expect Debian 12/13, x86_64 on an Intel/AMD PC and systemd as PID 1. If systemd is absent,
follow Microsoft's documentation: add `systemd=true` under `[boot]` in `/etc/wsl.conf`,
preserving existing settings. Restart only this distribution with `wsl --terminate Debian`
and reopen using `wsl -d Debian`. Avoid unnecessarily stopping Docker with a global WSL
shutdown. Verify the user manager before testing installation.

## Lifecycle test sequence

1. Download the project into the Linux home using the README's GitHub instructions, or copy
   an existing checkout there. Avoid relying on Windows filesystem permissions.
2. Run the full unittest suite.
3. Run install.sh as a regular user with dependencies and official downloads.
4. Check real units, dependencies and unchanged configuration after reinstall.
5. Use local test fixtures; do not configure real board/WLED credentials for this lifecycle test.
6. Test update and rollback; check which services restart.
7. Test uninstall, data retention, repeated uninstall and reinstall.

An environment failure is not proof of an installer defect, and successful WSL testing does
not replace Pi acceptance. See TESTING.md for completed checks and limitations.

Official references:
- [WSL installation and commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)
- [Systemd in WSL](https://learn.microsoft.com/en-us/windows/wsl/systemd/)
