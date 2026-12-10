"""Hold one GPU's memory so nothing else lands on it (no compute). Kill the PID in the pid file to release."""
import os, signal, sys, time
import torch
pidfile = sys.argv[1]
leave_gb = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
torch.cuda.init()
free, total = torch.cuda.mem_get_info()
blocks = []
while free / 2**30 > leave_gb + 4:
    blocks.append(torch.empty(4 * 2**30, dtype=torch.uint8, device="cuda"))
    free, total = torch.cuda.mem_get_info()
open(pidfile, "w").write(str(os.getpid()))
print(f"holding {len(blocks) * 4} GiB of {total / 2**30:.0f} GiB on CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES')} (pid {os.getpid()})", flush=True)
signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
while True:
    time.sleep(3600)
