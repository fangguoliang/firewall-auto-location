# 运行环境准备指南

## 一、系统要求

### 操作系统
- Windows 10/11 或 Linux
- macOS 10.15+ (Catalina)

### Python 版本
- Python 3.8 或更高版本
- 建议：Python 3.10+

## 二、安装步骤

### 1. 检查 Python 版本

```bash
python --version
# 或
python3 --version
```

如果未安装 Python，请从 https://python.org 下载安装。

### 2. 从 GitHub 克隆代码

```bash
git clone https://github.com/fangguoliang/firewall-auto-location.git
cd firewall-auto-location
```

### 3. 安装依赖

**本项目使用标准库，无需额外安装第三方库**

依赖列表：
- `ipaddress` - Python 标准库（已包含）
- `logging` - Python 标准库（已包含）
- `typing` - Python 标准库（已包含）
- `unittest` - Python 标准库（已包含）

### 4. 验证环境

```bash
# 运行测试套件
python tests/test_all.py

# 预期输出：
# 测试结果: True
# 运行测试: 18
# 失败数: 0
# 错误数: 0
# OK - All tests passed!
```

## 三、运行演示程序

### 方法 1：直接运行

```bash
python demo_simple.py
```

**预期输出：**
- Demo 1: LPM 查询测试
- Demo 2: 拓扑构建
- Demo 3: 网段碎裂检测

### 方法 2：使用 Python 解释器

```bash
python -m demo_simple
```

### 方法 3：在 IDE 中运行

- PyCharm: 右键点击 demo_simple.py → Run
- VS Code: 按 F5 或点击运行按钮

## 四、可能的问题及解决方案

### 问题 1：Python 命令找不到

**症状：**
```
'python' is not recognized as an internal or external command
```

**解决方案：**

1. 检查是否已安装 Python
2. 将 Python 添加到系统 PATH：
   - Windows: 设置 → 系统 → 高级系统设置 → 环境变量
   - 添加 Python 安装路径（如 `C:\Python311`）到 PATH

### 问题 2：模块导入错误

**症状：**
```
ModuleNotFoundError: No module named 'firewall_device'
```

**解决方案：**

确保在正确的目录下：
```bash
cd firewall-auto-location
python demo_simple.py
```

### 问题 3：中文字符乱码

**症状：**
输出中中文字符显示为乱码

**解决方案：**

**方法 A：设置环境变量（Windows）**
```bash
set PYTHONIOENCODING=utf-8
python demo_simple.py
```

**方法 B：在代码中设置编码**
在 demo_simple.py 开头添加：
```python
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
```

### 问题 4：权限错误

**症状：**
```
PermissionError: [Errno 13] Permission denied
```

**解决方案：**

**Windows:**
- 以管理员身份运行命令提示符
- 右键 → "以管理员身份运行"

**Linux/macOS:**
```bash
sudo python demo_simple.py
# 或
chmod +x demo_simple.py
./demo_simple.py
```

### 问题 5：演示执行到一半中断

**症状：**
Demo 执行部分后出错退出

**解决方案：**

查看完整错误信息：
```bash
python demo_simple.py 2>&1 | more
```

**最常见原因：**
- 网段路由配置不匹配（已修复）
- 内存不足
- 文件系统权限问题

## 五、高级配置

### 自定义日志级别

编辑 `demo_simple.py`，在开头添加：
```python
import logging
logging.basicConfig(level=logging.DEBUG)  # 显示所有日志
# 或
logging.basicConfig(level=logging.INFO)   # 仅显示重要日志
```

### 性能基准测试

```bash
python -m pytest tests/test_all.py -v --benchmark-only
```

### 生成覆盖率报告

```bash
pip install coverage
coverage run -m unittest tests.test_all
coverage report
```

## 六、IDE 配置

### PyCharm 配置

1. 打开项目 → File → Open → 选择 `firewall-auto-location` 目录
2. 设置 Python 解释器：
   - File → Settings → Project → Python Interpreter
   - 选择 Python 3.8+
3. 配置运行配置：
   - Run → Edit Configurations → 加号 → Python
   - Script: 选择 `demo_simple.py`
   - Working directory: 项目根目录

### VS Code 配置

1. 安装 Python 扩展
2. 打开项目文件夹
3. 按 `Ctrl+Shift+P` → "Python: Select Interpreter" → 选择 Python
4. 按 `F5` 运行

## 七、快速测试命令

### 测试命令速查

```bash
# 1. 检查 Python
python --version

# 2. 进入项目目录
cd firewall-auto-location

# 3. 运行演示
python demo_simple.py

# 4. 运行测试
python tests/test_all.py

# 5. 查看帮助
python main.py --help
```

## 八、环境变量（可选）

如果需要特殊配置：

```bash
# Linux/macOS
export PYTHONPATH=/path/to/firewall-auto-location:$PYTHONPATH
export LOG_LEVEL=DEBUG

# Windows
set PYTHONPATH=C:\path\to\firewall-auto-location;%PYTHONPATH%
set LOG_LEVEL=DEBUG
```

## 九、故障排除检查清单

- [ ] Python 版本 >= 3.8
- [ ] 在正确的项目目录下
- [ ] 所有文件都存在（core_models.py, firewall_device.py 等）
- [ ] 文件权限正确
- [ ] 没有防火墙阻止
- [ ] 磁盘空间足够
- [ ] 没有其他 Python 环境冲突

## 十、获取帮助

1. **查看 README.md** - 项目概述
2. **查看 USER_GUIDE.md** - 详细使用指南
3. **运行单元测试** - 验证环境：`python tests/test_all.py`
4. **查看 GitHub Issues** - https://github.com/fangguoliang/firewall-auto-location/issues

## 十一、成功标志

环境准备成功的标志：

```bash
$ python demo_simple.py
======================================================================
  Firewall Auto Locator System v1.0
======================================================================

======================================================================
  Demo 1: FirewallDevice - Longest Prefix Match (LPM)
======================================================================

Loading routes...
[OK] Routes loaded: 5

LPM Query Tests:
  ...（详细输出）

======================================================================
  Demo 2: TopologyBuilder - Network Topology
======================================================================
  ...（详细输出）

======================================================================
  Demo 3: Network Fragmentation Detection
======================================================================
  ...（详细输出）

======================================================================
  [OK] All demos completed!
======================================================================
```

---

**准备就绪！开始使用防火墙自动定位系统！**
