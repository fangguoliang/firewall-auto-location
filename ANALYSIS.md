# 智谱 Claude Code 配置分析

## 已尝试的方法

### 方法 1：设置环境变量 ANTHROPIC_API_KEY
```powershell
$env:ANTHROPIC_API_KEY="0ea8bd57eadf42ed8ab4e2af55a67ddb.GvwxZzYEs1PD3rbl"
claude /status
```
**结果：** 失败 - 仍然尝试连接 api.anthropic.com

### 方法 2：配置 settings.json - 模型名称
```json
{
  "env": {
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "glm-5",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "glm-5",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "glm-5"
  }
}
```
**结果：** 失败 - 仍然尝试连接 api.anthropic.com

### 方法 3：配置 settings.json - 添加 BASE_URL
```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://open.bigmodel.cn/api/paas"
  }
}
```
**结果：** 失败 - 无效配置

### 方法 4：设置环境变量后重新启动
**结果：** 失败 - 环境变量未生效

## 核心问题

Claude Code (v2.1.27) 硬编码使用 `api.anthropic.com` 端点，无法通过配置更改。

## 智谱文档分析

从官方文档（https://docs.bigmodel.cn/cn/coding-plan/tool/claude）提取的关键信息：

### 步骤一：安装 Claude Code
```bash
npm install -g @anthropic-ai/claude-code
```

### 步骤二：配置 GLM Coding Plan
**缺失：** 具体配置步骤在网页中未完全显示（可能是图片或动态加载内容）

### 步骤三：开始使用
```
若遇到「Do you want to use this API key」选择 Yes 即可
```

### 配置方式示例
```json
{
 "env": {
 "ANTHROPIC_DEFAULT_HAIKU_MODEL": "glm-4.5-air",
 "ANTHROPIC_DEFAULT_SONNET_MODEL": "glm-4.7",
 "ANTHROPIC_DEFAULT_OPUS_MODEL": "glm-4.7"
 }
}
```

**关键提示：**
```
注：使用 GLM-5，需要在将上方的环境变量参数值手动修改模型为 "glm-5"。
```

## 可能的解决方案

### 方案 1：HTTP 代理（最可能）

智谱可能使用 HTTP 代理方式转发请求到智谱 API。

**实施步骤：**
1. 启动代理服务器，将 api.anthropic.com 转发到 https://open.bigmodel.cn/api/paas
2. 配置系统代理或 Claude Code 使用该代理

**优点：** 无需修改 Claude Code
**缺点：** 需要额外的代理工具

### 方案 2：DNS 重定向

在 hosts 文件中重定向 api.anthropic.com 到智谱的 IP。

**风险：** 可能导致其他工具无法访问 Anthropic 服务

### 方案 3：智谱自定义版本

智谱可能提供了 Claude Code 的定制版本，需要从智谱渠道获取。

### 方案 4：npm 全局配置

通过 npm 代理配置全局重定向请求。

## 需要获取的信息

1. 智谱提供的完整配置步骤（步骤二的详细内容）
2. 是否需要额外的代理工具
3. HTTP 代理的具体配置方式
4. 智谱是否提供了 Claude Code 的自定义安装包

## 下一步行动

1. 联系智谱技术支持，获取准确配置方法
2. 尝试 HTTP 代理方式
3. 查看是否有智谱提供的配置脚本或工具
