"""AI 客户端：DeepSeek（OpenAI 兼容）+ 自动 fallback。无 API Key 或全部失败时返回 None，由调用方走本地模板。"""
import logging
import os
import hashlib
from typing import Optional
from openai import OpenAI
import config
import local_deepseek

logger = logging.getLogger("idos.ai")


def has_key():
    return any(p["name"] == "deepseek" for p in _providers())


def _providers(model: Optional[str] = None):
    """返回按优先级排序的 provider 列表（可扩展为配置文件）"""
    providers = []
    try:
        local = local_deepseek.read()
    except (OSError, ValueError):
        logger.warning("本机 DeepSeek 凭据不可读，请在密钥设置窗口重新验证")
        return []
    if local:
        # Pin the endpoint and account. A failed trial must not bill a fallback provider.
        key, selected = local
        return [{"name": "deepseek", "api_key": key, "base_url": local_deepseek.BASE,
                 "model": model or selected}]
    # 1) 主用 DeepSeek
    if config.DEEPSEEK_API_KEY:
        providers.append({
            "name": "deepseek",
            "api_key": config.DEEPSEEK_API_KEY,
            "base_url": config.DEEPSEEK_BASE_URL,
            "model": model or config.DEEPSEEK_MODEL,
        })
    # 2) 备选 OpenAI 兼容端点（环境变量 ALT_MODEL_URL/KEY/NAME）
    alt_url = getattr(config, "ALT_MODEL_URL", None) or os.getenv("ALT_MODEL_URL")
    alt_key = getattr(config, "ALT_MODEL_KEY", None) or os.getenv("ALT_MODEL_KEY")
    alt_name = getattr(config, "ALT_MODEL_NAME", None) or os.getenv("ALT_MODEL_NAME", "gpt-4o-mini")
    if alt_url and alt_key:
        providers.append({
            "name": "alt",
            "api_key": alt_key,
            "base_url": alt_url,
            "model": alt_name,
        })
    return providers


def _call_provider(provider: dict, system: str, user: str, max_tokens: int, temperature: float, json_mode: bool):
    client = OpenAI(api_key=provider["api_key"], base_url=provider["base_url"])
    kwargs = dict(
        model=provider["model"],
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    if json_mode:
        # 部分备选模型不支持 json_object，失败时会进入 except 切换
        kwargs["response_format"] = {"type": "json_object"}
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content


def chat(system, user, max_tokens=2200, temperature=0.3, json_mode=False, model: Optional[str] = None):
    providers = _providers(model)
    if not providers:
        logger.info("无可用 AI provider，走本地模板")
        return None
    last_err = None
    for p in providers:
        try:
            text = _call_provider(p, system, user, max_tokens, temperature, json_mode)
            logger.info("AI 调用成功：provider=%s model=%s", p["name"], p["model"])
            return text
        except Exception as e:
            last_err = e
            logger.warning("Provider %s/%s 调用失败：%s", p["name"], p["model"], type(e).__name__)
            continue
    logger.warning("所有 AI provider 均失败：%s", type(last_err).__name__)
    return None


def structured_chat(system, user, validator, *, max_requests=None, include_raw=False):
    """结构化咨询：检查截断、格式与字段，并返回可展示的失败原因。"""
    providers = _providers()
    if not providers:
        return {"output": None, "reason": "未配置可用 AI 服务"}
    reason = "AI 服务暂不可用"
    requests = 0
    raw_responses = []
    def trace():
        if not include_raw:return {}
        return {'raw_responses':raw_responses,
                **({'raw_output':raw_responses[-1]['text']} if raw_responses else {})}
    for provider in providers:
        with OpenAI(api_key=provider['api_key'], base_url=provider['base_url'],
                    timeout=60, max_retries=0) as client:
            for budget in (4096, 8192):
                if max_requests is not None and requests >= max_requests:
                    return {"output": None, "reason": reason, "requests": requests, "budget_exhausted": True, **trace()}
                try:
                    requests += 1
                    response = client.chat.completions.create(
                        model=provider['model'],
                        messages=[{"role": "system", "content": system},
                                  {"role": "user", "content": user + " 每条证据简洁；遵守本任务要求的条数与章节，只输出完整 JSON 对象。"}],
                        max_tokens=budget, temperature=0.3,
                        response_format={"type": "json_object"})
                    choice = response.choices[0]
                    if include_raw:
                        raw_text=choice.message.content or ''
                        raw_responses.append({'request_number':requests,'finish_reason':choice.finish_reason,
                            'text':raw_text[:60000],'characters':len(raw_text),'truncated':len(raw_text)>60000,
                            'sha256':hashlib.sha256(raw_text.encode()).hexdigest()})
                    if choice.finish_reason == 'length':
                        reason = "模型输出达到长度限制"
                        continue
                    output = validator(choice.message.content or '')
                    if output is not None:
                        return {"output": output, "provider": provider['name'], "model": provider['model'], "requests": requests,
                                **trace()}
                    reason = "模型返回格式不完整或缺少必要字段"
                except Exception as exc:
                    status = getattr(exc, 'status_code', None)
                    reason = {401: "AI 服务凭证无效", 402: "AI 服务余额不足", 429: "AI 服务请求限流"}.get(status, "AI 服务请求失败或超时")
                    logger.warning("Structured consultation failed: provider=%s status=%s type=%s", provider['name'], status, type(exc).__name__)
                    break
    return {"output": None, "reason": reason, "requests": requests, **trace()}
