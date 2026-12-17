# Firefox History for GNOME Search

**Search your history even when Firefox is closed.** Press **Super** and type part
of a page title or URL. Firefox opens only when you select a result or the
history heading.

The provider reads Firefox's `places.sqlite` in read-only mode. It makes no
network requests, keeps no separate index and needs no browser extension.
D-Bus starts it on demand and it exits after about a minute of inactivity.

## Install with APT

You need GNOME Shell and Firefox. The provider checks native profiles first,
then looks under `~/snap/firefox/`. If you switched Firefox packages,
check the path printed below to make sure it points to your current profile.

1. Download the `.deb` from the [latest release](https://github.com/brapacz/firefox-history-gnome-search/releases/latest).
2. In the download directory, run the following commands. Adjust the filename
   to match your version.

   ```sh
   sudo apt install ./gnome-firefox-history_1.0.1_all.deb
   gnome-firefox-history --check
   ```

3. Sign out and back in. Open **Settings → Search** and enable **Firefox History**.
   It is off by default. If you see duplicate results, disable the separate **Firefox** entry.

### Updates

The command above registers the package with APT. To upgrade, download a
newer DEB and run the same `sudo apt install ./filename.deb` command with
its filename. Check the installed version with `apt policy gnome-firefox-history`.

This project publishes files on GitHub Releases. It does not publish a signed
APT repository, so there is no `sources.list` entry to add. Running
`apt update` and `apt upgrade` alone will not fetch new releases.

## Enable Firefox's built-in GNOME search provider

**Firefox** supplies native results while the browser is running.
**Firefox History** is the separate provider installed by this package.

1. Open `about:config` in Firefox, set `browser.gnome-search-provider.enabled`
   to `true`, then quit and reopen Firefox.
2. Open **GNOME Settings → Search**. If **Firefox** is listed, enable it
   and skip the registration commands below.
3. If **Firefox** is missing, check that your Firefox DEB uses
   `/usr/bin/firefox` and `firefox.desktop`. With Firefox running, verify
   that the following command prints `org.mozilla.firefox.SearchProvider`.

   ```sh
   busctl --user list | grep -F org.mozilla.firefox.SearchProvider
   ```

If the D-Bus name is present but the GNOME entry is missing, use the
[Mozilla registration files](https://github.com/mozilla-firefox/firefox/tree/main/browser/components/shell/search-provider-files)
below. These commands work in Bash and Fish. They write system-wide files
and replace any existing files at those paths. Skip any file already
provided by your distribution. `AutoStart=false` keeps GNOME Shell from
starting Firefox when you type a search.

```sh
printf '%s\n' \
    '[Shell Search Provider]' \
    'DesktopId=firefox.desktop' \
    'BusName=org.mozilla.firefox.SearchProvider' \
    'ObjectPath=/org/mozilla/firefox/SearchProvider' \
    'Version=2' \
    'AutoStart=false' \
    | sudo tee /usr/share/gnome-shell/search-providers/org.mozilla.firefox.search-provider.ini

printf '%s\n' \
    '[D-BUS Service]' \
    'Name=org.mozilla.firefox.SearchProvider' \
    'Exec=/usr/bin/firefox' \
    | sudo tee /usr/share/dbus-1/services/org.mozilla.firefox.SearchProvider.service
```

After manual registration, sign out and back in, start Firefox and enable
**Firefox** in **Settings → Search**. Press **Super** and type part of a
recently visited page title. Look for the result under **Firefox**.
To keep **Firefox History** available only when Firefox is closed, enable
the optional filter below.

## Optional: hide matches while Firefox is running

By default, the provider searches the database whether Firefox is open or
closed. It never checks running processes in this mode. If the database is
unavailable or the query has no matches, GNOME receives an empty list.

To use Firefox's native results while the browser is running, enable both
providers in GNOME and create this empty file:

```sh
mkdir -p ~/.config/gnome-firefox-history
touch ~/.config/gnome-firefox-history/hide-when-running
```

With this file present, the provider checks for Firefox processes owned by
your Linux user **only after reading matches**. A running Firefox process
hides those matches, even if it belongs to another profile or the native
provider is disabled. The setting takes effect on the next search.

To restore the default, run

```sh
rm -f ~/.config/gnome-firefox-history/hide-when-running
```

If you set `XDG_CONFIG_HOME`, use that directory in place of `~/.config`.

## Try it with Firefox closed

1. Visit a page in a normal window with history enabled. For example, visit
   [Łódź on Wikipedia](https://pl.wikipedia.org/wiki/Łódź).
2. Quit Firefox, press **Super** and type `łódź`. Matching ignores case and
   supports Polish letters, so `ŁÓDŹ` also matches. Accents matter.
3. Firefox should stay closed until you select a result. Selecting the section
   heading opens Firefox's history view.

Each word must match the title or URL. Use 2–256 characters and up to 16
distinct words. The provider returns up to 12 recent, visible HTTP(S) pages
with recorded visits. GNOME decides how many to show. Private visits and
unvisited bookmarks are excluded.

**Privacy:** Titles and addresses can appear on screen during screen sharing.
The GNOME switch controls search results in the overview. Other processes
on your session bus can still query the provider.

## Troubleshooting

Run `gnome-firefox-history --check` to see which database is in use. If the
profile is missing or ambiguous, open `about:support` in Firefox and copy the
**Profile Directory** path. Save that absolute directory path on a single
line in `~/.config/gnome-firefox-history/profile` (create the directory if needed).
Remove the file to restore automatic detection. This setting controls which
history is searched. Firefox decides which window and profile open a result.

If the database is busy or a query times out, try again with a more specific
term. To uninstall, run `sudo apt remove gnome-firefox-history` and sign in
again. This leaves your Firefox profile intact.

## Build and test

On Debian or Ubuntu, install `dpkg`, `python3` (3.10+), `python3-gi`,
`gir1.2-glib-2.0`, `libglib2.0-bin` and `dbus-daemon`. From the repository root, run

```sh
/usr/bin/python3 -m unittest discover -s tests -v
./build.sh 1.0.1
dpkg-deb --info dist/gnome-firefox-history_1.0.1_all.deb
```

The tests use temporary profiles. A separate [Snap check](https://github.com/brapacz/firefox-history-gnome-search/actions/workflows/snap.yml)
starts Firefox headlessly on Ubuntu, then verifies that `--check` can read
the new Snap database. It does not test the GNOME interface.

The build stages the script from `src/`
and the integration files from `packaging/` in a temporary directory.
It requires no root privileges.

## Publish a release

Push a version tag on the commit to release. For version 1.0.2, run

```sh
git tag v1.0.2
git push origin v1.0.2
```

[GitHub Actions](https://github.com/brapacz/firefox-history-gnome-search/actions/workflows/release.yml)
runs the tests, builds the DEB and publishes it to GitHub Releases. The tag
supplies the package version. Use `vMAJOR.MINOR.PATCH` with decimal numbers
and no leading zeros.

## TODO

- [ ] Publish a signed APT repository for automatic updates. Set up a dedicated
  signing key in the `APT_SIGNING_KEY` GitHub Actions secret, publish signed
  package indexes on release and document the one-time `Signed-By` setup.
  Verify installation on a clean Ubuntu system with `sudo apt update` and
  `sudo apt install gnome-firefox-history`.
