import ctypes
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from tempfile import TemporaryDirectory


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, operation: str) -> bytes:
    source = ctypes.create_string_buffer(data)
    input_blob = _DataBlob(len(data), ctypes.addressof(source))
    output_blob = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    convert = getattr(crypt32, operation)
    pointer = ctypes.POINTER(_DataBlob)
    convert.argtypes = (pointer, ctypes.c_void_p, pointer, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pointer)
    convert.restype = wintypes.BOOL
    local_free = ctypes.WinDLL("kernel32").LocalFree
    local_free.argtypes = (ctypes.c_void_p,)
    local_free.restype = ctypes.c_void_p
    try:
        if not convert(ctypes.byref(input_blob), None, None, None, None, 0x1, ctypes.byref(output_blob)):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(output_blob.data, output_blob.size)
    finally:
        ctypes.memset(source, 0, len(source))
        if output_blob.data:
            ctypes.memset(output_blob.data, 0, output_blob.size)
            local_free(output_blob.data)


def encrypt_cookies(data: bytes) -> bytes:
    return _dpapi(data, "CryptProtectData")


def decrypt_cookies(data: bytes) -> bytes:
    return _dpapi(data, "CryptUnprotectData")


@contextmanager
def temporary_cookie_file(contents: bytes) -> Iterator[Path]:
    with TemporaryDirectory(prefix="simplevideoedit-login-") as directory:
        path = Path(directory) / "cookies.txt"
        path.write_bytes(contents)
        yield path
