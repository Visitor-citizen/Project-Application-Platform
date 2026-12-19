"""Explicit, one-time maintenance commands for the target environment."""

import argparse
import getpass
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import domain
from .core import Base, User, engine, ensure_user
from .settings import ADMIN_ROLE


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("init-db", "seed-demo", "create-admin"))
    args = parser.parse_args()
    if args.command == "init-db":
        Base.metadata.create_all(engine())
        return
    with Session(engine()) as db, db.begin():
        if args.command == "seed-demo":
            if len(os.getenv("DEMO_PASSWORD", "")) < 8:
                parser.error("请显式设置 DEMO_PASSWORD，至少八位")
            domain.seed(db)
        else:
            account = input("管理员账号：").strip()
            name = input("管理员姓名：").strip()
            password = getpass.getpass("管理员密码：")
            if not account or not name or len(password) < 8 or account.startswith("oauth_"):
                parser.error("请填写有效账号、姓名和至少八位的密码")
            if db.scalar(select(User).where(User.username == account)):
                parser.error("账号已存在")
            ensure_user(db, account, password, name, ADMIN_ROLE)


if __name__ == "__main__":
    main()
