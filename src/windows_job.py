"""Start the command only after joining a private kill-on-close Windows job."""
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import threading


def main():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    job = wintypes.HANDLE(kernel.CreateJobObjectW(None, None))
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, LimitFlags follows two LARGE_INTEGERs.
    info = ctypes.create_string_buffer(144 if ctypes.sizeof(job) == 8 else 112)
    wintypes.DWORD.from_buffer(info, 16).value = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and kernel.SetInformationJobObject(job, 9, info, len(info))
            and kernel.AssignProcessToJobObject(job, wintypes.HANDLE(-1))):
        raise ctypes.WinError(ctypes.get_last_error())
    # Only this supervisor owns the job handle. Exiting also stops grandchildren.
    if sys.argv[1] == "--forward-stdin":
        child = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE)

        def forward():
            try:
                while chunk := os.read(0, 4096):
                    child.stdin.write(chunk)
                    child.stdin.flush()
                child.stdin.close()
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                os._exit(130)
            except OSError:
                return

        threading.Thread(target=forward, daemon=True).start()
        return child.wait()

    def parent_closed():
        if not os.read(0, 1):
            os._exit(130)

    threading.Thread(target=parent_closed, daemon=True).start()
    return subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    sys.exit(main())
