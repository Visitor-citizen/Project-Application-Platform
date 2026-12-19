"""本机 Redis 会话存储：以 fakeredis 提供真实的 RESP 服务端（Redis 7 命令集）。

服务器部署沿用真实 Redis 6.2+（含 requirepass / TLS）；本机不依赖外部 Redis 服务，
由本进程在 127.0.0.1:6379 上提供同协议、同样的 TTL、GETDEL、事务管道语义，
因此 ``app.core.cache()``、登录会话、短信验证码与限流行为保持不变。
"""

import argparse
import logging

from fakeredis import TcpFakeServer

log = logging.getLogger("local.redis")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=6379)
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    server = TcpFakeServer((args.host, args.port))
    log.info("本机 Redis 协议服务已启动：%s:%s（逻辑库 2，键前缀 innovation:）", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("收到中断信号，Redis 服务退出")


if __name__ == "__main__":
    main()
