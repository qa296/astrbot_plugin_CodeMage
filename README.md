# CodeMage - AI驱动的AstrBot插件生成器

<p align="center">
  <img src="https://github.com/qa296/astrbot_plugin_CodeMage/blob/main/logo.png" alt="CodeMage Logo" width="200">
</p>

<p align="center">
  <strong>使用AI自动生成AstrBot插件</strong>
</p>

<p align="center">
  <a href="https://github.com/qa296/astrbot_plugin_codemage/issues">
    <img src="https://img.shields.io/github/issues/qa296/astrbot_plugin_codemage" alt="GitHub Issues">
  </a>
  <a href="https://github.com/qa296/astrbot_plugin_codemage/stargazers">
    <img src="https://img.shields.io/github/stars/qa296/astrbot_plugin_codemage" alt="GitHub Stars">
  </a>
  <a href="https://github.com/qa296/astrbot_plugin_codemage/blob/main/LICENSE">
    <img src="https://img.shields.io/github/license/qa296/astrbot_plugin_codemage" alt="GitHub License">
  </a>
</p>

> **安全警告**: 本工具使用AI生成代码，生成的插件可能存在安全风险。  
> 小于100b的模型可能无法生成有效代码，请谨慎使用并确保对生成的代码进行审查。

## 简介

CodeMage 是一个基于AI的 AstrBot 插件生成器，可以根据自然语言描述自动生成完整的 AstrBot 插件。它利用大型语言模型（LLM）的强大能力，将您的想法快速转化为可运行的插件代码。

## 功能特点

- **AI驱动**: 利用大型语言模型自动生成插件代码
- **快速开发**: 将想法快速转化为可用插件
- **自动化流程**: 自动生成插件元数据、文档和代码
- **一键安装**: 生成后可直接安装到 AstrBot
- **代码审查**: 内置代码审查机制，确保生成质量
- **安全过滤**: 防止生成恶意或不适当的内容


## 使用方法

### 基本命令

1. **生成插件**
   ```
   /生成插件 <插件功能描述>
   ```
   示例:
   ```
   /生成插件 创建一个天气查询插件，可以通过城市名称查询天气信息
   ```
> 生成插件的描述可以使用空格分隔的多句话。

### 使用流程

1. 配置好 LLM 提供商
2. 使用 `/生成插件` 命令并提供插件功能描述
3. 等待插件生成过程完成
4. 根据提示确认安装插件

## 安全机制

- 反向提示词过滤，防止生成恶意内容
- 代码审查机制，确保生成代码的安全性
- 管理员权限控制，限制插件生成权限
- 严格的依赖控制，默认不允许外部依赖

## 贡献

欢迎提交 Issue 和 Pull Request 来改进这个项目！

## QQ群
因为作者并不经常看issue，所以可以通过QQ群来提醒我！
群号：1098607348
