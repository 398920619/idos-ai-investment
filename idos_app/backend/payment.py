"""支付入口：生成「扫码支付」二维码（占位/可接入微信支付商户号）。
当前为演示二维码，接入真实微信支付需商户号与回调，后续在此替换。
"""
import segno
import config

# 演示支付落地页（接入微信支付后改为真实下单 URL）
PAY_LANDING = "https://idos.example.com/pay?plan=pro"


def build_qr(username="guest"):
    pay_url = f"{PAY_LANDING}&user={username}"
    # 生成 SVG data URI，无需额外图片依赖
    qr = segno.make(pay_url, error='m')
    svg_data_uri = qr.svg_data_uri(scale=6, dark="#0f172a", light="#ffffff")
    return {
        "qr_svg": svg_data_uri,
        "pay_url": pay_url,
        "note": "演示二维码：接入微信支付商户号与统一下单 API 后，将 pay_url 替换为真实支付链接即可上线收款。",
        "plans": [
            {"id": "free", "name": "免费版", "price": "¥0", "desc": "基础估值+5角推理，限次"},
            {"id": "pro", "name": "Pro 月度", "price": "¥39/月", "desc": "无限次、深度报告、历史存档"},
            {"id": "lifetime", "name": "终身版", "price": "¥399", "desc": "一次性买断，含未来 5-AI 辩论"},
        ],
    }
