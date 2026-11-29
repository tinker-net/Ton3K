"""Desktop transport adapter: existing POSIX protocol over inherited pipes."""
import os
import select
import subprocess
import time

def launch_engine(cmd, meter, req, ack, practice):
    fds = (meter, req, ack, practice)
    opts = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
    if os.name == "nt":
        import msvcrt
        handles = tuple(msvcrt.get_osfhandle(fd) for fd in fds)
        si = subprocess.STARTUPINFO()
        si.lpAttributeList = {"handle_list": list(handles)}
        opts.update(startupinfo=si, close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
        for h in handles:
            os.set_handle_inheritable(h, True)
        try:
            return subprocess.Popen(cmd+flags(handles), **opts)
        finally:
            for h in handles:
                os.set_handle_inheritable(h, False)
    opts["pass_fds"] = fds
    return subprocess.Popen(cmd+flags(fds), **opts)

def flags(fds):
    meter, req, ack, practice = fds
    return ["--live-controls", "--meter-fd", str(meter), "--rig-fd", str(req),
            "--rig-ack-fd", str(ack), "--practice-fd", str(practice)]

def readable(fd, timeout):
    if os.name != "nt":
        return bool(select.select([fd], [], [], timeout)[0])
    import ctypes
    from ctypes import wintypes
    import msvcrt
    peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                     ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    peek.restype = wintypes.BOOL
    deadline = time.monotonic()+timeout
    handle = msvcrt.get_osfhandle(fd)
    while time.monotonic() < deadline:
        available = wintypes.DWORD()
        if not peek(handle, None, 0, None, ctypes.byref(available), None):
            if ctypes.get_last_error() in (109, 232):
                return True
            raise OSError(ctypes.get_last_error(), "PeekNamedPipe")
        if available.value:
            return True
        time.sleep(.002)
    return False
