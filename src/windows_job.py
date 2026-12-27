"""Kill-on-close Windows jobs: no process of a command outlives the command or the orchestrator."""
import ctypes
import subprocess

CREATE_SUSPENDED = 0x4
KILL_ON_JOB_CLOSE = 0x2000


class Job:
    """Own the only handle of the job. Windows closes it, and so ends the job, if this process dies."""

    def __init__(self, argv, **options):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
        self.handle = ctypes.c_void_p(self.kernel.CreateJobObjectW(None, None))
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, LimitFlags follows two LARGE_INTEGERs.
        info = ctypes.create_string_buffer(144 if ctypes.sizeof(self.handle) == 8 else 112)
        ctypes.c_uint32.from_buffer(info, 16).value = KILL_ON_JOB_CLOSE
        proc = None
        try:
            self._require(self.handle and self.kernel.SetInformationJobObject(self.handle, 9, info, len(info)))
            # The command runs no instruction before it has joined the job.
            proc = self.proc = subprocess.Popen(argv, creationflags=CREATE_SUSPENDED, **options)
            process = ctypes.c_void_p(int(proc._handle))
            self._require(self.kernel.AssignProcessToJobObject(self.handle, process))
            if ctypes.WinDLL("ntdll").NtResumeProcess(process):
                raise OSError("Unable to resume the process: " + argv[0])
        except BaseException:
            if proc:
                proc.kill()
                proc.wait()
            self.close()
            raise

    @staticmethod
    def _require(done):
        if not done:
            raise ctypes.WinError(ctypes.get_last_error())

    def stop(self):
        self.kernel.TerminateJobObject(self.handle, 1)

    def close(self):
        self.kernel.CloseHandle(self.handle)
