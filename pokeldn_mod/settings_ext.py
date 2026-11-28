"""The Settings card for WebDAV cloud backup (docs/mod/webdav.md).

The archive is pokeldn.app.backup's own, so a cloud backup holds exactly the files the local Back up
makes: settings, Pokemon, the bank, saves, GTS listings and macros. Console keys and plugin code are
never in it. The WebDAV password is saved encrypted (pokeldn_mod/webdav_secret.py): settings.json
holds AES-256-GCM ciphertext with a random salt and nonce, and the key stays in the data folder.
"""
import asyncio
import os
import tempfile
from pathlib import Path

import flet as ft

from gui import theme as t
from pokeldn_mod import github_ext, markings_ext, navigation_ext, webdav, webdav_secret
from pokeldn.app import backup, storage
from pokeldn.app.i18n import t as tr

DEFAULT_ADDRESS = "https://dav.jianguoyun.com/dav/pokeldn/"   # shown as real, editable text in the box


def controls(view) -> list:
    """The cards Settings adds, as its search's (text, control) pairs; made once and re-used on re-render."""
    card = getattr(view, "mod_webdav_card", None)
    if card is None:
        card = view.mod_webdav_card = WebDAVCard(view)
    return [(f"{card.title} {card.description}", card.control),
            *github_ext.controls(view),
            *markings_ext.controls(view),
            *navigation_ext.controls(view)]


def _full(control: ft.Control) -> ft.Row:
    """A field as wide as its cell. 0.66's theme.fill() fills a lazy dropdown's list instead, so the old
    helper lives here: a bare TextField in a column sizes to 300 px and leaves a blank strip."""
    control.expand = True
    return ft.Row([control], spacing=0)


def install(view) -> None:
    """Adds the card at the end of the page, for a caller that has no place in the card list."""
    for _, control in controls(view):
        if control not in view.column.controls:
            view.column.controls.append(control)


