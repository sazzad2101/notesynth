"""
Spike 1 — Does this Mac give us GPU acceleration?

Plain English: your MacBook has a graphics chip that can do maths much faster
than the main processor. Apple calls the way PyTorch talks to it "MPS".
The Investigation Report assumed slow CPU-only inference. If MPS works, every
model in this project runs several times faster than the report budgeted for.

Expected: "MPS available: True" and a tensor result.
If False, nothing breaks - everything just runs slower on CPU.
"""
import platform
import torch

print(f"macOS       : {platform.mac_ver()[0] or platform.platform()}")
print(f"Processor   : {platform.processor()}")
print(f"PyTorch     : {torch.__version__}")
print(f"MPS built   : {torch.backends.mps.is_built()}")
print(f"MPS available: {torch.backends.mps.is_available()}")

if torch.backends.mps.is_available():
    device = torch.device("mps")
    a = torch.randn(1000, 1000, device=device)
    b = torch.randn(1000, 1000, device=device)
    c = (a @ b).sum().item()
    print(f"\nMatrix multiply on MPS succeeded. Result: {c:.2f}")
    print("VERDICT: GPU acceleration available. Use device='mps' for all models.")
else:
    print("\nVERDICT: CPU only. Everything still works, just slower.")
