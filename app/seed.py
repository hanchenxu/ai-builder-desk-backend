"""用户默认资料模板。

- DEFAULT_PROFILE 对应 ai-builder-desk-web/mock 时代的 defaultUser，
  现仅作为注册新用户 default_profile() 的头像/地理信息来源
- constants 表无种子数据（纯业务表，内容全部由用户经接口创建）
"""

import secrets

# 与前端 mock 的 defaultUser 一致
DEFAULT_PROFILE = {
    "name": "Serati Ma",
    "avatar": "https://gw.alipayobjects.com/zos/antfincdn/XAosXuNZyF/BiazfanxmamNRoxxVxka.png",
    "userid": "00000001",
    "email": "antdesign@alipay.com",
    "signature": "海纳百川，有容乃大",
    "title": "交互专家",
    "group": "蚂蚁集团－某某某事业群－某某平台部－某某技术部－UED",
    "tags": [
        {"key": "0", "label": "很有想法的"},
        {"key": "1", "label": "专注设计"},
        {"key": "2", "label": "辣~"},
        {"key": "3", "label": "大长腿"},
        {"key": "4", "label": "川妹子"},
        {"key": "5", "label": "海纳百川"},
    ],
    "notifyCount": 12,
    "unreadCount": 11,
    "country": "China",
    "geographic": {
        "province": {"label": "浙江省", "key": "330000"},
        "city": {"label": "杭州市", "key": "330100"},
    },
    "address": "西湖区工专路 77 号",
    "phone": "0752-268888888",
}


def default_profile(username: str, email: str) -> dict:
    """注册新用户的初始 profile：14 个键全给（CurrentUser 全字段必填，
    缺键会让 currentUser 端点构造 CurrentUser(**profile) 时 TypeError→500）。
    avatar/geographic 复用 DEFAULT_PROFILE（嵌套结构无合理空值）。"""
    return {
        "name": username,
        "avatar": DEFAULT_PROFILE["avatar"],
        "userid": secrets.token_hex(4),
        "email": email,
        "signature": "",
        "title": "",
        "group": "",
        "tags": [],
        "notifyCount": 0,
        "unreadCount": 0,
        "country": "China",
        "geographic": DEFAULT_PROFILE["geographic"],
        "address": "",
        "phone": "",
    }