class WebDAVCard:
    def __init__(self, view) -> None:
        self.view = view
        self.busy = False
        settings = view.app.settings
        # Labels sit over the fields, not inside them: a floating label draws the box 6 px shorter
        # than every other field in the app, and a bare box under a label keeps its 300 px width.
        # The example is real text in the box, editable at once (the setting stays empty until it is
        # changed, so an untouched example is never mistaken for a chosen folder).
        self.url = t.field(value=settings.webdav_url or DEFAULT_ADDRESS, on_blur=self._save_config)
        self.user = t.field(value=settings.webdav_user, on_blur=self._save_config)
        # Saved encrypted (AES-256-GCM, pokeldn_mod/webdav_secret.py) and shown as dots only: no eye to
        # reveal it and no hint line under the label.
        self.password = t.field(value=webdav_secret.decrypt(settings.webdav_secret), password=True,
                                on_blur=self._save_secret)
        self.state = t.text("", 12, t.MUTED, visible=False)
        self.test_button = t.secondary_button(tr('mod.webdav_test', 'Save and test'), self._test, "refresh")
        self.push_button = t.button(tr('mod.webdav_push', 'Local to cloud'), self._push, "upload", filled=False)
        self.pull_button = t.button(tr('mod.webdav_pull', 'Cloud to local'), self._pull, "download", filled=False)
        self.buttons = (self.push_button, self.pull_button, self.test_button)
        self.title = tr('mod.webdav_title', 'WebDAV cloud backup')
        self.description = tr(
            'mod.webdav_detail',
            'Keeps one pokeldn-backup.zip in a WebDAV folder: settings, Pokemon, the bank, saves, GTS '
            'listings and macros; never console keys or plugins. The address, account and encrypted '
            'password live in settings.json.')
        self.control = t.card(
            self.title,
            ft.Column([
                t.labeled_control(tr('mod.webdav_address', 'Address'), _full(self.url)),
                t.field_grid([t.labeled_control(tr('mod.webdav_account', 'Account'), _full(self.user), expand=True),
                              t.labeled_control(tr('mod.webdav_password', 'Password'), _full(self.password),
                                                expand=True)],
                             min_width=200),
                ft.Row([self.push_button, self.pull_button, self.test_button], spacing=10, wrap=True),
                self.state,
            ], spacing=10),
            self.description)

    # --- state -----------------------------------------------------------------------------------------

    def _update(self) -> None:
        if getattr(self.view, "shown", False):
            self.control.update()

    def _say(self, text: str, color: str = t.MUTED) -> None:
        self.state.value, self.state.color, self.state.visible = text, color, bool(text)
        self._update()

    def _busy(self, busy: bool) -> None:
        self.busy = busy
        for button in self.buttons:
            button.disabled = busy
        self._update()

    def _save_config(self, _=None) -> None:
        """The address and account are settings, saved as they are typed (on leaving the field), so a
        restart keeps them. The password is a setting too, but only as ciphertext (_save_secret)."""
        settings = self.view.app.settings
        url, user = (self.url.value or "").strip(), (self.user.value or "").strip()
        if url == DEFAULT_ADDRESS and not settings.webdav_url:
            url = ""    # the example, untouched: not a chosen folder
        if (settings.webdav_url, settings.webdav_user) == (url, user):
            return
        settings.webdav_url, settings.webdav_user = url, user
        settings.save()

    def _save_secret(self, _=None) -> None:
        """The password, encrypted at rest: settings.json holds v1:<salt>:<nonce>:<cipher>, and the key
        stays in the data folder's webdav.key (DPAPI-wrapped on Windows)."""
        settings = self.view.app.settings
        secret = webdav_secret.encrypt((self.password.value or "").strip())
        if secret != settings.webdav_secret:
            settings.webdav_secret = secret
            settings.save()

    def _remember(self, url: str) -> None:
        """Saves the normalized address with the account before an action."""
        self.url.value = url
        self._save_config()

    def _temporary(self) -> Path:
        handle, name = tempfile.mkstemp(prefix="pokeldn-webdav-", suffix=".zip")
        os.close(handle)
        return Path(name)

    def _confirm(self, title: str, lines: list[str], action: str, go, cancel=None, icon: str = "upload") -> None:
        page = self.view.app.page

        def yes(_):
            page.pop_dialog()
            go()

        def no(_):
            page.pop_dialog()
            if cancel:
                cancel()

        page.show_dialog(t.dialog(
            title=t.text(title, 17, weight=ft.FontWeight.W_600),
            content=ft.Column([t.text(line, 13, t.MUTED) for line in lines],
                              tight=True, spacing=8, width=420),
            actions=[t.secondary_button(tr('settings.cancel', 'Cancel'), no),
                     t.button(action, yes, icon)]))

    # --- actions ---------------------------------------------------------------------------------------

    async def _test(self, _) -> None:
        if self.busy:
            return
        self._busy(True)
        self._say(tr('mod.webdav_testing', 'Testing the folder...'))
        try:
            url = webdav.normalize(self.url.value)
            self._remember(url)
            await asyncio.to_thread(webdav.probe, url, (self.user.value or "").strip(), (self.password.value or ""))
        except (webdav.WebDAVError, OSError) as error:
            self._say(str(error), t.RED)
        else:
            self._say(tr('mod.webdav_reachable', 'The folder is reachable.'), t.GREEN)
        finally:
            self._busy(False)

    async def _push(self, _) -> None:
        if self.busy:
            return
        try:
            url = webdav.normalize(self.url.value)
        except webdav.WebDAVError as error:
            self._say(str(error), t.RED)
            return
        self._remember(url)
        self._confirm(
            tr('mod.webdav_push_title', 'Replace the cloud backup?'),
            [tr('mod.webdav_push_what', 'The file {value0} in the folder is replaced with a backup of this computer.',
                value0=webdav.NAME),
             tr('mod.webdav_push_detail', 'It holds your settings, Pokemon, the bank, saves, GTS listings and '
               'macros. Console keys and plugins are never in it.')],
            tr('mod.webdav_push_go', 'Back up to the cloud'),
            lambda: self.view.app.page.run_task(self._push_go, url))

    async def _push_go(self, url: str) -> None:
        self._busy(True)
        self._say(tr('mod.webdav_pushing', 'Making the backup and uploading it...'))
        path = self._temporary()
        try:
            summary = await asyncio.to_thread(backup.create, path, self.view.app.settings.received)
            await asyncio.to_thread(webdav.upload, path, url, (self.user.value or "").strip(), (self.password.value or ""))
        except (webdav.WebDAVError, backup.BackupError, OSError) as error:
            self._say(str(error), t.RED)
        else:
            self._say(tr('mod.webdav_pushed', 'Uploaded {value0} files ({value1}) to {value2}.',
                         value0=summary.files, value1=storage.size_text(summary.size), value2=webdav.NAME), t.GREEN)
        finally:
            path.unlink(missing_ok=True)
            self._busy(False)

    async def _pull(self, _) -> None:
        if self.busy:
            return
        try:
            url = webdav.normalize(self.url.value)
        except webdav.WebDAVError as error:
            self._say(str(error), t.RED)
            return
        self._remember(url)
        self._busy(True)
        self._say(tr('mod.webdav_downloading', 'Downloading the cloud backup...'))
        path = self._temporary()
        try:
            await asyncio.to_thread(webdav.download, url, path, (self.user.value or "").strip(), (self.password.value or ""))
            summary = await asyncio.to_thread(backup.inspect, path)
        except (webdav.WebDAVError, backup.BackupError, OSError) as error:
            path.unlink(missing_ok=True)
            self._say(str(error), t.RED)
            self._busy(False)
            return
        self._busy(False)
        self._confirm(
            tr('mod.webdav_restore_title', 'Restore the cloud backup?'),
            [tr('mod.webdav_restore_what', '{value0} files ({value1}) from {value2}.',
                value0=summary.files, value1=storage.size_text(summary.size), value2=webdav.NAME),
             tr('mod.webdav_restore_overwrite', 'Files with the same name are replaced; your other files stay. '
               'Your settings are replaced the next time pokeldn starts.'),
             tr('mod.webdav_restore_safety', 'Your files as they are now are backed up first, in the backups '
               'folder of the app data folder.')],
            tr('mod.webdav_restore_go', 'Restore'),
            lambda: self.view.app.page.run_task(self._restore_go, path),
            cancel=lambda: path.unlink(missing_ok=True), icon="download")

    async def _restore_go(self, path: Path) -> None:
        self._busy(True)
        self._say(tr('mod.webdav_restoring', 'Restoring...'))
        try:
            restored = await asyncio.to_thread(backup.restore, path, self.view.app.settings.received,
                                               backup.safety_path())
        except (backup.BackupError, OSError) as error:
            self._say(tr('mod.webdav_restore_failed', 'The restore stopped: {value0}', value0=error), t.RED)
        else:
            self._say(tr('mod.webdav_restored', 'Restored {value0} files. Restart pokeldn to use the restored '
                         'settings.', value0=restored.files), t.GREEN)
        finally:
            path.unlink(missing_ok=True)
            self._busy(False)
