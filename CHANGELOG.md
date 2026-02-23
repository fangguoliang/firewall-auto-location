# Changelog - Firewall Auto Locator

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- IP 工具模块 (`ip_tools.py`) 提供高效的 IP 地址处理
  - `IPTrie` 类：IP 前缀树实现，提供最长前缀匹配（LPM）
  - `is_subnet_of()`：判断子网关系
  - `normalize_cidr()`：规范化 CIDR 地址
  - `parse_ip_range()`：解析 IP 范围
- `OPTIMIZATION_REPORT.md` - Claude Code 调试和分析报告
- `OPTIMIZATION_SUMMARY.md` - 代码优化总结
- `ANALYSIS.md` - 技术问题分析文档
- `CHANGELOG.md` - 变更日志（本文件）
- `.gitignore` - Git 忽略规则

### Fixed
- 修复 `tests/test_all.py` 中的 Unicode 编码问题
  - 将 Unicode emoji 替换为 ASCII 文本
  - 确保在 Windows GBK 编码环境下正常运行

### Changed
- 所有测试环境变量和临时文件已从版本控制中排除
- 改进了文档结构

## [1.0.0] - 2024-02-23

### Added
- 核心功能实现
  - `core_models.py` - 核心数据模型
  - `firewall_device.py` - 防火墙设备模型，支持 LPM 查询
  - `topology_builder.py` - 拓扑构建器
  - `policy_resolver.py` - 策略生成与解析
- 完整的单元测试套件
  - 18 个单元测试，100% 覆盖核心功能
  - 包含边缘情况和错误场景
- 文档
  - `README.md` - 项目概述和快速开始
  - `USER_GUIDE.md` - 用户使用指南
  - `SOLUTION.md` - 技术方案详解
  - `ARCHITECTURE.md` - 系统架构设计
  - `PERFORMANCE.md` - 性能优化指南

### Features
- 最长前缀匹配（LPM）查询
- 多 VRF 支持
- 路由表热更新
- 网段碎裂检测
- 非对称路由检测
- 多防火墙厂商支持（Palo Alto、Cisco ASA、Huawei、Fortinet）
- 策略命令生成（JSON 格式）

### Performance
- LPM 查询：O(n) 复杂度（按前缀长度预排序）
- 测试执行时间：22ms
- 内存占用：~200 bytes/route

### Dependencies
- Python >= 3.8
- ipaddress (标准库)

---

## 版本说明

- **[Unreleased]** - 正在开发中，尚未发布的更改
- **[1.0.0]** - 初始发布
