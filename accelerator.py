"""Optional CUDA backend. The regular CPU environment is independently usable."""
import ctypes
import importlib.machinery
import os
from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
GPU = ROOT / '.gpu'
if any((GPU/'onnxruntime/capi'/('onnxruntime_pybind11_state'+ext)).is_file()
       for ext in importlib.machinery.EXTENSION_SUFFIXES):
    sys.path.insert(0,str(GPU))

import onnxruntime as ort
ort.disable_telemetry_events()

CUDA = 'CUDAExecutionProvider'
CPU = 'CPUExecutionProvider'


@lru_cache(maxsize=1)
def detect():
    if CUDA not in ort.get_available_providers():
        return '', 'CUDA runtime not installed for this device.'
    if os.environ.get('CUDA_VISIBLE_DEVICES') in ('','-1'):
        return '', 'CUDA devices are hidden.'
    try:
        driver=ctypes.CDLL('nvcuda.dll' if os.name=='nt' else 'libcuda.so.1')
        if driver.cuInit(0):
            return '', 'No accessible NVIDIA GPU.'
        name=ctypes.create_string_buffer(160)
        if driver.cuDeviceGetName(name,len(name),0):
            return '', 'No NVIDIA GPU found.'
        if os.name=='nt':
            ort.preload_dlls()
            return name.value.decode(errors='replace'),''
        cudnn=GPU/'nvidia/cudnn/lib/libcudnn.so.9'
        ctypes.CDLL(str(cudnn) if cudnn.exists() else 'libcudnn.so.9',mode=ctypes.RTLD_GLOBAL)
        return name.value.decode(errors='replace'),''
    except (OSError,AttributeError):
        return '', 'CUDA driver or cuDNN unavailable.'


def check(session,gpu):
    if gpu and CUDA not in session.get_providers():
        raise RuntimeError('ONNX Runtime could not activate CUDA')
    # Handle errors in Lyd so the displayed device matches the effective provider.
    session.disable_fallback()
    return session
