import ctypes
from ctypes import wintypes


def windows_process_ids(executable: str) -> list[int]:
    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap_id", ctypes.c_size_t), ("module_id", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent_pid", wintypes.DWORD), ("base_priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("exe_name", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel.CreateToolhelp32Snapshot
    snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot.restype = wintypes.HANDLE
    first, next_entry = kernel.Process32FirstW, kernel.Process32NextW
    for read in (first, next_entry):
        read.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessEntry))
        read.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    handle = snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    pids = []
    try:
        entry = ProcessEntry()
        entry.size = ctypes.sizeof(entry)
        found = first(handle, ctypes.byref(entry))
        while found:
            if entry.exe_name.casefold() == executable.casefold():
                pids.append(entry.pid)
            found = next_entry(handle, ctypes.byref(entry))
        if (error := ctypes.get_last_error()) != 18:  # ERROR_NO_MORE_FILES
            raise ctypes.WinError(error)
    finally:
        close(handle)
    return pids
