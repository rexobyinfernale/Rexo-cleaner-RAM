#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Noyau du RAM Cleaner : analyse, classification, trim et kill.

Utilise par l'interface PySide6 (ram_cleaner_gui.py) et par le CLI (ram_cleaner.py).
Aucune dependance externe, uniquement l'API Windows via ctypes.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import datetime as _dt
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

MB = 1024 * 1024
GB = 1024 * MB

# ---------------------------------------------------------------------------
# Emplacements (compatibles PyInstaller --onefile)
# ---------------------------------------------------------------------------

def app_dir() -> Path:
    """Dossier de l'exe (ou du script) : la ou vivent les fichiers utilisateur."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def rules_path() -> Path:
    return app_dir() / "ram_rules.json"


def log_path() -> Path:
    return app_dir() / "ram_cleaner.log"


# ---------------------------------------------------------------------------
# Constantes / API Windows
# ---------------------------------------------------------------------------

PROCESS_TERMINATE = 0x0001
PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SYNCHRONIZE = 0x00100000
TOKEN_QUERY = 0x0008
TokenUser = 1
GW_OWNER = 4

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", w.DWORD),
        ("dwMemoryLoad", w.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", w.DWORD),
        ("PageFaultCount", w.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", w.DWORD)]


class TOKEN_USER(ctypes.Structure):
    _fields_ = [("User", SID_AND_ATTRIBUTES)]


kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
kernel32.GlobalMemoryStatusEx.restype = w.BOOL
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.CloseHandle.restype = w.BOOL
kernel32.GetCurrentProcess.restype = w.HANDLE
kernel32.GetCurrentProcessId.restype = w.DWORD
kernel32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
kernel32.TerminateProcess.restype = w.BOOL
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
kernel32.WaitForSingleObject.restype = w.DWORD
kernel32.QueryFullProcessImageNameW.argtypes = [
    w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = w.BOOL
kernel32.GetProcessTimes.argtypes = [
    w.HANDLE,
    ctypes.POINTER(w.FILETIME),
    ctypes.POINTER(w.FILETIME),
    ctypes.POINTER(w.FILETIME),
    ctypes.POINTER(w.FILETIME),
]
kernel32.GetProcessTimes.restype = w.BOOL
kernel32.ProcessIdToSessionId.argtypes = [w.DWORD, ctypes.POINTER(w.DWORD)]
kernel32.ProcessIdToSessionId.restype = w.BOOL
kernel32.SetProcessWorkingSetSize.argtypes = [w.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
kernel32.SetProcessWorkingSetSize.restype = w.BOOL
kernel32.LocalFree.argtypes = [ctypes.c_void_p]
kernel32.LocalFree.restype = ctypes.c_void_p
try:
    kernel32.IsProcessCritical.argtypes = [w.HANDLE, ctypes.POINTER(w.BOOL)]
    kernel32.IsProcessCritical.restype = w.BOOL
except AttributeError:  # Windows < 8.1
    kernel32.IsProcessCritical = None  # type: ignore[assignment]

psapi.EnumProcesses.argtypes = [ctypes.POINTER(w.DWORD), w.DWORD, ctypes.POINTER(w.DWORD)]
psapi.EnumProcesses.restype = w.BOOL
psapi.GetProcessMemoryInfo.argtypes = [
    w.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), w.DWORD
]
psapi.GetProcessMemoryInfo.restype = w.BOOL
psapi.EmptyWorkingSet.argtypes = [w.HANDLE]
psapi.EmptyWorkingSet.restype = w.BOOL

user32.IsWindowVisible.argtypes = [w.HWND]
user32.IsWindowVisible.restype = w.BOOL
user32.GetWindow.argtypes = [w.HWND, w.UINT]
user32.GetWindow.restype = w.HWND
user32.GetWindowTextLengthW.argtypes = [w.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.GetWindowThreadProcessId.restype = w.DWORD

advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
advapi32.OpenProcessToken.restype = w.BOOL
advapi32.GetTokenInformation.argtypes = [
    w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)
]
advapi32.GetTokenInformation.restype = w.BOOL
advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
advapi32.ConvertSidToStringSidW.restype = w.BOOL


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Formatage
# ---------------------------------------------------------------------------

def human(nbytes: float) -> str:
    nbytes = float(nbytes or 0)
    if nbytes >= GB:
        return f"{nbytes / GB:.2f}".replace(".", ",") + " Go"
    if nbytes >= MB:
        return f"{nbytes / MB:.0f} Mo"
    if nbytes >= 1024:
        return f"{nbytes / 1024:.0f} Ko"
    return f"{nbytes:.0f} o"


def human_short(nbytes: float) -> str:
    """Version compacte pour les cartes : 4,2 Go / 480 Mo."""
    nbytes = float(nbytes or 0)
    if nbytes >= GB:
        return f"{nbytes / GB:.1f}".replace(".", ",") + " Go"
    if nbytes >= MB:
        return f"{nbytes / MB:.0f} Mo"
    return f"{nbytes / 1024:.0f} Ko"


def human_age(minutes: float) -> str:
    if minutes < 1:
        return "a l'instant"
    if minutes < 60:
        return f"{minutes:.0f} min"
    hours = minutes / 60
    if hours < 24:
        h = int(hours)
        m = int(minutes - h * 60)
        return f"{h} h {m:02d}"
    return f"{hours / 24:.0f} j"


# ---------------------------------------------------------------------------
# Journal
# ---------------------------------------------------------------------------

def log(line: str) -> None:
    try:
        with log_path().open("a", encoding="utf-8") as fh:
            fh.write(f"{_dt.datetime.now():%Y-%m-%d %H:%M:%S}  {line}\n")
    except OSError:
        pass


def read_log(limit: int = 400) -> str:
    try:
        lines = log_path().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-limit:])


# ---------------------------------------------------------------------------
# Regles
# ---------------------------------------------------------------------------

HARD_PROTECTED_NAMES = {
    "system", "registry", "memory compression", "secure system", "idle",
    "explorer.exe", "dwm.exe", "winlogon.exe", "csrss.exe", "wininit.exe",
    "services.exe", "lsass.exe", "smss.exe", "svchost.exe", "fontdrvhost.exe",
    "lsaiso.exe", "audiodg.exe", "sihost.exe", "taskhostw.exe", "ctfmon.exe",
    "conhost.exe", "dllhost.exe", "runtimebroker.exe", "applicationframehost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
    "searchhost.exe", "searchapp.exe", "searchui.exe", "searchindexer.exe",
    "msmpeng.exe", "nissrv.exe", "mpdefendercoreservice.exe",
    "securityhealthservice.exe", "securityhealthsystray.exe", "sgrmbroker.exe",
    "useroobebroker.exe", "spoolsv.exe", "wmiprvse.exe", "wudfhost.exe",
    "dashost.exe", "wlanext.exe", "compattelrunner.exe", "trustedinstaller.exe",
    "tiworker.exe", "wusa.exe", "backgroundtaskhost.exe", "sppsvc.exe",
    "python.exe", "pythonw.exe", "py.exe", "pyw.exe", "node.exe",
    "cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe",
    "openconsole.exe", "wt.exe", "wsl.exe", "bash.exe",
    "ramcleaner.exe", "ram_cleaner_gui.exe",
}

DEFAULT_PROTECTED_PATTERNS = [
    r"^msmpeng", r"^nissrv", r"^mpdefender", r"^securityhealth",
    r"^(avast|avgsvc|avgnt|avp|kav|kavfs|ekrn|egui|bdagent|vsserv|mbam|"
    r"mbcloud|mcshield|mcafee|nortonsecurity|sophos|savservice|sentinelservice|"
    r"esetservice|epfw|pavsrv|psanhost|avguard)$",
    r"^nvcontainer", r"^nvdisplay", r"^nvsphelper", r"^nvtray",
    r"^rtkauduservice", r"^rtkaud", r"^realtek", r"^igfx", r"^amdfendr",
    r"^amdow", r"^radeon", r"^catalyst",
    r"^audiodg", r"^sound", r"^wave",
    r"^steam", r"^discord", r"^spotify", r"^slack", r"^zoom", r"^teams",
    r"^ms-teams", r"^telegram", r"^whatsapp", r"^signal", r"^skype",
    r"^code", r"^devenv", r"^idea64", r"^pycharm", r"^androidstudio",
    r"^chrome", r"^msedge", r"^firefox", r"^brave", r"^opera", r"^vivaldi",
    r"^vlc", r"^obs64", r"^obs32", r"^overwolf", r"^battle",
    r"^riotclientservices", r"^epicgameslauncher", r"^galaxyclient",
    r"^origin", r"^eadesktop", r"^ubisoft",
    r"^onedrive\.exe$", r"^dropbox\.exe$", r"^googledrivefs",
    r"^everything\.exe$", r"^sharex", r"^lightshot", r"^greenshot",
    r"^winword", r"^excel", r"^powerpnt", r"^outlook", r"^onenote",
    r"^acrobat", r"^acrord32", r"^notepad", r"^wordpad",
]

DEFAULT_BLOAT_PATTERNS = [
    r"^googleupdate\.exe$",
    r"^googlecrashhandler(64)?\.exe$",
    r"^microsoftedgeupdate\.exe$",
    r"^microsoftedgeupdatem\.exe$",
    r"^edgeupdate\.exe$",
    r"^msedgeupdate.*\.exe$",
    r"^adobeipcbroker\.exe$",
    r"^adobe.*update.*\.exe$",
    r"^adobeupdateservice\.exe$",
    r"^armoury.*update.*\.exe$",
    r"^asusupdate.*\.exe$",
    r"^jusched\.exe$",
    r"^onedrivestandaloneupdater\.exe$",
    r"^dropboxupdate\.exe$",
    r"^officeclicktorun\.exe$",
    r"^ms-teamsupdate.*\.exe$",
    r"^teamsupdate.*\.exe$",
    r"^braveupdate.*\.exe$",
    r"^opera.*auto.*update.*\.exe$",
    r"^ccleaner.*\.exe$",
    r"^driverbooster.*\.exe$",
    r"^widgetservice\.exe$",
    r"^widgets\.exe$",
    r"^copilot\.exe$",
    r"^crossdevicessvc\.exe$",
    r"^gamebarftserver\.exe$",
    r"^xboxgamebar.*\.exe$",
    r"^gamebarwidgets.*\.exe$",
    r"^microsoft\.yourphone.*\.exe$",
    r"^phoneexperiencehost\.exe$",
    r"^yourphone\.exe$",
    r"^nvidia web helper\.exe$",
    r"^nodejs.*updater.*\.exe$",
    r"^epicwebhelper\.exe$",
]


@dataclass
class Rules:
    protected: list[re.Pattern[str]]
    bloat: list[re.Pattern[str]]
    notes: list[str]

    @classmethod
    def load(cls) -> "Rules":
        protected_src = list(DEFAULT_PROTECTED_PATTERNS)
        bloat_src = list(DEFAULT_BLOAT_PATTERNS)
        notes: list[str] = []
        path = rules_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                extra = data.get("protected_patterns")
                if isinstance(extra, list):
                    protected_src += [str(x) for x in extra]
                bloat_json = data.get("bloat_patterns")
                if isinstance(bloat_json, list) and bloat_json:
                    bloat_src = [str(x) for x in bloat_json]
            except (OSError, ValueError) as exc:
                notes.append(f"ram_rules.json illisible ({exc}) : regles par defaut.")
        else:
            try:
                path.write_text(
                    json.dumps(
                        {
                            "_comment": (
                                "bloat_patterns : si non vide, REMPLACE la liste du "
                                "programme. protected_patterns : s'AJOUTE a la liste "
                                "de securite."
                            ),
                            "protected_patterns": [],
                            "bloat_patterns": [],
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except OSError:
                pass

        def comp(src: Sequence[str]) -> list[re.Pattern[str]]:
            out = []
            for pat in src:
                try:
                    out.append(re.compile(pat, re.IGNORECASE))
                except re.error:
                    notes.append(f"motif invalide ignore : {pat}")
            return out

        return cls(comp(protected_src), comp(bloat_src), notes)

    def is_protected(self, name: str) -> bool:
        low = name.lower()
        if low in HARD_PROTECTED_NAMES:
            return True
        return any(rx.search(low) for rx in self.protected)

    def is_bloat(self, name: str) -> bool:
        low = name.lower()
        return any(rx.search(low) for rx in self.bloat)


# ---------------------------------------------------------------------------
# Processus
# ---------------------------------------------------------------------------

PROTEGE = "protege"
SUR = "sur"
INCONNU = "inconnu"

VERDICT_LABEL = {PROTEGE: "Protege", SUR: "Inutile", INCONNU: "Inconnu"}


@dataclass
class Proc:
    pid: int
    name: str
    path: str
    working_set: int
    private: int
    session: int
    started: _dt.datetime | None
    has_window: bool
    critical: bool
    same_user: bool
    verdict: str = ""
    reason: str = ""

    @property
    def age_minutes(self) -> float:
        if not self.started:
            return 0.0
        return max(0.0, (_dt.datetime.now() - self.started).total_seconds() / 60.0)


_current_sid: str | None = None


def _token_sid(hproc: int) -> str | None:
    token = w.HANDLE()
    if not advapi32.OpenProcessToken(hproc, TOKEN_QUERY, ctypes.byref(token)):
        return None
    try:
        size = w.DWORD()
        advapi32.GetTokenInformation(token, TokenUser, None, 0, ctypes.byref(size))
        if not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, TokenUser, buf, size, ctypes.byref(size)):
            return None
        tu = ctypes.cast(buf, ctypes.POINTER(TOKEN_USER)).contents
        out = w.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(tu.User.Sid, ctypes.byref(out)):
            return None
        try:
            return out.value
        finally:
            kernel32.LocalFree(out)
    finally:
        kernel32.CloseHandle(token)


def current_sid() -> str | None:
    global _current_sid
    if _current_sid is None:
        _current_sid = _token_sid(kernel32.GetCurrentProcess())
    return _current_sid


def enum_pids() -> list[int]:
    count = 4096
    while count <= 1 << 20:
        arr = (w.DWORD * count)()
        needed = w.DWORD()
        if not psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed)):
            raise ctypes.WinError(ctypes.get_last_error())
        n = needed.value // ctypes.sizeof(w.DWORD)
        if n < count:
            return [arr[i] for i in range(n) if arr[i]]
        count *= 2
    raise RuntimeError("EnumProcesses : trop de processus")


def visible_window_pids() -> set[int]:
    pids: set[int] = set()
    proto = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def _cb(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            if user32.GetWindow(hwnd, GW_OWNER):
                return True
            if user32.GetWindowTextLengthW(hwnd) == 0:
                return True
            pid = w.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value:
                pids.add(pid.value)
        except Exception:
            pass
        return True

    callback = proto(_cb)
    user32.EnumWindows.argtypes = [proto, w.LPARAM]
    user32.EnumWindows.restype = w.BOOL
    user32.EnumWindows(callback, 0)
    return pids


def open_proc(pid: int, access: int) -> int | None:
    return kernel32.OpenProcess(access, False, pid) or None


def _name_from_handle(h: int) -> str:
    size = w.DWORD(1024)
    buf = ctypes.create_unicode_buffer(size.value)
    if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
        return ""
    return os.path.basename(buf.value)


def _path_from_handle(h: int) -> str:
    size = w.DWORD(2048)
    buf = ctypes.create_unicode_buffer(size.value)
    if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
        return ""
    return buf.value


def _counters(h: int) -> tuple[int, int]:
    c = PROCESS_MEMORY_COUNTERS_EX()
    c.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
    if psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
        return c.WorkingSetSize, (c.PrivateUsage or c.PagefileUsage)
    return 0, 0


def _start_time(h: int) -> _dt.datetime | None:
    times = [w.FILETIME() for _ in range(4)]
    if not kernel32.GetProcessTimes(h, *[ctypes.byref(t) for t in times]):
        return None
    created = times[0]
    ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
    if not ticks:
        return None
    try:
        return _dt.datetime.fromtimestamp(ticks / 10_000_000 - 11644473600)
    except (OverflowError, OSError, ValueError):
        return None


def proc_name(pid: int) -> str:
    h = open_proc(pid, PROCESS_QUERY_LIMITED_INFORMATION)
    if not h:
        return ""
    try:
        return _name_from_handle(h)
    finally:
        kernel32.CloseHandle(h)


INSTALL_DIRS = tuple(
    d for d in (
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), ""),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), ""),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", ""),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", ""),
    ) if d
)


def is_windows_component(path: str) -> bool:
    if not path:
        return False
    win = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "")
    return path.lower().startswith(win.lower())


def is_installed_app(path: str) -> bool:
    if not path:
        return False
    low = path.lower()
    return any(low.startswith(d.lower()) for d in INSTALL_DIRS)


def classify(p: Proc, rules: Rules) -> None:
    if p.name.lower() in HARD_PROTECTED_NAMES:
        p.verdict, p.reason = PROTEGE, "processus systeme"
    elif p.critical:
        p.verdict, p.reason = PROTEGE, "critique pour Windows"
    elif p.session == 0:
        p.verdict, p.reason = PROTEGE, "service Windows"
    elif not p.same_user:
        p.verdict, p.reason = PROTEGE, "autre compte utilisateur"
    elif p.has_window:
        p.verdict, p.reason = PROTEGE, "fenetre ouverte"
    elif rules.is_protected(p.name):
        p.verdict, p.reason = PROTEGE, "appli que tu utilises"
    elif rules.is_bloat(p.name):
        p.verdict, p.reason = SUR, "tache de fond inutile"
    elif is_windows_component(p.path):
        p.verdict, p.reason = PROTEGE, "composant Windows"
    elif is_installed_app(p.path):
        p.verdict, p.reason = PROTEGE, "application installee"
    else:
        p.verdict, p.reason = INCONNU, "arriere-plan non reconnu"


def scan(rules: Rules | None = None, include_protected: bool = True) -> list[Proc]:
    """Photographie des processus, tries par RAM decroissante."""
    rules = rules or Rules.load()
    win_pids = visible_window_pids()
    me = os.getpid()
    try:
        parent = os.getppid()
    except Exception:
        parent = me
    my_sid = current_sid()

    procs: list[Proc] = []
    for pid in enum_pids():
        if pid in (0, 4, me, parent):
            continue
        h = open_proc(
            pid,
            PROCESS_QUERY_LIMITED_INFORMATION
            | PROCESS_QUERY_INFORMATION
            | PROCESS_SET_QUOTA
            | SYNCHRONIZE,
        ) or open_proc(pid, PROCESS_QUERY_LIMITED_INFORMATION)
        if not h:
            continue
        try:
            name = _name_from_handle(h)
            if not name:
                continue
            ws, priv = _counters(h)
            session = 0
            sid = w.DWORD()
            if kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)):
                session = sid.value
            critical = False
            if kernel32.IsProcessCritical is not None:
                flag = w.BOOL(False)
                if kernel32.IsProcessCritical(h, ctypes.byref(flag)):
                    critical = bool(flag.value)
            path = _path_from_handle(h)
            started = _start_time(h)
        finally:
            kernel32.CloseHandle(h)

        same_user = True
        if my_sid is not None:
            h2 = open_proc(pid, PROCESS_QUERY_INFORMATION)
            if h2:
                try:
                    sid_str = _token_sid(h2)
                    if sid_str is not None:
                        same_user = sid_str == my_sid
                finally:
                    kernel32.CloseHandle(h2)

        p = Proc(
            pid=pid,
            name=name,
            path=path,
            working_set=ws,
            private=priv,
            session=session,
            started=started,
            has_window=pid in win_pids,
            critical=critical,
            same_user=same_user,
        )
        classify(p, rules)
        if include_protected or p.verdict != PROTEGE:
            procs.append(p)

    procs.sort(key=lambda x: x.working_set, reverse=True)
    return procs


# ---------------------------------------------------------------------------
# Memoire
# ---------------------------------------------------------------------------

def memory() -> dict:
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {
        "total": ms.ullTotalPhys,
        "free": ms.ullAvailPhys,
        "used": ms.ullTotalPhys - ms.ullAvailPhys,
        "percent": int(ms.dwMemoryLoad),
        "commit_total": ms.ullTotalPageFile,
        "commit_free": ms.ullAvailPageFile,
    }


# ---------------------------------------------------------------------------
# Trim / kill
# ---------------------------------------------------------------------------

@dataclass
class TrimItem:
    proc: Proc
    before: int
    after: int
    ok: bool

    @property
    def freed(self) -> int:
        return max(0, self.before - self.after)


def trim(
    procs: Iterable[Proc],
    min_mb: int = 40,
    progress: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> list[TrimItem]:
    """Vide les working sets des processus non proteges au-dessus du seuil."""
    threshold = max(0, min_mb) * MB
    targets = [p for p in procs if p.verdict != PROTEGE and p.working_set >= threshold]
    results: list[TrimItem] = []
    for i, p in enumerate(targets, 1):
        if should_stop and should_stop():
            break
        h = open_proc(p.pid, PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA) or open_proc(
            p.pid, PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA
        )
        if not h:
            results.append(TrimItem(p, p.working_set, p.working_set, False))
            continue
        try:
            before = _counters(h)[0]
            ok = bool(psapi.EmptyWorkingSet(h))
            if not ok:
                ok = bool(
                    kernel32.SetProcessWorkingSetSize(
                        h, ctypes.c_size_t(-1), ctypes.c_size_t(-1)
                    )
                )
            after = _counters(h)[0] if ok else before
        finally:
            kernel32.CloseHandle(h)
        results.append(TrimItem(p, before, after, ok))
        if progress:
            progress(f"{p.name} ({p.pid}) : {human(before)} -> {human(after)}")
    return results


def terminate(p: Proc, expected_name: str | None = None) -> tuple[bool, str]:
    """Tue un processus apres avoir reverifie son nom (anti-reutilisation de PID)."""
    expected = expected_name or p.name
    if p.pid in (0, 4) or p.pid in {os.getpid(), os.getppid()}:
        return False, "processus protege"
    current = proc_name(p.pid)
    if not current:
        return False, "deja termine"
    if current.lower() != expected.lower():
        return False, "PID reutilise entre-temps"
    h = open_proc(
        p.pid, PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    )
    if not h:
        return False, "acces refuse (lance en administrateur ?)"
    try:
        if not kernel32.TerminateProcess(h, 1):
            return False, f"echec Windows ({ctypes.get_last_error()})"
        kernel32.WaitForSingleObject(h, 3000)
        return True, "termine"
    finally:
        kernel32.CloseHandle(h)


@dataclass
class KillResult:
    proc: Proc
    ok: bool
    message: str


def kill_all(
    procs: Iterable[Proc],
    progress: Callable[[Proc, bool, str], None] | None = None,
) -> list[KillResult]:
    results: list[KillResult] = []
    for p in procs:
        ok, msg = terminate(p)
        results.append(KillResult(p, ok, msg))
        log(f"{'KILL' if ok else 'FAIL'} {p.pid} {p.name} ({human(p.working_set)}) {msg}")
        if progress:
            progress(p, ok, msg)
    return results


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------

@dataclass
class Summary:
    total_procs: int
    bloat: list[Proc]
    unknown: list[Proc]
    protected_count: int
    bloat_bytes: int
    trim_bytes: int
    trim_count: int

    @property
    def bloat_count(self) -> int:
        return len(self.bloat)


def summarize(procs: Sequence[Proc], min_mb: int = 40) -> Summary:
    bloat = [p for p in procs if p.verdict == SUR]
    unknown = [p for p in procs if p.verdict == INCONNU]
    protected = sum(1 for p in procs if p.verdict == PROTEGE)
    threshold = max(0, min_mb) * MB
    trimmable = [p for p in procs if p.verdict != PROTEGE and p.working_set >= threshold]
    return Summary(
        total_procs=len(procs),
        bloat=bloat,
        unknown=unknown,
        protected_count=protected,
        bloat_bytes=sum(p.working_set for p in bloat),
        trim_bytes=sum(p.working_set for p in trimmable),
        trim_count=len(trimmable),
    )
