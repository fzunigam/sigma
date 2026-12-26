from __future__ import annotations

import sys
import types

from sigma import main as app_main


class _Size:
    def __init__(self, width: float, height: float):
        self.width = width
        self.height = height


class _Rect:
    def __init__(self, x: float, y: float, width: float, height: float):
        self.origin = (x, y)
        self.size = _Size(width, height)


class _Screen:
    def __init__(self, visible_frame: _Rect):
        self._visible_frame = visible_frame

    def visibleFrame(self) -> _Rect:
        return self._visible_frame


class _Event:
    def __init__(self):
        self.handlers: list = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self) -> None:
        for handler in self.handlers:
            handler()


class _FakeWindow:
    def __init__(self, screen: _Screen | None = None):
        self.events = types.SimpleNamespace(before_show=_Event())
        self.frames: list[tuple[_Rect, bool]] = []
        self.native = self
        self._screen = screen

    def screen(self) -> _Screen | None:
        return self._screen

    def setFrame_display_(self, frame: _Rect, display: bool) -> None:
        self.frames.append((frame, display))


def _install_fake_cocoa(monkeypatch, main_screen: _Screen | None) -> None:
    appkit = types.ModuleType("AppKit")
    appkit.NSScreen = types.SimpleNamespace(mainScreen=lambda: main_screen)
    pyobjc = types.ModuleType("PyObjCTools")
    pyobjc.AppHelper = types.SimpleNamespace(callAfter=lambda fn: fn())
    monkeypatch.setitem(sys.modules, "AppKit", appkit)
    monkeypatch.setitem(sys.modules, "PyObjCTools", pyobjc)


def test_windows_opens_maximized_with_restore_size():
    assert app_main.default_window_kwargs("win32") == {
        "width": app_main.WINDOW_SIZE[0],
        "height": app_main.WINDOW_SIZE[1],
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": True,
    }


def test_macos_uses_visible_frame_size_without_pywebview_maximize(monkeypatch):
    _install_fake_cocoa(monkeypatch, _Screen(_Rect(0, 48, 1440, 827)))

    assert app_main.default_window_kwargs("darwin") == {
        "width": 1440,
        "height": 827,
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": False,
    }


def test_macos_clamps_visible_frame_to_min_window_size(monkeypatch):
    _install_fake_cocoa(monkeypatch, _Screen(_Rect(0, 0, 800, 500)))

    kwargs = app_main.default_window_kwargs("darwin")

    assert (kwargs["width"], kwargs["height"]) == app_main.MIN_WINDOW_SIZE
    assert kwargs["maximized"] is False


def test_macos_falls_back_to_window_size_when_screen_is_unavailable(monkeypatch):
    _install_fake_cocoa(monkeypatch, None)

    assert app_main.default_window_kwargs("darwin") == {
        "width": app_main.WINDOW_SIZE[0],
        "height": app_main.WINDOW_SIZE[1],
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": False,
    }


def test_macos_falls_back_to_window_size_when_appkit_is_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "AppKit", None)

    assert app_main.default_window_kwargs("darwin") == {
        "width": app_main.WINDOW_SIZE[0],
        "height": app_main.WINDOW_SIZE[1],
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": False,
    }


def test_other_platforms_keep_default_window_size():
    assert app_main.default_window_kwargs("linux") == {
        "width": app_main.WINDOW_SIZE[0],
        "height": app_main.WINDOW_SIZE[1],
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": False,
    }


def test_fit_window_to_screen_uses_window_screen_on_macos(monkeypatch):
    window_rect = _Rect(1440, 25, 1920, 1020)
    main_rect = _Rect(0, 48, 1440, 827)
    _install_fake_cocoa(monkeypatch, _Screen(main_rect))
    monkeypatch.setattr(app_main.sys, "platform", "darwin")
    window = _FakeWindow(screen=_Screen(window_rect))

    app_main.fit_window_to_screen(window)
    window.events.before_show.fire()

    assert window.frames == [(window_rect, True)]


def test_fit_window_to_screen_falls_back_to_main_screen_on_macos(monkeypatch):
    main_rect = _Rect(0, 48, 1440, 827)
    _install_fake_cocoa(monkeypatch, _Screen(main_rect))
    monkeypatch.setattr(app_main.sys, "platform", "darwin")
    window = _FakeWindow(screen=None)

    app_main.fit_window_to_screen(window)
    window.events.before_show.fire()

    assert window.frames == [(main_rect, True)]


def test_fit_window_to_screen_is_a_noop_off_macos(monkeypatch):
    monkeypatch.setattr(app_main.sys, "platform", "win32")
    window = _FakeWindow()

    app_main.fit_window_to_screen(window)

    assert window.events.before_show.handlers == []


def test_main_passes_default_window_kwargs_and_fits_window(monkeypatch):
    created: dict = {}
    fitted: list = []
    fake_window = _FakeWindow()

    fake_webview = types.ModuleType("webview")
    fake_webview.create_window = lambda title, url, **kwargs: created.update(
        title=title, url=url, **kwargs
    ) or fake_window
    fake_webview.start = lambda **kwargs: None

    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    monkeypatch.setattr(app_main.database, "open_at_startup", lambda: None)
    monkeypatch.setattr(app_main.database, "close", lambda: None)
    monkeypatch.setattr(
        app_main.threading,
        "Thread",
        lambda **kwargs: types.SimpleNamespace(start=lambda: None),
    )
    monkeypatch.setattr(app_main, "set_dock_icon", lambda: None)
    monkeypatch.setattr(app_main, "blend_titlebar", lambda window: None)
    monkeypatch.setattr(app_main, "fit_window_to_screen", lambda window: fitted.append(window))
    monkeypatch.setattr(app_main.native, "setup", lambda window: None)
    monkeypatch.setattr(app_main, "default_window_kwargs", lambda: {
        "width": 1440,
        "height": 827,
        "min_size": app_main.MIN_WINDOW_SIZE,
        "maximized": False,
    })

    assert app_main.main() == 0
    assert created["width"] == 1440
    assert created["height"] == 827
    assert created["min_size"] == app_main.MIN_WINDOW_SIZE
    assert created["maximized"] is False
    assert fitted == [fake_window]
