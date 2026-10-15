"""data/ 目录 JSON 文件的种子数据，内容与前端 mock 保持一致。

- 用户资料对应 explorer-web/mock/utils.ts 的 defaultUser
- 规则数据对应 explorer-web/mock/listTableList.ts 的 genList(1, 100)
"""

import random
from datetime import date

AVATARS = [
    "https://gw.alipayobjects.com/zos/rmsportal/eeHMaZBwmTvLdIwMfBpg.png",
    "https://gw.alipayobjects.com/zos/rmsportal/udxAbMEhpwthVVcjLXik.png",
]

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


def seed_users() -> list[dict]:
    """两个演示账号，密码明文存储（开发期约定，接数据库时再改造）。"""
    return [
        {
            "username": "admin",
            "password": "ant.design",
            "access": "admin",
            "profile": DEFAULT_PROFILE,
        },
        {
            "username": "user",
            "password": "ant.design",
            "access": "user",
            "profile": DEFAULT_PROFILE,
        },
    ]


def seed_rules() -> list[dict]:
    """100 条规则，字段与 mock/listTableList.ts 的生成逻辑一致。"""
    today = date.today().isoformat()
    rules = []
    for index in range(100):
        rules.append(
            {
                "key": index,
                "disabled": index % 6 == 0,
                "href": "https://ant.design",
                "avatar": AVATARS[index % 2],
                "name": f"TradeCode {index}",
                "owner": "曲丽丽",
                "desc": "这是一段描述",
                "callNo": random.randint(0, 999),
                "status": random.randint(0, 9) % 4,
                "updatedAt": today,
                "createdAt": today,
                "progress": random.randint(1, 100),
            }
        )
    rules.reverse()  # mock 中 unshift 语义：key 大的在前
    return rules
