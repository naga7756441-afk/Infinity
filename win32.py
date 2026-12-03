"""Низкоуровневые вызовы Windows (ctypes): обои, панель задач, тема, автозапуск, горячие клавиши."""
import colorsys
import ctypes
import os
import subprocess
import sys
from ctypes import wintypes as wt

import winreg

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32")

HKCU = winreg.HKEY_CURRENT_USER
NO_WINDOW = 0x08000000

# ---------------------------------------------------------------- прототипы
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = wt.LPARAM
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.SetParent.argtypes = [wt.HWND, wt.HWND]
user32.SetParent.restype = wt.HWND
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.IsWindow.argtypes = [wt.HWND]
user32.MoveWindow.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.BOOL]
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, ctypes.c_ubyte, wt.DWORD]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.EnumDisplayMonitors.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), MONITORENUMPROC, wt.LPARAM]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR

if ctypes.sizeof(ctypes.c_void_p) == 8:
    _GetWL = user32.GetWindowLongPtrW
    _SetWL = user32.SetWindowLongPtrW
else:
    _GetWL = user32.GetWindowLongW
    _SetWL = user32.SetWindowLongW
_GetWL.argtypes = [wt.HWND, ctypes.c_int]
_GetWL.restype = ctypes.c_ssize_t
_SetWL.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
_SetWL.restype = ctypes.c_ssize_t

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10


# ================================================================ обои
def get_wallpaper():
    buf = ctypes.create_unicode_buffer(1024)
    user32.SystemParametersInfoW(0x0073, 1024, buf, 0)
    return buf.value


def set_static_wallpaper(path, style="fill"):
    styles = {"fill": ("10", "0"), "fit": ("6", "0"), "stretch": ("2", "0"),
              "center": ("0", "0"), "tile": ("0", "1"), "span": ("22", "0")}
    ws, tile = styles.get(style, styles["fill"])
    try:
        with winreg.OpenKey(HKCU, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, ws)
            winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, tile)
    except OSError:
        pass
    buf = ctypes.create_unicode_buffer(os.path.abspath(path))
    return bool(user32.SystemParametersInfoW(0x0014, 0, buf, 0x01 | 0x02))


def refresh_wallpaper():
    """Перерисовать обычные обои (после остановки живых)."""
    cur = get_wallpaper()
    buf = ctypes.create_unicode_buffer(cur)
    user32.SystemParametersInfoW(0x0014, 0, buf, 0x02)


def _find_classic_workerw():
    found = []

    @WNDENUMPROC
    def cb(top, _lp):
        if user32.FindWindowExW(top, None, "SHELLDLL_DefView", None):
            w = user32.FindWindowExW(None, top, "WorkerW", None)
            if w:
                found.append(w)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def attach_to_desktop(hwnd, rect=None):
    """Вставить окно между обоями и иконками рабочего стола. Возвращает hwnd-хост или None.
    rect = (x, y, w, h) относительно виртуального экрана; None — на весь экран."""
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return None
    res = ctypes.c_size_t()
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))

    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    worker_child = user32.FindWindowExW(progman, None, "WorkerW", None)
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE

    if defview and worker_child:
        # Windows 11 24H2+: иконки и WorkerW — дочерние окна Progman
        _SetWL(hwnd, GWL_EXSTYLE, _GetWL(hwnd, GWL_EXSTYLE) | WS_EX_LAYERED)
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)
        user32.SetParent(hwnd, progman)
        user32.SetWindowPos(hwnd, defview, 0, 0, 0, 0, flags)
        user32.SetWindowPos(worker_child, hwnd, 0, 0, 0, 0, flags)
        host = progman
    else:
        host = _find_classic_workerw()
        if not host:
            return None
        user32.SetParent(hwnd, host)
    if rect:
        user32.MoveWindow(hwnd, rect[0], rect[1], rect[2], rect[3], True)
    else:
        fit_to_host(hwnd, host)
    return host


def fit_to_host(hwnd, host):
    r = wt.RECT()
    user32.GetClientRect(host, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        w, h = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    user32.MoveWindow(hwnd, 0, 0, w, h, True)


def is_window(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]


user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.c_void_p]


def _monitor_info(hmon):
    mi = MONITORINFOEXW()
    mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
    if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return None
    return mi


