请优化防火墙自动定位系统的所有 Python 代码。

工作目录：C:\Users\Administrator\.openclaw\workspace\fw_auto_locator

## 优化任务清单

### 1. 代码质量审查
- 检查 core_models.py, firewall_device.py, topology_builder.py, policy_resolver.py
- 识别代码异味和改进点
- 改进命名和代码结构

### 2. 性能优化
- 优化 LPM（最长前缀匹配）查询算法
- 考虑引入 pytricia 或更高效的 IP 前缀匹配库
- 优化路由表构建和查找

### 3. 类型提示增强
- 确保所有函数有完整的类型提示
- 添加泛型类型提示
- 使用 typing 模块的最新特性

### 4. 错误处理改进
- 添加更多自定义异常类
- 改进错误消息（包含上下文）
- 添加输入验证装饰器

### 5. 文档完善
- 为所有类和函数添加完整 docstring
- 使用 Google 或 NumPy 风格的 docstring
- 添加代码示例

### 6. 代码格式化
- 统一代码风格（建议 88 字符行长）
- 改进导入顺序
- 添加必要的空行

### 7. 测试验证
- 运行 python tests/test_all.py
- 确保所有 18 个测试通过
- 如有测试失败，修复问题

### 8. 提交更改
- git add 所有修改的文件
- git commit -m "Optimization: {summary of major changes}"

执行顺序：1-8
