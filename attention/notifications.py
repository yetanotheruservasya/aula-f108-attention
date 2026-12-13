"""Toasts from the official UserNotificationListener (WinRT)."""
import asyncio
import queue
import time

POLL = 1.0  # only without the NotificationChanged event


class Notifications:
    """Toasts from the official listener: events when the process has package identity, else polling.
    changes() yields ("added" | "removed", id, aumid or None)."""

    def __init__(self):
        from winrt.windows.ui.notifications.management import (
            UserNotificationListener, UserNotificationListenerAccessStatus)
        self.l = UserNotificationListener.current
        st = self.l.get_access_status()
        if st != UserNotificationListenerAccessStatus.ALLOWED:
            raise SystemExit(f"notification access is {st}: allow it in Settings > Privacy > Notifications")
        self.q = queue.Queue()
        self.known = {n_id: a for n_id, a in self._list()}  # toasts there before we started: not new
        self.token = None
        try:
            self.token = self.l.add_notification_changed(self._on_change)
            self.mode = "events"
        except OSError as e:
            self.mode = f"polling every {POLL:.0f} s (no events: {e})"
        self._next_poll = 0.0

    def _aumid(self, n):
        try:
            return n.app_info.app_user_model_id
        except OSError:  # e.g. a desktop app without package or shortcut identity
            return None

    def _list(self):
        from winrt.windows.ui.notifications import NotificationKinds

        async def get():
            return [(n.id, self._aumid(n)) for n in await self.l.get_notifications_async(NotificationKinds.TOAST)]
        return asyncio.run(get())

    def _on_change(self, sender, e):  # a WinRT thread
        self.q.put((int(e.change_kind), e.user_notification_id))

    def changes(self):
        out = []
        if self.token is None:
            if time.time() >= self._next_poll:
                self._next_poll = time.time() + POLL
                now = dict(self._list())
                out += [("added", i, a) for i, a in now.items() if i not in self.known]
                out += [("removed", i, a) for i, a in self.known.items() if i not in now]
                self.known = now
            return out
        while True:
            try:
                kind, n_id = self.q.get_nowait()
            except queue.Empty:
                return out
            if kind == 0:  # UserNotificationChangedKind.ADDED
                aumid = None
                try:
                    n = self.l.get_notification(n_id)
                    aumid = self._aumid(n) if n is not None else None
                except OSError:
                    pass
                self.known[n_id] = aumid
                out.append(("added", n_id, aumid))
            else:
                out.append(("removed", n_id, self.known.pop(n_id, None)))
