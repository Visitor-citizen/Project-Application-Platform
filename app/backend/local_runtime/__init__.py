"""本机部署运行层（Windows 单机）。

服务器部署手册中的 PostgreSQL / Redis / RabbitMQ 三件套，在本机按以下方式落地：

* PostgreSQL —— 使用本机已安装的 PostgreSQL 18 二进制文件，在 ``runtime/pgsql-data``
  初始化一套平台独立的实例（端口 5433），不改动机器上已有实例。
* Redis —— 使用 Redis 7 协议兼容的 ``local_runtime.session_store``（端口 6379），
  会话、验证码、限流仍走真实的 Redis 协议与 TTL。
* RabbitMQ —— 本机不安装 Erlang/AMQP 服务，改用 ``local_runtime.relay`` 承担
  outbox → activity 的发布/消费语义（同一数据库事务、幂等去重、published_at 确认）。

本包只新增文件，不修改原有 ``app`` 代码，便于同一份源码回到服务器按原手册部署。
"""
