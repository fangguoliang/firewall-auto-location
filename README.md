# 防火墙自动定位系统 - 产品级实现

基于 Gemini 问答记录的完整产品级解决方案

## 架构概述

本系统采用三层解耦架构：

1. **数据采集与标准化层** - 统一不同厂商设备的配置格式
2. **拓扑缓存与构建层** - 基于前缀树的高效路由查询
3. **在线计算与拆单层** - 毫秒级响应 + 自动网段碎裂拆单

## 核心特性

- ✅ 最长前缀匹配（LPM）
- ✅ 网段碎裂自动检测与拆单
- ✅ 全局拓扑构建（Next-Hop 缝合）
- ✅ 多 VRF/vSys 支持
- ✅ 非对称路由检测
- ✅ NAT 场景处理
- ✅ 产品级日志和异常处理
- ✅ 完整单元测试覆盖

## 使用方法

```python
from fw_auto_locator import FirewallDevice, TopologyBuilder, GlobalPolicyResolver

# 初始化系统
resolver = GlobalPolicyResolver()

# 加载配置
resolver.load_firewall("FW-Core-01", fw_routes, fw_interfaces)
resolver.load_core_switch(core_routes)

# 生成策略
policies = resolver.generate_policies(src_subnet, dst_subnet, protocol, port)
```

## 运行测试

```bash
python -m pytest tests/ -v
python main.py  # 运行完整演示
```
