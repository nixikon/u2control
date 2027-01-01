"""Обновления через GitHub Releases: проверка новой версии, загрузка и установка portable-сборки.

Сеть используется только здесь (api.github.com / github.com) и только по запросу:
при запуске (если включена проверка) или по кнопке «Проверить обновления».

Сам процесс установки: архив релиза (U2Control-<версия>-win64.zip) скачивается во временную
папку, распаковывается, после чего запускается скрытый PowerShell-скрипт: он ждёт выхода
текущего процесса, копирует новые файлы поверх папки с программой (не затрагивая data\
с настройками и бэкапами) и запускает U2Control.exe заново.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib import request

from . import __version__

GITHUB_OWNER = "nixikon"
GITHUB_REPO = "u2control"
RELEASES_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
REPO_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
USER_AGENT = "U2Control-Updater"


# --------------------------------------------------------------------------- версии
def parse_version(text: str) -> tuple[int, ...]:
    """'v0.0.1' / '0.0.1' / 'U2Control 0.0.1-beta' -> (0, 0, 1)."""
    s = str(text or "")
    m = re.search(r"(\d+(?:\.\d+)+)", s)          # сначала версия вида 0.10.2 (не цифра из названия)
    if m:
        return tuple(int(x) for x in m.group(1).split(".")[:4])
    nums = re.findall(r"\d+", s)
    return tuple(int(n) for n in nums[:4]) if nums else (0,)


def is_newer(latest_tag: str, current_version: str) -> bool:
    """Строго новее ли версия из тега релиза, чем текущая."""
    return parse_version(latest_tag) > parse_version(current_version)


def display_version(tag: str) -> str:
    s = str(tag or "").strip()
    return s[1:] if s[:1] in ("v", "V") else s


# --------------------------------------------------------------------------- релиз
@dataclass
class ReleaseInfo:
    tag: str
    name: str
    notes: str
    html_url: str
    published_at: str = ""
    assets: list[dict] = field(default_factory=list)

    @property
    def version(self) -> str:
        return display_version(self.tag)

    def asset_for_update(self) -> dict | None:
        """Zip-архив сборки Windows из ассетов релиза (предпочитает имя с win)."""
        zips = [a for a in self.assets if str(a.get("name", "")).lower().endswith(".zip") and a.get("url")]
        for a in zips:
            if "win" in str(a["name"]).lower():
                return a
        return zips[0] if zips else None


def parse_release(data: dict) -> ReleaseInfo:
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    assets = []
    for a in data.get("assets") or []:
        if isinstance(a, dict):
            assets.append({"name": str(a.get("name", "")), "url": str(a.get("browser_download_url", "")),
                           "size": int(a.get("size") or 0)})
    return ReleaseInfo(tag=tag, name=str(data.get("name") or tag), notes=str(data.get("body") or ""),
                       html_url=str(data.get("html_url") or RELEASES_PAGE),
                       published_at=str(data.get("published_at") or ""), assets=assets)


def fetch_latest_release(timeout: float = 6.0) -> ReleaseInfo:
    """Последний опубликованный релиз (черновики и предрелизы GitHub не отдаёт в latest)."""
    req = request.Request(RELEASES_API, headers={
        "User-Agent": f"{USER_AGENT}/{__version__}",
        "Accept": "application/vnd.github+json",
    })
    with request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    return parse_release(data if isinstance(data, dict) else {})


def check_for_update(current: str | None = None, timeout: float = 6.0) -> ReleaseInfo | None:
    """ReleaseInfo, если на GitHub есть релиз новее current, иначе None. Исключения — на вызывающем."""
    cur = current or __version__
    rel = fetch_latest_release(timeout)
    if rel.tag and is_newer(rel.tag, cur):
        return rel
    return None


# --------------------------------------------------------------------------- загрузка и установка
def download_file(url: str, dest: Path, progress=None, timeout: float = 30.0) -> Path:
    """Скачать файл; progress(получено, всего) вызывается по мере загрузки."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = request.Request(url, headers={"User-Agent": f"{USER_AGENT}/{__version__}"})
    with request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress is not None:
                progress(done, total)
    return dest


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_dir() -> Path | None:
    """Папка с U2Control.exe (только для собранной версии)."""
    return Path(sys.executable).resolve().parent if is_frozen() else None


def extract_update(zip_path: Path, work: Path | None = None) -> tuple[Path, Path]:
    """Распаковать архив обновления; вернуть (рабочая папка, папка с U2Control.exe)."""
    work = Path(work) if work is not None else Path(tempfile.mkdtemp(prefix="u2control_update_"))
    extract = work / "new"
    extract.mkdir(parents=True, exist_ok=True)
    base = extract.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            target = (extract / name).resolve()
            if target != base and base not in target.parents:
                raise ValueError("некорректный путь в архиве обновления")
        z.extractall(extract)
    exes = sorted(extract.rglob("U2Control.exe"))
    if not exes:
        raise ValueError("в архиве обновления нет U2Control.exe")
    # предпочитаем файл в корне архива (U2Control/U2Control.exe)
    exe = min(exes, key=lambda p: len(p.parts))
    return work, exe.parent


_PS_SCRIPT = r"""$ErrorActionPreference = 'Continue'
$targetPid = __PID__
$src = '__SRC__'
$dst = '__DST__'
$exe = '__EXE__'
$work = '__WORK__'
$log = Join-Path $env:TEMP 'u2control_update.log'
"[$([DateTime]::Now.ToString('s'))] waiting for pid $targetPid" | Out-File -FilePath $log -Encoding utf8
try {
    while (Get-Process -Id $targetPid -ErrorAction SilentlyContinue) { Start-Sleep -Milliseconds 250 }
} catch { }
Start-Sleep -Milliseconds 500
"[$([DateTime]::Now.ToString('s'))] copying $src -> $dst" | Out-File -FilePath $log -Append -Encoding utf8
& robocopy.exe $src $dst /E /R:3 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
$code = $LASTEXITCODE
"[$([DateTime]::Now.ToString('s'))] robocopy exit code $code" | Out-File -FilePath $log -Append -Encoding utf8
if ($code -lt 8) {
    try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } catch { }
    if (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe }
}
"""


def _ps_quote(text: str) -> str:
    return str(text).replace("'", "''")


def prepare_update(zip_path: Path, target_dir: Path, pid: int) -> Path:
    """Распаковать архив и запустить скрытый скрипт замены файлов после выхода процесса ``pid``.

    Файлы копируются поверх ``target_dir`` (папка пользовательских данных data\\ не затрагивается),
    затем U2Control.exe запускается заново. Возвращает путь к скрипту.
    """
    work, src_root = extract_update(Path(zip_path))
    script = work / "apply_update.ps1"
    body = (_PS_SCRIPT.replace("__PID__", str(int(pid)))
            .replace("__SRC__", _ps_quote(src_root))
            .replace("__DST__", _ps_quote(target_dir))
            .replace("__EXE__", _ps_quote(target_dir / "U2Control.exe"))
            .replace("__WORK__", _ps_quote(work)))
    script.write_text(body, encoding="utf-8-sig")
    # только CREATE_NO_WINDOW: окно консоли не появляется, а скрипт продолжает работать после выхода приложения
    flags = 0x08000000
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-File", str(script)], creationflags=flags, close_fds=True)
    return script
