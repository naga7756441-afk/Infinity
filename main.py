"""Infinity Windows Visual — оформление Windows: живые обои на каждый монитор, своя панель задач,
меню Infinity (вместо «Пуска»), горячие клавиши, фон терминала, тема, верхняя панель и заметки."""
import os
import sys

if os.name != "nt":
    print("Infinity Windows Visual работает только на Windows / Windows only.")
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QLockFile, QProcess, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon  # noqa: E402

from core.config import APP_DIR, APP_NAME, Config  # noqa: E402
from core.i18n import T, set_lang  # noqa: E402
from core.sysinfo import SysInfoWorker  # noqa: E402


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    cfg = Config()
    set_lang(cfg["language"])

    from ui.style import APP_QSS, make_app_icon
    app.setStyleSheet(APP_QSS)
    app.setWindowIcon(make_app_icon())

    os.makedirs(APP_DIR, exist_ok=True)
    lock = QLockFile(os.path.join(APP_DIR, "infinity.lock"))
    wait = 8000 if "--restart" in sys.argv else 100
    if not lock.tryLock(wait):
        QMessageBox.information(None, "Infinity", T("Infinity уже запущен — ищи значок ∞ в трее.",
                                                    "Infinity is already running — look for the ∞ tray icon."))
        return 0

    state = {}

    def start_everything():
        from ui.dock import Dock
        from ui.hotkeys import HotkeyManager
        from ui.notes import NotesManager
        from ui.settings_window import SettingsWindow
        from ui.start_menu import StartMenu
        from ui.taskbar import TaskbarController
        from ui.toppanel import TopPanel
        from ui.wallpaper import WallpaperController

        worker = SysInfoWorker()
        worker.start()
        notes = NotesManager(cfg)
        panel = TopPanel(cfg, worker)
        panel.set_enabled(cfg["panel"]["enabled"])
        wall = WallpaperController(cfg)
        wall.reload()
        taskbar = TaskbarController(cfg)
        taskbar.apply_saved()
        dock = Dock(cfg)
        if cfg["dock"]["enabled"]:
            dock.set_enabled(True)
        menu = StartMenu(cfg)
        hotkeys = HotkeyManager(cfg)
        failed = hotkeys.apply()

        win = SettingsWindow(cfg, panel, notes, wall, taskbar, dock, hotkeys, menu)
        state.update(worker=worker, notes=notes, wall=wall, taskbar=taskbar, dock=dock, hotkeys=hotkeys)

        def show_settings(tab=None):
            if tab is not None:
                win.show_tab(tab)
            win.show()
            win.raise_()
            win.activateWindow()

        def restart():
            args = [a for a in sys.argv[1:] if a not in ("--hidden", "--restart")] + ["--restart"]
            if getattr(sys, "frozen", False):
                QProcess.startDetached(sys.executable, args)
            else:
                QProcess.startDetached(sys.executable, [os.path.abspath(sys.argv[0])] + args)
            app.quit()

        def toggle_panel():
            panel.btn_pin.setChecked(False)
            panel.collapse() if panel.expanded else panel.expand()

        def toggle_dock():
            on = not cfg["dock"]["enabled"]
            cfg.data["dock"]["enabled"] = on
            cfg.save()
            dock.set_enabled(on)

        wall_paused = {"on": False}

        def toggle_wall_pause():
            wall_paused["on"] = not wall_paused["on"]
            for w in wall.windows.values():
                w.set_paused(wall_paused["on"])

        def run_hotkey(hk):
            a = hk.get("action")
            if a == "open" and hk.get("arg"):
                try:
                    os.startfile(hk["arg"])
                except OSError as ex:
                    tray.showMessage("Infinity", str(ex))
            elif a == "menu":
                menu.toggle()
            elif a == "top_panel":
                toggle_panel()
            elif a == "new_note":
                notes.new_note()
            elif a == "toggle_notes":
                notes.toggle()
            elif a == "media_toggle":
                worker.media_command("toggle")
            elif a == "media_next":
                worker.media_command("next")
            elif a == "media_prev":
                worker.media_command("prev")
            elif a == "toggle_dock":
                toggle_dock()
            elif a == "wallpaper_pause":
                toggle_wall_pause()
            elif a == "settings":
                show_settings()

        hotkeys.triggered.connect(run_hotkey)
        hotkeys.win_pressed.connect(menu.toggle)
        panel.open_settings.connect(show_settings)
        panel.new_note.connect(notes.new_note)
        panel.toggle_notes.connect(notes.toggle)
        dock.open_settings.connect(lambda: show_settings(1))
        dock.start_clicked.connect(menu.toggle)
        menu.open_settings.connect(show_settings)
        menu.pin_to_dock.connect(lambda p: dock.pin([p]))
        win.restart_requested.connect(restart)

        tray = QSystemTrayIcon(make_app_icon(), app)
        tray.setToolTip(APP_NAME)
        tmenu = QMenu()
        tmenu.addAction(T("Настройки", "Settings"), show_settings)
        tmenu.addAction(T("Меню Infinity", "Infinity menu"), menu.open)
        tmenu.addAction(T("Новая заметка", "New note"), notes.new_note)
        tmenu.addAction(T("Показать / скрыть заметки", "Show / hide notes"), notes.toggle)
        tmenu.addSeparator()
        tmenu.addAction(T("Остановить живые обои", "Stop live wallpapers"), lambda: wall.stop())
        tmenu.addAction(T("Вернуть обычную панель задач", "Restore normal taskbar"),
                        lambda: (dock.set_enabled(False), taskbar.set("normal", cfg["taskbar"]["color"]),
                                 cfg.data["dock"].__setitem__("enabled", False), cfg.save()))
        tmenu.addSeparator()
        tmenu.addAction(T("Выход", "Quit"), app.quit)
        tray.setContextMenu(tmenu)
        tray.activated.connect(lambda r: show_settings() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        state.update(tray=tray, tmenu=tmenu, win=win, menu=menu, panel=panel)

        def notify_update(info):
            if info.get("newer"):
                tray.showMessage("Infinity", T("Доступна новая версия ", "New version available: ") + info["version"]
                                 + T(" — нажми, чтобы открыть", " — click to open"))

        tray.messageClicked.connect(lambda: show_settings(7))
        if cfg["check_updates"]:
            def start_check():
                win.check_updates()
                win._checker.done.connect(notify_update)
            QTimer.singleShot(5000, start_check)

        if failed:
            tray.showMessage("Infinity", T("Заняты сочетания: ", "Hotkeys already in use: ") + ", ".join(failed))
        if "--hidden" not in sys.argv:
            show_settings()

    def cleanup():
        if "notes" in state:
            state["notes"].save()
            state["hotkeys"].stop()
            state["wall"].stop()
            state["taskbar"].restore()
            state["dock"].set_enabled(False)
            state["worker"].stop()
            state["win"].sysmon.stop()
        lock.unlock()

    app.aboutToQuit.connect(cleanup)

    if cfg["splash"] and "--hidden" not in sys.argv and "--restart" not in sys.argv:
        from ui.splash import Splash
        splash = Splash()
        state["splash"] = splash
        splash.run(start_everything)
    else:
        QTimer.singleShot(0, start_everything)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
