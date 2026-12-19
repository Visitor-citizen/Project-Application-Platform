from fastapi import APIRouter
from sqlalchemy import func, select
from .common import Admin, DB, User
from . import models

router = APIRouter()
# Each row documents the source, downstream use, and terminal state of a business record.
ENTITIES = (
    (User, "用户", "注册、资料维护、管理审核", "三端画像与权限", "禁用、锁定"),
    (
        models.Project,
        "项目主数据",
        "管理员新增、导入、编辑",
        "项目库、推荐、申报",
        "下架、截止、安全删除",
    ),
    (
        models.Recommendation,
        "项目推荐",
        "项目发布匹配、主动收藏",
        "科研端推荐与收藏",
        "不感兴趣、已申报",
    ),
    (models.Task, "待办任务", "用户新建、业务流程生成", "双方待办工作台", "完成、忽略、软删除"),
    (models.Achievement, "科技成果", "科研端归集、编辑、合并", "画像、数据资产、申报基础", "归档"),
    (
        models.Asset,
        "数据资产",
        "用户或管理员新增、成果同步",
        "本人库、授权咨询师、申报引用",
        "冻结、软删除、恢复",
    ),
    (models.Requirement, "咨询需求", "科研端发布", "咨询师线索、订单来源", "已下单、关闭"),
    (
        models.Order,
        "咨询订单",
        "科研端下单、咨询师接线索",
        "双方订单与支付验收",
        "完成、取消、评价",
    ),
    (models.Service, "服务项目", "支付或接单自动生成", "双方进度与交付", "交付、完成"),
    (models.Activity, "协同活动", "进度、资料请求、交付生成", "双方时间线", "资料请求已解决"),
    (models.Conversation, "沟通会话", "转人工、订单协同自动创建", "双方消息中心", "随订单完成留档"),
    (models.Message, "沟通消息", "会话双方发送、撤回", "会话双方按权限读取", "已读、撤回、留档"),
    (
        models.File,
        "文件元数据",
        "会话成员上传附件并登记",
        "会话成员鉴权下载",
        "撤回消息阻止下载、留档",
    ),
    (models.QuestionSession, "问答会话", "科研或咨询师发起", "本人历史会话", "归档、删除"),
    (models.Answer, "问答消息", "提问、政策检索与反馈", "本人会话与引用", "随会话删除"),
    (
        models.Draft,
        "申报草稿",
        "科研端保存、预评审、润色",
        "本人申报工作台",
        "提交锁定、编辑稿删除",
    ),
    (models.Notice, "站内通知", "业务流程与管理操作生成", "对应账号通知中心", "全部已读、清理已读"),
    (models.Announcement, "平台公告", "管理员新增、编辑、发布", "综合门户", "下线、删除"),
    (models.Policy, "政策资讯", "管理员新增、编辑", "门户与科研政策库、问答引用", "过期、安全删除"),
    (models.Favorite, "政策收藏", "科研端收藏或取消", "政策收藏状态", "取消收藏"),
    (
        models.Config,
        "平台配置",
        "配置初始化及管理员修改",
        "参数管理及运营统计",
        "管理员更新、计数重置",
    ),
    (models.Alert, "运行告警", "敏感消息拦截及运行事件", "管理看板与安全管理", "处置完成"),
    (models.Audit, "审计日志", "关键业务写操作自动记录", "管理员检索与导出", "按权限检索与导出"),
)


@router.get("/manage/governance")
def governance(db: DB, user: Admin):
    return [
        {
            "name": name,
            "input": source,
            "output": output,
            "closure": closure,
            "count": db.scalar(select(func.count()).select_from(model)),
        }
        for model, name, source, output, closure in ENTITIES
    ]
