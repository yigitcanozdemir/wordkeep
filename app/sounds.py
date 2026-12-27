"""Turns a kept recording into the plain WAV that Voxtype reads, with the library behind `paplay`."""
import ctypes
import wave


class _Info(ctypes.Structure):
    _fields_ = [("frames", ctypes.c_int64), ("rate", ctypes.c_int), ("channels", ctypes.c_int), ("format", ctypes.c_int), ("sections", ctypes.c_int), ("seekable", ctypes.c_int)]


def to_wav(source, target):
    lib = ctypes.CDLL("libsndfile.so.1")
    lib.sf_open.restype = ctypes.c_void_p
    lib.sf_open.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(_Info)]
    lib.sf_readf_short.restype = ctypes.c_int64
    lib.sf_readf_short.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64]
    lib.sf_close.argtypes = [ctypes.c_void_p]
    info = _Info()
    sound = lib.sf_open(str(source).encode(), 0x10, ctypes.byref(info))
    if not sound:
        raise OSError("The recording could not be read")
    try:
        room = ctypes.create_string_buffer(65536 * 2 * info.channels)
        with wave.open(str(target), "wb") as w:
            w.setparams((info.channels, 2, info.rate, 0, "NONE", ""))
            while (n := lib.sf_readf_short(sound, room, 65536)) > 0:
                w.writeframes(room.raw[:n * 2 * info.channels])
    finally:
        lib.sf_close(sound)
