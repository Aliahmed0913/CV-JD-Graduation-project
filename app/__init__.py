"""CV & Job Description Extraction FastAPI Application."""

import os

# Keep OpenBLAS/OpenMP virtual memory commit lean on Windows & containers
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

__version__ = "1.0.0"
