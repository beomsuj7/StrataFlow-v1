"""
Numba JIT helper -- shared across all indicator modules.

If ``numba`` is installed the real ``@jit`` is used, otherwise a transparent
no-op decorator is returned so every module works without C extensions.
"""

try:
    from numba import jit
    NUMBA_AVAILABLE = True
except ImportError:
    def jit(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
    NUMBA_AVAILABLE = False
