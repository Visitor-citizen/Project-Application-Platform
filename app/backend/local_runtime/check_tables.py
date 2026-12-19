"""第 4 节 表结构核对：模型声明的表必须全部建在目标库中。"""

from sqlalchemy import inspect

from app import domain  # noqa: F401 - 导入以注册全部业务模型
from app.core import Base, engine


def main() -> None:
    expected = set(Base.metadata.tables)
    actual = set(inspect(engine()).get_table_names())
    missing = expected - actual
    if missing:
        raise SystemExit("缺少表: " + ", ".join(sorted(missing)))
    print(f"已核对 {len(expected)} 张应用表")


if __name__ == "__main__":
    main()
