"""Initialize the provider's native JS runtime before concurrent first use.

On macOS, concurrent first MiniRacer contexts can terminate the process in
address_pool_manager.cc; the library's DLL-init lock does not cover this step.
Do not patch the vendor library or serialize subsequent network requests.
"""
import threading

_lock = threading.Lock()
_ready = False


def warmup():
    global _ready
    with _lock:
        if _ready:
            return
        from py_mini_racer import MiniRacer
        with MiniRacer() as context:
            if context.eval('1 + 1') != 2:
                raise RuntimeError('数据接口脚本引擎初始化失败')
        _ready = True
