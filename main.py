"""
CodeMage - AI驱动的AstrBot插件生成器
根据用户描述自动生成AstrBot插件
"""

import asyncio
import hashlib
import os
from datetime import datetime
from typing import Any

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
from astrbot.core.utils.astrbot_path import get_astrbot_data_path, get_astrbot_root

from .installer import PluginInstaller
from .llm_handler import LLMHandler
from .plugin_generator import PluginGenerator
from .utils import validate_plugin_description


@register(
    "astrbot_plugin_codemage",
    "qa296",
    "一个基于AI的 AstrBot 插件生成器，可以根据自然语言描述自动生成完整的 AstrBot 插件。",
    "2.2.1",
    "https://github.com/qa296/astrbot_plugin_codemage",
)
class CodeMagePlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.llm_handler = LLMHandler(context, config)
        self.installer = PluginInstaller(config)
        self.plugin_generator = PluginGenerator(
            context, config, self.installer, star=self
        )

        self.logger = logger

        self._work_dir = None
        self._astrbot_root = None
        self._generation_task = None


        self._astrbot_root = get_astrbot_root()
        data_path = get_astrbot_data_path()
        self._work_dir = os.path.join(
            data_path, "plugin_data", "astrbot_plugin_codemage", "plugin"
        )
        os.makedirs(self._work_dir, exist_ok=True)

        self._validate_config()

    @property
    def _is_agent_mode(self) -> bool:
        return self.config.get("generation_mode", "agent") == "agent"

    def _validate_config(self):
        """验证配置文件"""
        if not self.config.get("llm_provider_id"):
            self.logger.warning("未配置LLM提供商ID，请检查配置")

    def _get_message_after_command(self, event: AstrMessageEvent) -> str:
        """获取指令后的完整文本，包含空格

        Args:
            event: 消息事件
        Returns:
            str: 指令后的完整文本（去除指令本身与前后空白）
        """
        try:
            msg = getattr(event, "message_str", "") or ""
            msg = str(msg)
        except Exception:
            msg = ""
        msg = msg.strip()
        if not msg:
            return ""
        # 按第一个空白分割，后面的原样保留
        # 例如："/生成插件 创建 一个 天气 插件" -> "创建 一个 天气 插件"
        parts = msg.split(maxsplit=1)
        if len(parts) < 2:
            return ""
        return parts[1].strip()

    def _check_admin_permission(self, event: AstrMessageEvent) -> bool:
        """检查管理员权限

        Args:
            event: 消息事件

        Returns:
            bool: 是否有管理员权限
        """
        if not self.config.get("admin_only", True):
            return True

        # 优先使用 AstrBot 事件自身提供的管理员判定
        try:
            # 标准方法：event.is_admin()
            if hasattr(event, "is_admin"):
                is_admin_attr = getattr(event, "is_admin")
                if callable(is_admin_attr):
                    if is_admin_attr():
                        return True
                else:
                    # 某些实现可能将其作为布尔属性暴露
                    if bool(is_admin_attr):
                        return True

            # 兼容属性：event.role == "admin"
            role = getattr(event, "role", None)
            if isinstance(role, str) and role.lower() == "admin":
                return True
        except Exception as e:
            self.logger.warning(f"检查管理员权限时发生错误: {str(e)}")

        # 兼容性兜底：从 AstrBot 配置里匹配可能的管理员 ID 列表
        try:
            sender_id = str(event.get_sender_id())
            astrbot_config = self.context.get_config()
            for key in (
                "admins",
                "admin_ids",
                "admin_list",
                "superusers",
                "super_users",
            ):
                ids = astrbot_config.get(key, [])
                if isinstance(ids, (list, tuple, set)):
                    if sender_id in {str(i) for i in ids}:
                        return True
        except Exception:
            # 忽略兜底检查中的异常
            pass

        # 默认拒绝
        return False

    @filter.command("生成插件", alias={"create_plugin", "new_plugin"})
    async def generate_plugin_command(self, event: AstrMessageEvent):
        """生成AstrBot插件指令

        使用完整消息解析，支持空格
        """
        # 检查管理员权限
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        # 从完整消息中提取描述，避免空格被截断
        plugin_description = self._get_message_after_command(event)

        if not plugin_description:
            yield event.plain_result(
                "请提供插件描述，例如：/生成插件 创建一个天气查询插件"
            )
            return

        # 验证描述
        if not validate_plugin_description(plugin_description):
            yield event.plain_result("插件描述不合适，请重新描述")
            return

        # 开始生成流程
        try:
            if self._is_agent_mode:
                from .agent_mode import run_agent_mode

                yield event.plain_result("开始生成插件（Agent模式），请稍候...")
                result = await run_agent_mode(
                    context=self.context,
                    config=self.config,
                    event=event,
                    description=plugin_description,
                    installer=self.installer,
                    work_dir=self._work_dir,
                    astrbot_root=self._astrbot_root,
                )
                if result["success"]:
                    yield event.plain_result(
                        f"插件生成成功！\n插件名称：{result.get('plugin_name', '未知')}"
                    )
                else:
                    yield event.plain_result(
                        f"插件生成失败：{result.get('error', '未知错误')}"
                    )
                return

            yield event.plain_result("开始生成插件，请稍候...")
            result = await self.plugin_generator.generate_plugin_flow(
                plugin_description, event
            )

            if result["success"]:
                message = f"插件生成成功！\n插件名称：{result['plugin_name']}"
                if result.get("installed"):
                    message += f"\n安装状态：{'已安装' if result.get('install_success') else '安装失败'}"
                    if not result.get("install_success"):
                        message += (
                            f"\n安装错误：{result.get('install_error', '未知错误')}"
                        )
                yield event.plain_result(message)
            else:
                # 检查是否是等待用户确认的情况
                if result.get("pending_confirmation"):
                    pass
                elif result.get("suspended"):
                    pass
                else:
                    yield event.plain_result(f"插件生成失败：{result['error']}")

        except Exception as e:
            self.logger.error(f"插件生成过程中发生错误: {str(e)}")
            yield event.plain_result(f"插件生成失败：{str(e)}")

    async def _read_generation_status(self) -> dict | None:
        """读取最近一次生成任务状态（KV持久化）"""
        try:
            return await self.get_kv_data("codemage:agent_status", None)
        except Exception as e:
            self.logger.warning(f"读取生成状态失败: {str(e)}")
            return None

    async def _write_generation_status(self, status: dict):
        try:
            await self.put_kv_data("codemage:agent_status", status)
        except Exception as e:
            self.logger.warning(f"保存生成状态失败: {str(e)}")

    @filter.command("插件生成状态", alias={"plugin_status"})
    async def plugin_status(self, event: AstrMessageEvent):
        """查看插件生成器状态"""
        status = await self._read_generation_status()
        if status:
            state_names = {
                "running": "进行中",
                "success": "成功",
                "failed": "失败",
            }
            lines = [
                "最近插件生成任务状态：",
                f"- 状态：{state_names.get(status.get('state'), status.get('state', '未知'))}",
                f"- 描述：{str(status.get('description', ''))[:60]}",
                f"- 插件名称：{status.get('plugin_name') or '未知'}",
                f"- 模式：{status.get('mode', '未知')}",
                f"- 开始时间：{status.get('started_at', '未知')}",
            ]
            if status.get("finished_at"):
                lines.append(f"- 结束时间：{status['finished_at']}")
            if status.get("error"):
                lines.append(f"- 错误：{status['error']}")
            yield event.plain_result("\n".join(lines))
            return

        # 回退：pipeline 模式的内存状态
        current_status = self.plugin_generator.get_current_status()
        if current_status["is_generating"]:
            status_info = f"""
当前插件生成状态：
- 正在生成：{"是" if current_status["is_generating"] else "否"}
- 当前步骤：{current_status["current_step"]}
- 总步骤：{current_status["total_steps"]}
- 进度：{current_status["progress_percentage"]}%
- 插件名称：{current_status.get("plugin_name", "未知")}
- 开始时间：{current_status.get("start_time", "未知")}
            """.strip()
        else:
            status_info = "当前没有插件生成任务记录"
        yield event.plain_result(status_info)

    @filter.llm_tool(name="query_generation_status")
    async def query_generation_status_tool(
        self, event: AstrMessageEvent
    ) -> dict[str, Any]:
        """查询最近一次插件生成任务的状态

        Returns:
            dict: 生成任务状态（state/description/plugin_name/started_at/finished_at/error/mode）
        """
        if not self.config.get("enable_function_call", True):
            return {"error": "函数调用未启用"}
        if not self._check_admin_permission(event):
            return {"error": "仅管理员可以使用此功能"}
        status = await self._read_generation_status()
        if not status:
            return {"state": "none", "message": "当前没有插件生成任务记录"}
        return status

    async def _run_generation_background(
        self, event: AstrMessageEvent, plugin_description: str
    ):
        """后台执行插件生成，结束后写KV状态并主动推送结果"""
        mode = "agent" if self._is_agent_mode else "pipeline"
        status = {
            "state": "running",
            "description": plugin_description,
            "plugin_name": None,
            "error": None,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "finished_at": None,
            "mode": mode,
        }
        await self._write_generation_status(status)
        result: dict = {}
        try:
            if self._is_agent_mode:
                from .agent_mode import run_agent_mode

                result = await run_agent_mode(
                    context=self.context,
                    config=self.config,
                    event=event,
                    description=plugin_description,
                    installer=self.installer,
                    work_dir=self._work_dir,
                    astrbot_root=self._astrbot_root,
                )
            else:
                result = await self.plugin_generator.generate_plugin_flow(
                    plugin_description, event
                )
        except Exception as e:
            self.logger.error(f"后台插件生成失败: {str(e)}", exc_info=True)
            result = {"success": False, "error": str(e)}

        if result.get("success"):
            status["state"] = "success"
            status["plugin_name"] = result.get("plugin_name")
            message = f"插件生成成功！\n插件名称：{result.get('plugin_name', '未知')}"
            if result.get("installed"):
                message += f"\n安装状态：{'已安装' if result.get('install_success') else '安装失败'}"
                if not result.get("install_success"):
                    message += f"\n安装错误：{result.get('install_error', '未知错误')}"
        else:
            status["state"] = "failed"
            status["error"] = result.get("error", "未知错误")
            message = f"插件生成失败：{status['error']}"
        status["finished_at"] = datetime.now().isoformat(timespec="seconds")
        await self._write_generation_status(status)

        try:
            await event.send(event.plain_result(message))
        except Exception as e:
            self.logger.warning(f"推送生成结果失败: {str(e)}")

    @filter.llm_tool(name="generate_plugin")
    async def generate_plugin_tool(
        self, event: AstrMessageEvent, plugin_description: str
    ) -> dict[str, Any]:
        """通过函数调用生成插件

        Args:
            plugin_description(string): 插件功能描述

        Returns:
            dict: 生成结果
        """
        if not self.config.get("enable_function_call", True):
            return {"error": "函数调用未启用"}

        # 检查管理员权限
        if not self._check_admin_permission(event):
            return {"error": "仅管理员可以使用此功能"}

        if self._generation_task is not None and not self._generation_task.done():
            return {
                "success": False,
                "error": "已有插件生成任务正在进行，请稍后用 query_generation_status 或 /插件生成状态 查看进度",
            }

        self._generation_task = asyncio.create_task(
            self._run_generation_background(event, plugin_description)
        )
        return {
            "success": True,
            "message": "插件生成已开始，可通过 query_generation_status 工具或 /插件生成状态 获取进度，完成后会主动通知",
        }

    @filter.command("密码转md5")
    async def md5_convert(self, event: AstrMessageEvent, password: str = ""):
        """将明文密码转换为MD5加密密码

        Args:
            password(string): 明文密码
        """
        if not password:
            yield event.plain_result("请提供要转换的密码，例如：/密码转md5 astrbot")
            return

        try:
            md5_password = hashlib.md5(password.encode()).hexdigest()
            result_message = f"MD5转换结果：\n明文密码：{password}\nMD5密码：{md5_password}\n\n请将MD5密码复制到插件配置中的 api_password_md5 字段"
            yield event.plain_result(result_message)
        except Exception as e:
            self.logger.error(f"MD5转换失败: {str(e)}")
            yield event.plain_result(f"MD5转换失败：{str(e)}")

    @filter.command("同意生成", alias={"approve", "confirm"})
    async def approve_generation(self, event: AstrMessageEvent, feedback: str = ""):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """同意插件生成指令

        Args:
            feedback(string): 可选的修改反馈
        """
        # 检查管理员权限
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        # 获取待确认的任务
        pending = self.plugin_generator.get_pending_generation()
        if not pending["active"]:
            yield event.plain_result("当前没有待确认的插件生成任务")
            return

        # 继续插件生成流程
        try:
            yield event.plain_result("正在继续插件生成流程...")
            result = await self.plugin_generator.continue_plugin_generation(
                True, feedback, event
            )

            if result["success"]:
                message = f"插件生成成功！\n插件名称：{result['plugin_name']}"
                if result.get("installed"):
                    message += f"\n安装状态：{'已安装' if result.get('install_success') else '安装失败'}"
                    if not result.get("install_success"):
                        message += (
                            f"\n安装错误：{result.get('install_error', '未知错误')}"
                        )
                yield event.plain_result(message)
            else:
                if result.get("suspended"):
                    pass
                elif not result.get("pending_confirmation"):
                    yield event.plain_result(f"插件生成失败：{result['error']}")
                # 如果是pending_confirmation状态，不显示错误消息，因为这是正常的等待确认流程
        except Exception as e:
            self.logger.error(f"同意插件生成过程中发生错误: {str(e)}")
            yield event.plain_result(f"插件生成失败：{str(e)}")

    @filter.command("拒绝生成", alias={"reject", "cancel"})
    async def reject_generation(self, event: AstrMessageEvent):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """拒绝插件生成指令

        Args:
            无参数
        """
        # 检查管理员权限
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        # 获取待确认的任务
        pending = self.plugin_generator.get_pending_generation()
        if not pending["active"]:
            yield event.plain_result("当前没有待确认的插件生成任务")
            return

        # 取消插件生成流程
        try:
            await self.plugin_generator.continue_plugin_generation(False, event=event)
            yield event.plain_result("已完全停止插件生成")
        except Exception as e:
            self.logger.error(f"拒绝插件生成过程中发生错误: {str(e)}")
            yield event.plain_result(f"停止插件生成失败：{str(e)}")

    @filter.command("插件内容修改", alias={"modify_plugin", "modify"})
    async def modify_plugin_content(self, event: AstrMessageEvent):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """选择性修改插件内容指令

        通过完整消息解析，支持空格。
        用法：/插件内容修改 修改内容 [配置文件|文档|元数据|全部]
        如果未指定类型，默认为“全部”。
        """
        # 检查管理员权限
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        # 获取待确认的任务
        pending = self.plugin_generator.get_pending_generation()
        if not pending["active"]:
            yield event.plain_result("当前没有待确认的插件生成任务")
            return

        # 从完整消息中提取参数文本
        args_text = self._get_message_after_command(event)
        if not args_text:
            yield event.plain_result(
                "请提供修改内容，例如：/插件内容修改 增加一个用户名配置项 配置文件"
            )
            return

        # 解析修改类型（若最后一个独立词为合法类型，则作为类型；否则默认为“全部”）
        valid_types = {"配置文件", "文档", "元数据", "全部"}
        modification_type = "全部"
        feedback = args_text.strip()
        parts = args_text.rsplit(None, 1)
        if len(parts) == 2 and parts[1] in valid_types:
            feedback = parts[0].strip()
            modification_type = parts[1]

        if not feedback:
            yield event.plain_result(
                "请提供修改内容，例如：/插件内容修改 增加一个用户名配置项 配置文件"
            )
            return

        # 执行修改
        try:
            yield event.plain_result(f"正在修改{modification_type}...")
            result = await self.plugin_generator.modify_plugin_content(
                modification_type, feedback, event
            )

            if result["success"]:
                pass  # 消息已在modify_plugin_content方法中发送
            else:
                yield event.plain_result(f"修改失败：{result.get('error', '未知错误')}")
        except Exception as e:
            self.logger.error(f"修改插件内容过程中发生错误: {str(e)}")
            yield event.plain_result(f"修改失败：{str(e)}")

    @filter.command("继续生成", alias={"resume", "continue"})
    async def resume_generation(self, event: AstrMessageEvent):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """恢复挂起的插件生成任务

        用法：
          /继续生成            - 自动恢复唯一挂起任务，或列出多个供选择
          /继续生成 插件名     - 恢复指定插件名的挂起任务
        """
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        args_text = self._get_message_after_command(event)
        target_name = args_text.strip() if args_text else ""

        try:
            suspended_tasks = await self.plugin_generator._list_suspended()

            if not suspended_tasks:
                yield event.plain_result("当前没有挂起的任务")
                return

            if not target_name:
                if len(suspended_tasks) == 1:
                    target_name = suspended_tasks[0].get("plugin_name", "")
                else:
                    lines = ["当前有多个挂起任务，请指定插件名：\n"]
                    step_names = [
                        "生成元数据",
                        "生成文档",
                        "生成配置",
                        "生成代码",
                        "代码审查",
                        "安装验证",
                    ]
                    for t in suspended_tasks:
                        s = t.get("failed_step", 0)
                        s_desc = step_names[s - 1] if 1 <= s <= 6 else f"步骤{s}"
                        ts = t.get("timestamp", "未知时间")
                        lines.append(
                            f"  - {t.get('plugin_name', '?')} [{s_desc}] ({ts})"
                        )
                    lines.append("\n使用 /继续生成 <插件名> 恢复指定任务")
                    yield event.plain_result("\n".join(lines))
                    return

            yield event.plain_result(f"正在恢复挂起任务：{target_name}...")
            result = await self.plugin_generator.resume_suspended_task(
                target_name, event
            )

            if result.get("success"):
                message = f"插件生成成功！\n插件名称：{result['plugin_name']}"
                if result.get("installed"):
                    message += f"\n安装状态：{'已安装' if result.get('install_success') else '安装失败'}"
                    if not result.get("install_success"):
                        message += (
                            f"\n安装错误：{result.get('install_error', '未知错误')}"
                        )
                yield event.plain_result(message)
            elif result.get("pending_confirmation"):
                pass
            elif result.get("suspended"):
                pass
            else:
                yield event.plain_result(f"恢复失败：{result.get('error', '未知错误')}")

        except Exception as e:
            self.logger.error(f"恢复挂起任务时发生错误: {str(e)}")
            yield event.plain_result(f"恢复失败：{str(e)}")

    @filter.command("放弃挂起", alias={"abandon_suspended", "cancel_suspended"})
    async def abandon_suspended(self, event: AstrMessageEvent):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """放弃指定的挂起任务

        用法：/放弃挂起 插件名
        """
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        args_text = self._get_message_after_command(event)
        target_name = args_text.strip() if args_text else ""

        if not target_name:
            yield event.plain_result(
                "请指定要放弃的任务名，例如：/放弃挂起 astrbot_plugin_weather\n使用 /挂起任务 查看所有挂起任务"
            )
            return

        try:
            task = await self.plugin_generator._load_suspended(target_name)
            if not task:
                yield event.plain_result(f"未找到挂起的任务：{target_name}")
                return

            await self.plugin_generator._delete_suspended(target_name)
            yield event.plain_result(f"已放弃挂起任务：{target_name}")

        except Exception as e:
            self.logger.error(f"放弃挂起任务时发生错误: {str(e)}")
            yield event.plain_result(f"操作失败：{str(e)}")

    @filter.command("挂起任务", alias={"suspended_tasks", "挂起列表"})
    async def list_suspended_tasks(self, event: AstrMessageEvent):
        if self._is_agent_mode:
            yield event.plain_result("当前为 Agent 模式，不支持此命令")
            return
        """查看所有挂起的插件生成任务"""
        if not self._check_admin_permission(event):
            yield event.plain_result("仅管理员可以使用此功能")
            return

        try:
            suspended_tasks = await self.plugin_generator._list_suspended()

            if not suspended_tasks:
                yield event.plain_result("当前没有挂起的任务")
                return

            step_names = [
                "生成元数据",
                "生成文档",
                "生成配置",
                "生成代码",
                "代码审查",
                "安装验证",
            ]
            lines = [f"当前有 {len(suspended_tasks)} 个挂起任务：\n"]
            for t in suspended_tasks:
                s = t.get("failed_step", 0)
                s_desc = step_names[s - 1] if 1 <= s <= 6 else f"步骤{s}"
                ts = t.get("timestamp", "未知时间")
                desc = t.get("description", "")[:40]
                err = t.get("error_message", "")[:60]
                lines.append(
                    f"【{t.get('plugin_name', '?')}】\n"
                    f"  失败步骤：{s_desc}\n"
                    f"  描述：{desc}\n"
                    f"  错误：{err}\n"
                    f"  挂起时间：{ts}\n"
                    f"  恢复指令：/继续生成 {t.get('plugin_name', '')}\n"
                )
            yield event.plain_result("\n".join(lines))

        except Exception as e:
            self.logger.error(f"查看挂起任务时发生错误: {str(e)}")
            yield event.plain_result(f"查询失败：{str(e)}")

    async def terminate(self):
        if (
            self._generation_task is not None
            and not self._generation_task.done()
        ):
            self._generation_task.cancel()
            self.logger.info("已取消进行中的插件生成任务")
        self.logger.info("CodeMage插件已卸载")