def monitors():
    """Список мониторов: name (\\\\.\\DISPLAY1), num, x/y/w/h (физические пиксели),
    rx/ry — относительно левого верхнего угла виртуального экрана, primary."""
    out = []

    def cb(hm, _hdc, _lprc, _lp):
        mi = _monitor_info(hm)
        if mi:
            r = mi.rcMonitor
            out.append({"name": mi.szDevice, "x": r.left, "y": r.top, "w": r.right - r.left,
                        "h": r.bottom - r.top, "primary": bool(mi.dwFlags & 1)})
        return True

    proc = MONITORENUMPROC(cb)
    user32.EnumDisplayMonitors(None, None, proc, 0)
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    out.sort(key=lambda m: (m["x"], m["y"]))
    for i, m in enumerate(out, 1):
        m["rx"], m["ry"] = m["x"] - vx, m["y"] - vy
        digits = "".join(ch for ch in m["name"] if ch.isdigit())
        m["num"] = int(digits) if digits else i
    return out


def monitor_rects():
    return [(m["rx"], m["ry"], m["w"], m["h"]) for m in monitors()]


def fullscreen_monitor(ignore=()):
    """Имя монитора, на котором открыта полноэкранная программа/игра, или None."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd or hwnd in ignore:
        return None
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return None
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    mi = _monitor_info(user32.MonitorFromWindow(hwnd, 2))
    if not mi:
        return None
    m = mi.rcMonitor
    if r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom:
        return mi.szDevice
    return None


def is_foreground_fullscreen(ignore=()):
    return fullscreen_monitor(ignore) is not None


# ================================================================ эффекты окон / панель задач
class ACCENTPOLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class WINCOMPATTRDATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


try:
    _SWCA = user32.SetWindowCompositionAttribute
    _SWCA.argtypes = [wt.HWND, ctypes.POINTER(WINCOMPATTRDATA)]
except AttributeError:
    _SWCA = None

ACCENT = {"normal": 0, "tint": 2, "clear": 2, "blur": 3, "acrylic": 4}


def argb_to_abgr(argb_hex):
    s = argb_hex.lstrip("#")
    if len(s) == 6:
        s = "FF" + s
    a, r, g, b = (int(s[i:i + 2], 16) for i in (0, 2, 4, 6))
    return (a << 24) | (b << 16) | (g << 8) | r, a


def set_window_accent(hwnd, state, abgr=0):
    if not _SWCA or not hwnd:
        return
    ap = ACCENTPOLICY(state, 2, abgr, 0)
    data = WINCOMPATTRDATA(19, ctypes.cast(ctypes.pointer(ap), ctypes.c_void_p), ctypes.sizeof(ap))
    _SWCA(hwnd, ctypes.byref(data))


def taskbar_windows():
    out = []
    main = user32.FindWindowW("Shell_TrayWnd", None)
    if main:
        out.append(main)
    prev = None
    while True:
        prev = user32.FindWindowExW(None, prev, "Shell_SecondaryTrayWnd", None)
        if not prev:
            break
        out.append(prev)
    return out


def apply_taskbar_effect(mode, argb_hex):
    state = ACCENT.get(mode, 0)
    abgr, a = argb_to_abgr(argb_hex)
    if mode == "clear":
        abgr = 0
    if mode == "acrylic" and a == 0:
        abgr |= 0x01000000  # акрил с нулевой альфой глючит
    for h in taskbar_windows():
        set_window_accent(h, state, abgr)


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uCallbackMessage", wt.UINT),
                ("uEdge", wt.UINT), ("rc", wt.RECT), ("lParam", wt.LPARAM)]


shell32.SHAppBarMessage.argtypes = [wt.DWORD, ctypes.POINTER(APPBARDATA)]
shell32.SHAppBarMessage.restype = ctypes.c_size_t


def get_taskbar_autohide():
    abd = APPBARDATA(cbSize=ctypes.sizeof(APPBARDATA))
    abd.hWnd = user32.FindWindowW("Shell_TrayWnd", None)
    return bool(shell32.SHAppBarMessage(4, ctypes.byref(abd)) & 1)


def set_taskbar_autohide(on):
    abd = APPBARDATA(cbSize=ctypes.sizeof(APPBARDATA))
    abd.hWnd = user32.FindWindowW("Shell_TrayWnd", None)
    abd.lParam = 1 if on else 2
    shell32.SHAppBarMessage(10, ctypes.byref(abd))


# ================================================================ реестр
def reg_get(path, name, default=None):
    try:
        with winreg.OpenKey(HKCU, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def reg_set(path, name, value, kind=winreg.REG_DWORD):
    with winreg.CreateKeyEx(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def reg_delete(path, name):
    try:
        with winreg.OpenKey(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def broadcast_setting_change(area):
    buf = ctypes.create_unicode_buffer(area)
    res = ctypes.c_size_t()
    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.cast(buf, ctypes.c_void_p).value,
                               0x0002, 2000, ctypes.byref(res))


ADV = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
PERS = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
ACC = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
DWM = r"Software\Microsoft\Windows\DWM"


def is_windows11():
    return sys.getwindowsversion().build >= 22000


def get_taskbar_left():
    return reg_get(ADV, "TaskbarAl", 1) == 0


def set_taskbar_left(left):
    reg_set(ADV, "TaskbarAl", 0 if left else 1)
    broadcast_setting_change("TraySettings")


def get_theme():
    return {
        "apps_light": reg_get(PERS, "AppsUseLightTheme", 1) == 1,
        "system_light": reg_get(PERS, "SystemUsesLightTheme", 0) == 1,
        "transparency": reg_get(PERS, "EnableTransparency", 1) == 1,
        "accent_taskbar": reg_get(PERS, "ColorPrevalence", 0) == 1,
        "accent": get_accent_hex(),
    }


def set_theme(apps_light, system_light, transparency, accent_taskbar):
    reg_set(PERS, "AppsUseLightTheme", int(apps_light))
    reg_set(PERS, "SystemUsesLightTheme", int(system_light))
    reg_set(PERS, "EnableTransparency", int(transparency))
    reg_set(PERS, "ColorPrevalence", int(accent_taskbar))
    reg_set(DWM, "ColorPrevalence", int(accent_taskbar))
    broadcast_setting_change("ImmersiveColorSet")


def get_accent_hex():
    v = reg_get(DWM, "AccentColor")
    if v is None:
        return "#0078D4"
    r, g, b = v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF
    return "#%02X%02X%02X" % (r, g, b)


def _shade(rgb, amount):
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    l = min(1, max(0, l + amount * (1 - l) if amount > 0 else l + amount * l))
    return tuple(int(round(c * 255)) for c in colorsys.hls_to_rgb(h, l, s))


def set_accent(hex_rgb):
    s = hex_rgb.lstrip("#")[-6:]
    rgb = tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    pal = [_shade(rgb, a) for a in (0.6, 0.4, 0.2, 0.0, -0.25, -0.45, -0.65, -0.8)]
    palette = b"".join(bytes([r, g, b, 0]) for r, g, b in pal)

    def abgr(c):
        return 0xFF000000 | (c[2] << 16) | (c[1] << 8) | c[0]

    reg_set(r"Control Panel\Desktop", "AutoColorization", 0)
    reg_set(ACC, "AccentPalette", palette, winreg.REG_BINARY)
    reg_set(ACC, "AccentColorMenu", abgr(pal[4]))
    reg_set(ACC, "StartColorMenu", abgr(pal[5]))
    reg_set(DWM, "AccentColor", abgr(rgb))
    reg_set(DWM, "ColorizationColor", 0xC4000000 | (rgb[0] << 16) | (rgb[1] << 8) | rgb[2])
    reg_set(DWM, "ColorizationAfterglow", 0xC4000000 | (rgb[0] << 16) | (rgb[1] << 8) | rgb[2])
    broadcast_setting_change("ImmersiveColorSet")


def restart_explorer():
    subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], creationflags=NO_WINDOW)
    subprocess.Popen(["explorer.exe"], creationflags=NO_WINDOW)


# ================================================================ автозапуск
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hidden'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    main = os.path.abspath(sys.argv[0])
    return f'"{exe}" "{main}" --hidden'


def set_autostart(on, name="Infinity Windows Visual"):
    reg_delete(RUN, "WinVisual")   # старое название
    if on:
        reg_set(RUN, name, autostart_command(), winreg.REG_SZ)
    else:
        reg_delete(RUN, name)


# ================================================================ окна программ (для своей панели задач)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.IsIconic.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wt.DWORD, ctypes.c_size_t]
user32.GetKeyboardLayout.argtypes = [wt.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.LCIDToLocaleName.argtypes = [wt.DWORD, wt.LPWSTR, ctypes.c_int, wt.DWORD]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow"}


def _cloaked(h):
    v = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(v), 4)
    return v.value != 0


def process_path(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def window_pid(h):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def list_app_windows(exclude_pids=()):
    """Окна, которые показываются на панели задач: [(hwnd, title, exe_path)]."""
    res = []

    @WNDENUMPROC
    def cb(h, _lp):
        if not user32.IsWindowVisible(h) or user32.GetWindow(h, 4):  # GW_OWNER
            return True
        ex = _GetWL(h, GWL_EXSTYLE)
        if ex & 0x80 and not ex & 0x40000:  # TOOLWINDOW без APPWINDOW
            return True
        n = user32.GetWindowTextLengthW(h)
        if n <= 0 or _cloaked(h):
            return True
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(h, cls, 128)
        if cls.value in SKIP_CLASSES:
            return True
        pid = window_pid(h)
        if pid in exclude_pids:
            return True
        title = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(h, title, n + 1)
        res.append((h, title.value, process_path(pid)))
        return True

    user32.EnumWindows(cb, 0)
    return res


def foreground_window():
    return user32.GetForegroundWindow()


def activate_window(h):
    if user32.IsIconic(h):
        user32.ShowWindow(h, 9)
    if not user32.SetForegroundWindow(h):
        user32.keybd_event(0x12, 0, 0, 0)       # Alt — снимает запрет на переключение
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(h)


def minimize_window(h):
    user32.ShowWindow(h, 6)


def close_window(h):
    user32.PostMessageW(h, 0x0010, 0, 0)


def press_keys(*vks):
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)


def open_start():
    press_keys(0x5B)


def keyboard_lang():
    h = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(h, None) if h else 0
    hkl = user32.GetKeyboardLayout(tid) or 0
    langid = hkl & 0xFFFF
    buf = ctypes.create_unicode_buffer(85)
    if kernel32.LCIDToLocaleName(langid, buf, 85, 0):
        return buf.value.split("-")[0].upper()
    return ""


def set_round_corners(hwnd, on=True):
    v = ctypes.c_int(2 if on else 1)
    try:
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(v), 4)
    except OSError:
        pass


# ---------------------------------------------------------------- панель задач Windows: показать/скрыть
def set_taskbar_visible(visible):
    for h in taskbar_windows():
        user32.ShowWindow(h, 5 if visible else 0)


def taskbar_is_visible():
    h = user32.FindWindowW("Shell_TrayWnd", None)
    return bool(h) and bool(user32.IsWindowVisible(h))


# ---------------------------------------------------------------- appbar: резерв места под свою панель
def appbar_set_bottom(hwnd, mon_rect, height):
    """Резервирует полосу снизу монитора; возвращает итоговый RECT (физ. пиксели)."""
    abd = APPBARDATA(cbSize=ctypes.sizeof(APPBARDATA))
    abd.hWnd = hwnd
    abd.uCallbackMessage = 0x0400 + 77
    shell32.SHAppBarMessage(0, ctypes.byref(abd))         # ABM_NEW
    x, y, w, h = mon_rect
    abd.uEdge = 3                                          # ABE_BOTTOM
    abd.rc = wt.RECT(x, y + h - height, x + w, y + h)
    shell32.SHAppBarMessage(2, ctypes.byref(abd))         # ABM_QUERYPOS
    abd.rc.top = abd.rc.bottom - height
    shell32.SHAppBarMessage(3, ctypes.byref(abd))         # ABM_SETPOS
    return abd.rc.left, abd.rc.top, abd.rc.right, abd.rc.bottom


def appbar_remove(hwnd):
    abd = APPBARDATA(cbSize=ctypes.sizeof(APPBARDATA))
    abd.hWnd = hwnd
    shell32.SHAppBarMessage(1, ctypes.byref(abd))


# ---------------------------------------------------------------- кнопки панели задач Windows 11
SEARCH = r"Software\Microsoft\Windows\CurrentVersion\Search"


def get_search_mode():
    return reg_get(SEARCH, "SearchboxTaskbarMode", 2)


def set_search_mode(v):
    reg_set(SEARCH, "SearchboxTaskbarMode", int(v))
    broadcast_setting_change("TraySettings")


def get_taskview():
    return reg_get(ADV, "ShowTaskViewButton", 1) == 1


def set_taskview(on):
    reg_set(ADV, "ShowTaskViewButton", int(on))
    broadcast_setting_change("TraySettings")


def get_widgets():
    return reg_get(ADV, "TaskbarDa", 1) == 1


def set_widgets(on):
    reg_set(ADV, "TaskbarDa", int(on))   # на новых сборках может быть запрещено (PermissionError)
    broadcast_setting_change("TraySettings")


if ctypes.sizeof(ctypes.c_void_p) == 8:
    _GetCL = user32.GetClassLongPtrW
else:
    _GetCL = user32.GetClassLongW
_GetCL.argtypes = [wt.HWND, ctypes.c_int]
_GetCL.restype = ctypes.c_size_t


def window_hicon(h):
    res = ctypes.c_size_t()
    for kind in (1, 2, 0):            # ICON_BIG, ICON_SMALL2, ICON_SMALL
        if user32.SendMessageTimeoutW(h, 0x007F, kind, 0, 0x2, 50, ctypes.byref(res)) and res.value:
            return res.value
    return _GetCL(h, -14) or _GetCL(h, -34)


# ================================================================ горячие клавиши
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
MODS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}


def register_hotkey(hwnd, hid, mods, vk):
    m = 0x4000  # MOD_NOREPEAT
    for x in mods:
        m |= MODS.get(x, 0)
    return bool(user32.RegisterHotKey(hwnd, hid, m, vk))


def unregister_hotkey(hwnd, hid):
    user32.UnregisterHotKey(hwnd, hid)


# ---------------------------------------------------------------- перехват одиночного нажатия Win
class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(wt.LPARAM, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = wt.LPARAM
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE


class WinKeyHook:
    """Одиночное нажатие Win вызывает callback вместо меню Пуск.
    Сочетания (Win+E, Win+D, Win+Shift+S…) продолжают работать как обычно."""

    def __init__(self, callback):
        self.callback = callback
        self.hook = None
        self._win_down = False
        self._combo = False
        self._proc = HOOKPROC(self._handler)

    def start(self):
        if not self.hook:
            self.hook = user32.SetWindowsHookExW(13, self._proc, kernel32.GetModuleHandleW(None), 0)
        return bool(self.hook)

    def stop(self):
        if self.hook:
            user32.UnhookWindowsHookEx(self.hook)
            self.hook = None

    def _handler(self, code, wparam, lparam):
        if code == 0:
            kb = KBDLLHOOKSTRUCT.from_address(lparam)
            injected = kb.flags & 0x10
            down = wparam in (0x100, 0x104)
            up = wparam in (0x101, 0x105)
            if not injected:
                if kb.vkCode in (0x5B, 0x5C):
                    if down:
                        if not self._win_down:
                            self._combo = False
                        self._win_down = True
                    elif up and self._win_down:
                        self._win_down = False
                        if not self._combo:
                            # маскируем: «невидимая» клавиша + отпускание Win — Пуск не откроется
                            user32.keybd_event(0xE8, 0, 0, 0)
                            user32.keybd_event(0xE8, 0, 2, 0)
                            user32.keybd_event(kb.vkCode, 0, 2, 0)
                            try:
                                self.callback()
                            except Exception:
                                pass
                            return 1
                elif self._win_down and down:
                    self._combo = True
        return user32.CallNextHookEx(None, code, wparam, lparam)


def open_start_real():
    """Настоящий «Пуск» Windows (наш перехват Win пропускает нажатия, сделанные программой)."""
    press_keys(0x5B)


# ================================================================ цвет выделения Windows (рамка мышкой, выделенный текст)
user32.SetSysColors.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(wt.DWORD)]
COLORS = r"Control Panel\Colors"


def get_selection_color():
    v = reg_get(COLORS, "Hilight", "0 120 215")
    try:
        r, g, b = (int(x) for x in str(v).split()[:3])
    except ValueError:
        r, g, b = 0, 120, 215
    return "#%02X%02X%02X" % (r, g, b)


def set_selection_color(hex_rgb, hot_hex=None):
    def rgb(h):
        s = h.lstrip("#")[-6:]
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = rgb(hex_rgb)
    hr, hg, hb = rgb(hot_hex) if hot_hex else (r, g, b)
    reg_set(COLORS, "Hilight", f"{r} {g} {b}", winreg.REG_SZ)
    reg_set(COLORS, "HotTrackingColor", f"{hr} {hg} {hb}", winreg.REG_SZ)
    ids = (ctypes.c_int * 2)(13, 26)          # COLOR_HIGHLIGHT, COLOR_HOTLIGHT
    vals = (wt.DWORD * 2)(r | (g << 8) | (b << 16), hr | (hg << 8) | (hb << 16))
    user32.SetSysColors(2, ids, vals)


def reset_selection_color():
    set_selection_color("#0078D7", "#0066CC")
