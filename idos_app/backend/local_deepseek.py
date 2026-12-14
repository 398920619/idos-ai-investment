"""DeepSeek override for this Windows user and checkout, outside the Git tree."""
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import os
from pathlib import Path
import re

BASE = "https://api.deepseek.com"
MODELS = ("deepseek-flash", "deepseek-v4-pro")
_root = os.path.normcase(str(Path(__file__).resolve().parents[1]))
TARGET = "IDOS/DeepSeek/" + hashlib.sha256(_root.encode()).hexdigest()[:16]
_GENERIC, _LOCAL_MACHINE, _NOT_FOUND = 1, 2, 1168


class _Credential(ct.Structure):
    _fields_ = [
        ("Flags", wt.DWORD), ("Type", wt.DWORD), ("TargetName", wt.LPWSTR),
        ("Comment", wt.LPWSTR), ("LastWritten", wt.FILETIME),
        ("CredentialBlobSize", wt.DWORD), ("CredentialBlob", ct.c_void_p),
        ("Persist", wt.DWORD), ("AttributeCount", wt.DWORD),
        ("Attributes", ct.c_void_p), ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR),
    ]


if os.name == "nt":
    _vault = ct.WinDLL("Advapi32", use_last_error=True)
    _ptr = ct.POINTER(_Credential)
    _vault.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.POINTER(_ptr)]
    _vault.CredWriteW.argtypes = [_ptr, wt.DWORD]
    _vault.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
    _vault.CredFree.argtypes = [ct.c_void_p]
    _vault.CredFree.restype = None


def valid_format(key):
    # A local sanity check only. Authentication is established by /models.
    return bool(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,256}", key))


def read():
    if os.name != "nt":
        return None
    entry = _ptr()
    if not _vault.CredReadW(TARGET, _GENERIC, 0, ct.byref(entry)):
        if ct.get_last_error() == _NOT_FOUND:
            return None
        raise OSError("无法访问当前用户的 Windows 凭据管理器")
    try:
        item = entry.contents
        if not item.CredentialBlob or not 0 < item.CredentialBlobSize <= 520:
            raise ValueError("本机凭据数据异常")
        key = ct.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-16-le")
        if not valid_format(key) or item.UserName not in MODELS:
            raise ValueError("请重新验证本机凭据")
        return key, item.UserName
    finally:
        _vault.CredFree(entry)


def _save(key, model):
    blob = ct.create_unicode_buffer(key)
    item = _Credential(Type=_GENERIC, TargetName=TARGET, UserName=model,
                       CredentialBlobSize=len(key.encode("utf-16-le")),
                       CredentialBlob=ct.addressof(blob), Persist=_LOCAL_MACHINE)
    try:
        if not _vault.CredWriteW(ct.byref(item), 0):
            raise OSError("Windows 未能保存凭据")
    finally:
        ct.memset(ct.addressof(blob), 0, ct.sizeof(blob))


def restore():
    if not _vault.CredDeleteW(TARGET, _GENERIC, 0) and ct.get_last_error() != _NOT_FOUND:
        raise OSError("无法移除本机覆盖设置")


def validate_and_save(key, model):
    """Only call official metadata endpoints. Never log the input or response body."""
    import httpx
    if not valid_format(key) or model not in MODELS:
        return False, "请复制创建时显示的完整 sk- 密钥。名称、Tracking ID 和带星号的内容都无法使用。"
    try:
        with httpx.Client(base_url=BASE, headers={"Authorization": "Bearer " + key},
                          timeout=10, follow_redirects=False, trust_env=False) as client:
            models = client.get("/models")
            models.raise_for_status()
            if model not in {m["id"] for m in models.json()["data"]}:
                return False, "账号的模型列表中没有所选模型，请更换选择。"
            balance = client.get("/user/balance")
            balance.raise_for_status()
            if balance.json()["is_available"] is not True:
                return False, "账号当前没有可用余额，请先核对 DeepSeek 余额。"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        return False, {401: "认证失败，请检查密钥是否完整或已撤销。", 402: "账号余额不足。",
                       429: "查询过于频繁，请稍后再试。"}.get(code, f"DeepSeek 查询失败（HTTP {code}）。")
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return False, "连接失败或官方返回格式异常，请检查网络后重试。"
    _save(key, model)
    return True, f"密钥、模型权限和可用余额检查通过。已启用 {model}，下一次新请求生效。尚未测试付费生成。"
