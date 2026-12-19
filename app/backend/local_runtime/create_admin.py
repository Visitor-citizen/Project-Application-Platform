"""本机非交互建管理员：等价于 ``python -m app.manage create-admin``。

手册第 4 节的正式库初始化在交互终端执行；自动化脚本需要可重复、无交互的入口，
因此这里复用同一套 ``ensure_user`` 规则（账号唯一、密码至少 8 位、角色 ADMIN）。
"""

import argparse
import sys
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import domain  # noqa: F401 - 注册业务模型，保证建表顺序完整
from app.core import Base, User, engine, ensure_user
from app.settings import ADMIN_ROLE


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    if len(args.password) < 8 or args.account.startswith("oauth_"):
        print("请填写有效账号、姓名和至少八位的密码", file=sys.stderr)
        return 2

    Base.metadata.create_all(engine())
    with Session(engine()) as db, db.begin():
        if db.scalar(select(User).where(User.username == args.account)):
            print(f"账号 {args.account} 已存在，未做修改")
            return 0
        user = ensure_user(db, args.account, args.password, args.name, ADMIN_ROLE)
        print(f"已创建管理员 {user.username}（{user.name}，角色 {user.role}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
