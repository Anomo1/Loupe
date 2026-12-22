__version__ = "0.4.0"

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")  # numpy otherwise claims 20 MB of memory for every processor core
