---
title: WebDAV cloud backup
nav_order: 91
---
# WebDAV cloud backup

Settings, **Storage** gains a **WebDAV cloud backup** card. It keeps one `pokeldn-backup.zip` in a
WebDAV folder, so the same files can be put back on this computer or brought to another one.

The card is built by `pokeldn_mod/settings_ext.py`; the transport is `pokeldn_mod/webdav.py`. It is not part of
upstream pokeldn.

## What the archive holds

The archive is made by `pokeldn.app.backup.create` — the same call as the local **Back up** button.
It holds:

| folder | contents |
|---|---|
| `settings/` | `settings.json` |
| `pokemon/` | built and imported offers |
| `received/` | the Received folder |
| `bank/`, `saves/`, `gts/`, `macros/` | the Bank, Saves, GTS and Macros folders |

It never holds `prod.keys` (`*.keys` is skipped), plugin code or plugin data. This is exactly the
scope the upstream maintainer asked for in [issue #55](https://github.com/Decryptu/pokeldn/issues/55):
keys and plugins stay out, so restoring a cloud backup cannot install code behind the Plugins page's
install screen.

## The folder

Enter the **Address** of an existing WebDAV folder, for example Jianguoyun's
`https://dav.jianguoyun.com/dav/pokeldn/` (or a Nextcloud/Synology folder such as
`https://nas.example.com/remote.php/dav/files/ash/pokeldn/`), and the account and password.

- The address must be HTTPS. Plain HTTP is accepted only for `127.0.0.1`, `localhost` or `::1`;
  an HTTP address to another computer would send the password in clear text.
- Put the account in its own field, not in the address.
- The folder must exist; the card does not create it.
- Authentication is HTTP Basic over HTTPS, the common WebDAV setup (Nextcloud, Synology, ownCloud,
  Apache mod_dav). Digest authentication is not implemented.

**Save and test** saves the address and account and sends a `PROPFIND` at depth 0. The dot says
whether the folder is reachable, the password was refused, or the folder is missing.

## The password

The password is saved, but only as ciphertext. `pokeldn_mod/webdav_secret.py` encrypts it with
AES-256-GCM under a key derived (PBKDF2-HMAC-SHA256, 200 000 rounds) from a random 32-byte key in the
data folder's `webdav.key`; each save takes a fresh 16-byte salt and 12-byte nonce, and `settings.json`
holds `webdav_secret` = `v1:<salt>:<nonce>:<cipher>` (base64). On Windows `webdav.key` is wrapped with
DPAPI, so only the same user account can unwrap it; elsewhere it relies on the app's private data
folder. The key is not a setting and is not in the backup, so a copied settings file or archive does
not reveal the password; a restore on another machine leaves the field empty until it is typed again.
The card shows the saved password as dots, with the eye beside it to reveal it for the session.

This keeps the maintainer's condition on #55: no plaintext password sits in `settings.json`.

## Local to cloud

**Local to cloud** asks first, then:

1. `pokeldn.app.backup.create` writes a temporary zip.
2. `PUT` replaces `pokeldn-backup.zip` in the folder.
3. The temporary zip is deleted.

The cloud always holds one file. The local files are not changed.

## Cloud to local

**Cloud to local** downloads the file to a temporary path, runs `pokeldn.app.backup.inspect` on it
(the same path checks as a local restore), and asks before writing anything. Saying **Restore**:

1. `pokeldn.app.backup.restore` writes the archive over its namesakes.
2. The files this computer had first go to the `backups/before-restore-*.zip` safety copies (the
   newest three stay).
3. `settings.json` is staged as `settings.restore.json`; the next launch applies it, so the running
   app cannot overwrite it.

Files the archive does not hold stay. The card says to restart pokeldn after a restore.

## Limits and failures

| limit | value |
|---|---|
| largest backup uploaded or downloaded | 8 GiB |
| probe timeout | 15 s |
| upload/download timeout | 300 s |
| redirects | a GET follows the server's redirect (a CDN download link), dropping the account when the host changes; a PUT, PROPFIND or an `http://` target is refused with the address to use instead |
| TLS certificate | verified; a self-signed certificate is refused |

Errors are shown in the card: refused account, missing folder, missing backup, no room, an
unverifiable certificate, or no answer.

## If upstream adds WebDAV

Delete `pokeldn_mod/webdav.py`, `pokeldn_mod/settings_ext.py` and the two lines in `gui/views/settings.py`; remove
`pokeldn_mod/` from `scripts/pack_app.py` and the two settings fields. The archive and restore are upstream's
already, so no data migration is needed.

## Tests

```sh
python -m pytest tests/mod/test_webdav.py -q
```

The tests run a local WebDAV server and cover address normalization, a refused password, a missing
folder, upload/download, the full `backup.create` → PUT → GET → `backup.restore` round trip, the
absence of `*.keys` and `plugins/` in the archive, and the absence of a password field in
`settings.json`.
