"""Доступ к HID-устройствам Windows через setupapi/hid.dll (ctypes), без сторонних пакетов.

Умеет перечислять HID-интерфейсы (VID/PID, usage page, строки), открывать
устройство и обмениваться 64-байтными отчётами через overlapped I/O с таймаутами.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
hid = ctypes.WinDLL("hid", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
ERROR_IO_PENDING = 997
ERROR_NO_MORE_ITEMS = 259
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID),
                ("Flags", wintypes.DWORD), ("Reserved", ctypes.c_size_t)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wintypes.ULONG), ("VendorID", wintypes.USHORT),
                ("ProductID", wintypes.USHORT), ("VersionNumber", wintypes.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wintypes.USHORT), ("UsagePage", wintypes.USHORT),
                ("InputReportByteLength", wintypes.USHORT), ("OutputReportByteLength", wintypes.USHORT),
                ("FeatureReportByteLength", wintypes.USHORT), ("Reserved", wintypes.USHORT * 17),
                ("NumberLinkCollectionNodes", wintypes.USHORT), ("NumberInputButtonCaps", wintypes.USHORT),
                ("NumberInputValueCaps", wintypes.USHORT), ("NumberInputDataIndices", wintypes.USHORT),
                ("NumberOutputButtonCaps", wintypes.USHORT), ("NumberOutputValueCaps", wintypes.USHORT),
                ("NumberOutputDataIndices", wintypes.USHORT), ("NumberFeatureButtonCaps", wintypes.USHORT),
                ("NumberFeatureValueCaps", wintypes.USHORT), ("NumberFeatureDataIndices", wintypes.USHORT)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                ("hEvent", wintypes.HANDLE)]


setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                 wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wintypes.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                      ctypes.c_void_p, wintypes.DWORD,
                                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetAttributes.restype = wintypes.BOOL
hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_GetPreparsedData.restype = wintypes.BOOL
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidD_FreePreparsedData.restype = wintypes.BOOL
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidP_GetCaps.restype = wintypes.ULONG
hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
hid.HidD_GetProductString.restype = wintypes.BOOL
hid.HidD_GetManufacturerString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
hid.HidD_GetManufacturerString.restype = wintypes.BOOL

kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                 wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(OVERLAPPED)]
kernel32.ReadFile.restype = wintypes.BOOL
kernel32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(OVERLAPPED)]
kernel32.WriteFile.restype = wintypes.BOOL
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.GetOverlappedResult.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED),
                                         ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
kernel32.GetOverlappedResult.restype = wintypes.BOOL
kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED)]
kernel32.CancelIoEx.restype = wintypes.BOOL
kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
kernel32.ResetEvent.restype = wintypes.BOOL


class HidError(OSError):
    pass


@dataclass(frozen=True)
class HidInfo:
    path: str
    vid: int
    pid: int
    version: int
    usage_page: int
    usage: int
    product: str
    manufacturer: str
    input_len: int
    output_len: int
    feature_len: int

    @property
    def id(self) -> str:
        return f"{self.vid:04X}:{self.pid:04X}"

    @property
    def instance(self) -> str:
        """Короткий идентификатор экземпляра из пути вида \\\\?\\hid#vid_2dc8&pid_310b&mi_02#..."""
        p = self.path.lower()
        if p.startswith("\\\\?\\hid#"):
            body = p[len("\\\\?\\hid#"):]
            parts = body.split("#")
            return "HID\\" + parts[0].upper() + ("\\" + parts[2].upper() if len(parts) > 3 else "")
        return self.path


def _product_string(handle, getter) -> str:
    buf = ctypes.create_unicode_buffer(256)
    if getter(handle, buf, ctypes.sizeof(buf)):
        return buf.value
    return ""


def enumerate_hid() -> list[HidInfo]:
    """Все подключённые HID-интерфейсы (top-level collections)."""
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    out: list[HidInfo] = []
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                         DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if hdev in (None, INVALID_HANDLE_VALUE):
        return out
    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid), idx, ctypes.byref(iface)):
                break
            idx += 1
            need = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(iface), None, 0, ctypes.byref(need), None)
            if need.value <= 0:
                continue
            buf = ctypes.create_string_buffer(need.value)
            # cbSize = 8 на x64 (DWORD + WCHAR[1] с выравниванием), 6 на x86
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(iface), buf, need.value,
                                                              ctypes.byref(need), None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + ctypes.sizeof(ctypes.c_uint32))
            info = _query(path)
            if info is not None:
                out.append(info)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return out


def _query(path: str) -> HidInfo | None:
    handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if handle in (None, INVALID_HANDLE_VALUE):
        return None
    try:
        attrs = HIDD_ATTRIBUTES()
        attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
        if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
            return None
        usage_page = usage = 0
        in_len = out_len = feat_len = 0
        pp = ctypes.c_void_p()
        if hid.HidD_GetPreparsedData(handle, ctypes.byref(pp)) and pp.value:
            try:
                caps = HIDP_CAPS()
                if hid.HidP_GetCaps(pp, ctypes.byref(caps)) == 0x00110000:  # HIDP_STATUS_SUCCESS
                    usage_page, usage = caps.UsagePage, caps.Usage
                    in_len, out_len, feat_len = (caps.InputReportByteLength, caps.OutputReportByteLength,
                                                 caps.FeatureReportByteLength)
            finally:
                hid.HidD_FreePreparsedData(pp)
        return HidInfo(path=path, vid=attrs.VendorID, pid=attrs.ProductID, version=attrs.VersionNumber,
                       usage_page=usage_page, usage=usage, product=_product_string(handle, hid.HidD_GetProductString),
                       manufacturer=_product_string(handle, hid.HidD_GetManufacturerString),
                       input_len=in_len, output_len=out_len, feature_len=feat_len)
    finally:
        kernel32.CloseHandle(handle)


class HidDevice:
    """Открытое HID-устройство: overlapped чтение/запись отчётов с таймаутами."""

    def __init__(self, info: HidInfo):
        self.info = info
        self._handle = kernel32.CreateFileW(info.path, GENERIC_READ | GENERIC_WRITE,
                                            FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING,
                                            FILE_FLAG_OVERLAPPED, None)
        if self._handle in (None, INVALID_HANDLE_VALUE):
            err = ctypes.get_last_error()
            raise HidError(err, f"не удалось открыть HID-устройство ({ctypes.FormatError(err).strip()})")
        self._closed = False

    def close(self) -> None:
        if not self._closed and self._handle not in (None, INVALID_HANDLE_VALUE):
            kernel32.CloseHandle(self._handle)
            self._closed = True
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _xfer(self, fn, buf: ctypes.Array, nbytes: int, timeout: float):
        """Overlapped-передача; возвращает число байт или None по таймауту."""
        event = kernel32.CreateEventW(None, True, False, None)
        if not event:
            raise HidError(ctypes.get_last_error(), "CreateEvent не удался")
        try:
            ov = OVERLAPPED()
            ov.hEvent = event
            done = wintypes.DWORD(0)
            ok = fn(self._handle, buf, nbytes, ctypes.byref(done), ctypes.byref(ov))
            if not ok:
                err = ctypes.get_last_error()
                if err != ERROR_IO_PENDING:
                    raise HidError(err, f"HID-передача не удалась: {ctypes.FormatError(err).strip()}")
                wait = kernel32.WaitForSingleObject(event, max(1, int(timeout * 1000)))
                if wait != WAIT_OBJECT_0:
                    kernel32.CancelIoEx(self._handle, ctypes.byref(ov))
                    res = wintypes.DWORD(0)
                    kernel32.GetOverlappedResult(self._handle, ctypes.byref(ov), ctypes.byref(res), True)
                    return None
                if not kernel32.GetOverlappedResult(self._handle, ctypes.byref(ov), ctypes.byref(done), False):
                    err = ctypes.get_last_error()
                    raise HidError(err, f"HID-передача не удалась: {ctypes.FormatError(err).strip()}")
            return done.value
        finally:
            kernel32.CloseHandle(event)

    def write(self, data: bytes, timeout: float = 2.0) -> None:
        """Записать выходной отчёт (первый байт — report ID, длина как у устройства)."""
        size = max(len(data), self.info.output_len or 64)
        buf = ctypes.create_string_buffer(data.ljust(size, b"\0"), size)
        sent = self._xfer(kernel32.WriteFile, buf, size, timeout)
        if sent is None:
            raise HidError(121, "таймаут записи в HID-устройство")  # ERROR_SEM_TIMEOUT
        if sent != size:
            raise HidError(31, f"записано {sent} из {size} байт")

    def read(self, timeout: float = 0.1) -> bytes | None:
        """Прочитать входной отчёт; None по таймауту."""
        size = self.info.input_len or 64
        buf = ctypes.create_string_buffer(size)
        got = self._xfer(kernel32.ReadFile, buf, size, timeout)
        if got is None:
            return None
        return buf.raw[:got]
