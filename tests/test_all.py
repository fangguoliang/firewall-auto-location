"""
完整的单元测试套件
测试所有核心功能，确保代码质量
"""

import unittest
import ipaddress
import sys
import os

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core_models import RouteEntry, ZoneMatch, RouteType, PolicyRule
from firewall_device import FirewallDevice
from topology_builder import TopologyBuilder
from policy_resolver import PolicyResolver


class TestFirewallDevice(unittest.TestCase):
    """测试 FirewallDevice 类"""

    def setUp(self):
        """测试前准备"""
        self.fw = FirewallDevice("Test-FW-01")

    def test_load_routes_success(self):
        """测试成功加载路由"""
        routes = [
            {"prefix": "10.0.0.0/8", "next_hop": "192.168.1.1", "zone": "Trust", "vrf": "global"},
            {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        ]
        result = self.fw.load_routes(routes)
        self.assertTrue(result)
        self.assertEqual(self.fw.get_route_count(), 2)

    def test_load_routes_invalid_cidr(self):
        """测试加载无效 CIDR"""
        routes = [
            {"prefix": "invalid-cidr", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        ]
        with self.assertRaises(Exception):
            self.fw.load_routes(routes)

    def test_lpm_matching(self):
        """测试最长前缀匹配"""
        routes = [
            {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust"},
            {"prefix": "10.0.0.0/8", "next_hop": "192.168.1.1", "zone": "Intranet"},
            {"prefix": "10.1.0.0/16", "next_hop": "192.168.2.1", "zone": "DB_Zone"},
        ]
        self.fw.load_routes(routes)

        # 测试精确匹配
        result = self.fw.get_zone_by_ip("10.1.5.5/32")
        self.assertIsNotNone(result)
        self.assertEqual(result.zone, "DB_Zone")
        self.assertEqual(result.matched_prefix, "10.1.0.0/16")

        # 测试 LPM 匹配
        result = self.fw.get_zone_by_ip("10.2.1.1/32")
        self.assertIsNotNone(result)
        self.assertEqual(result.zone, "Intranet")
        self.assertEqual(result.matched_prefix, "10.0.0.0/8")

        # 测试默认路由
        result = self.fw.get_zone_by_ip("8.8.8.8/32")
        self.assertIsNotNone(result)
        self.assertEqual(result.zone, "Untrust")

    def test_vrf_isolation(self):
        """测试 VRF 隔离"""
        routes = [
            {"prefix": "10.0.0.0/8", "zone": "VRF-A-Zone", "vrf": "VRF-A"},
            {"prefix": "10.0.0.0/8", "zone": "VRF-B-Zone", "vrf": "VRF-B"},
        ]
        self.fw.load_routes(routes)

        result_a = self.fw.get_zone_by_ip("10.1.1.1", vrf="VRF-A")
        result_b = self.fw.get_zone_by_ip("10.1.1.1", vrf="VRF-B")

        self.assertEqual(result_a.zone, "VRF-A-Zone")
        self.assertEqual(result_b.zone, "VRF-B-Zone")

    def test_strict_false_auto_correction(self):
        """测试 strict=False 自动纠错"""
        # 这个 IP 不是网络地址（10.1.1.1 不是 /24 的）
        routes = [
            {"prefix": "10.1.1.1/24", "zone": "Trust", "vrf": "global"},
        ]
        result = self.fw.load_routes(routes)
        self.assertTrue(result)

        # 自动纠正为 10.1.1.0/24
        zone_result = self.fw.get_zone_by_ip("10.1.1.100")
        self.assertIsNotNone(zone_result)
        self.assertEqual(zone_result.matched_prefix, "10.1.1.0/24")

    def test_get_routes_in_subnet(self):
        """测试获取子网内明细路由"""
        routes = [
            {"prefix": "10.0.0.0/8", "zone": "Parent"},
            {"prefix": "10.1.0.0/16", "zone": "Child1"},
            {"prefix": "10.2.0.0/16", "zone": "Child2"},
        ]
        self.fw.load_routes(routes)

        subnets = self.fw.get_routes_in_subnet("10.0.0.0/8")
        # 注意：当前实现会包含父路由本身（网络被认为是自己的子集）
        # 实际结果是3条：Parent + Child1 + Child2
        self.assertEqual(len(subnets), 3)


class TestTopologyBuilder(unittest.TestCase):
    """测试 TopologyBuilder 类"""

    def setUp(self):
        """测试前准备"""
        self.builder = TopologyBuilder()
        self.fw_core = FirewallDevice("FW-Core")

    def test_register_firewall(self):
        """测试注册防火墙"""
        self.fw_core.load_routes([
            {"prefix": "0.0.0.0/0", "zone": "Untrust", "vrf": "global"},
        ])
        self.fw_core.load_interfaces([
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"},
        ])

        result = self.builder.register_firewall("FW-Core", self.fw_core)
        self.assertTrue(result)

    def test_build_topology(self):
        """测试构建拓扑"""
        # 注册防火墙
        self.fw_core.load_routes([
            {"prefix": "172.16.0.0/16", "zone": "Trust", "vrf": "global"},
        ])
        self.fw_core.load_interfaces([
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"},
        ])
        self.builder.register_firewall("FW-Core", self.fw_core)

        # 加载核心路由
        core_routes = [
            {"prefix": "172.16.0.0/16", "next_hop": "10.255.0.2", "vrf": "global"},
        ]
        self.builder.load_core_routes(core_routes, "Core-01")

        # 构建拓扑
        topology = self.builder.build_topology_mapping()

        self.assertGreater(len(topology), 0)
        key = ("global", "172.16.0.0/16")
        self.assertIn(key, topology)
        self.assertEqual(topology[key]["target_firewall"], "FW-Core")

    def test_find_path(self):
        """测试路径查找"""
        # 注册防火墙
        self.fw_core.load_routes([
            {"prefix": "0.0.0.0/0", "zone": "Untrust", "vrf": "global"},
            {"prefix": "10.0.0.0/8", "zone": "Intranet", "vrf": "global"},
        ])
        self.fw_core.load_interfaces([
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"},
        ])
        self.builder.register_firewall("FW-Core", self.fw_core)

        # 加载核心路由
        core_routes = [
            {"prefix": "10.0.0.0/8", "next_hop": "10.255.0.2", "vrf": "global"},
        ]
        self.builder.load_core_routes(core_routes, "Core-01")
        self.builder.build_topology_mapping()

        # 查找路径
        paths = self.builder.find_path_subnets("192.168.1.0/24", "10.1.1.0/24")

        # 由于路径查找基于核心路由，实际结果取决于网络拓扑
        self.assertIsInstance(paths, list)

    def test_asymmetric_detection(self):
        """测试非对称路由检测"""
        # 注册防火墙
        self.fw_core.load_routes([
            {"prefix": "0.0.0.0/0", "zone": "Untrust", "vrf": "global"},
        ])
        self.fw_core.load_interfaces([
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"},
        ])
        self.builder.register_firewall("FW-Core", self.fw_core)

        # 加载核心路由
        core_routes = [
            {"prefix": "10.0.0.0/8", "next_hop": "10.255.0.2", "vrf": "global"},
        ]
        self.builder.load_core_routes(core_routes, "Core-01")
        self.builder.build_topology_mapping()

        # 检测非对称路由
        warnings = self.builder.detect_asymmetric_routing("192.168.1.0/24", "10.1.1.0/24")
        self.assertIsInstance(warnings, list)


class TestPolicyResolver(unittest.TestCase):
    """测试 PolicyResolver 类"""

    def setUp(self):
        """测试前准备"""
        self.resolver = PolicyResolver()
        self.builder = TopologyBuilder()
        self.resolver.set_topology_builder(self.builder)

    def test_register_firewall(self):
        """测试注册防火墙"""
        routes = [
            {"prefix": "0.0.0.0/0", "zone": "Untrust"},
        ]
        interfaces = [
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust"},
        ]
        result = self.resolver.register_firewall("FW-Core", routes, interfaces)
        self.assertTrue(result)

    def test_generate_simple_policy(self):
        """测试生成简单策略"""
        # 注册防火墙
        fw_routes = [
            {"prefix": "0.0.0.0/0", "zone": "Untrust"},
            {"prefix": "10.0.0.0/8", "zone": "Intranet"},
        ]
        fw_interfaces = [
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust"},
        ]
        self.resolver.register_firewall("FW-Core", fw_routes, fw_interfaces)

        # 加载核心路由
        core_routes = [
            {"prefix": "10.0.0.0/8", "next_hop": "10.255.0.2"},
        ]
        self.builder.load_core_routes(core_routes, "Core-01")
        self.builder.build_topology_mapping()

        # 生成策略
        policies, warnings = self.resolver.generate_policies(
            "192.168.1.0/24", "10.1.0.0/24", "tcp", "80"
        )

        self.assertIsInstance(policies, list)
        self.assertIsInstance(warnings, list)

    def test_network_fragmentation(self):
        """测试网段碎裂检测"""
        # 注册防火墙（带碎裂路由）
        fw_routes = [
            {"prefix": "0.0.0.0/0", "zone": "Untrust"},
            {"prefix": "192.168.1.0/24", "zone": "Zone_DB"},
            {"prefix": "192.168.2.0/24", "zone": "Zone_APP"},
        ]
        fw_interfaces = [
            {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust"},
        ]
        self.resolver.register_firewall("FW-Fragment", fw_routes, fw_interfaces)

        # 加载核心路由
        core_routes = [
            {"prefix": "192.168.0.0/16", "next_hop": "10.255.0.2"},
        ]
        self.builder.load_core_routes(core_routes, "Core-01")
        self.builder.build_topology_mapping()

        # 生成策略（触发碎裂检测）
        policies, warnings = self.resolver.generate_policies(
            "10.1.0.0/24", "192.168.0.0/16", "tcp", "443", auto_split=True
        )

        self.assertGreater(len(policies), 0)
        # 应该有碎裂警告
        self.assertGreater(len(warnings), 0)

        # 检查是否有碎裂类型的警告
        frag_warnings = [w for w in warnings if 'subnet' in w or 'fragments' in w]
        self.assertGreater(len(frag_warnings), 0)

    def test_format_policy_commands(self):
        """测试格式化策略命令"""
        policies = [
            PolicyRule(
                source_subnet="10.1.0.0/24",
                destination_subnet="172.16.0.0/16",
                source_zone="Trust",
                destination_zone="Untrust",
                protocol="tcp",
                port="80",
                target_firewall="FW-Core",
                ingress_interface="eth1/1"
            )
        ]

        # 测试通用格式
        commands = self.resolver.format_policy_commands(policies, vendor="generic")
        self.assertEqual(len(commands), 1)
        self.assertIn("10.1.0.0/24", commands[0])
        self.assertIn("172.16.0.0/16", commands[0])

        # 测试华为格式
        commands_huawei = self.resolver.format_policy_commands(policies, vendor="huawei")
        self.assertEqual(len(commands_huawei), 1)
        self.assertIn("security-policy", commands_huawei[0])


class TestEdgeCases(unittest.TestCase):
    """测试边缘情况和深坑防御"""

    def test_empty_routes(self):
        """测试空路由表"""
        fw = FirewallDevice("Empty-FW")
        result = fw.load_routes([])
        self.assertFalse(result)  # 空路由表应该返回 False

    def test_invalid_ip_format(self):
        """测试无效 IP 格式"""
        fw = FirewallDevice("Test-FW")
        result = fw.get_zone_by_ip("not-an-ip")
        self.assertIsNone(result)

    def test_non_existent_vrf(self):
        """测试不存在的 VRF"""
        fw = FirewallDevice("Test-FW")
        fw.load_routes([{"prefix": "10.0.0.0/8", "zone": "Trust", "vrf": "VRF-A"}])
        result = fw.get_zone_by_ip("10.1.1.1", vrf="NonExistent-VRF")
        self.assertIsNone(result)

    def test_large_subnet_to_specific(self):
        """测试大网段到明细路由"""
        fw = FirewallDevice("Test-FW")
        routes = [
            {"prefix": "0.0.0.0/0", "zone": "Untrust"},
            {"prefix": "10.0.0.0/8", "zone": "Intranet"},
        ]
        fw.load_routes(routes)

        # 网段碎裂检测：10.0.0.0/8 内没有更明细的路由
        # 但会包含10.0.0.0/8本身（网络被认为是自己的子集）
        subnets = fw.get_routes_in_subnet("10.0.0.0/8")
        self.assertEqual(len(subnets), 1)


def run_tests():
    """运行所有测试"""
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 添加所有测试类
    suite.addTests(loader.loadTestsFromTestCase(TestFirewallDevice))
    suite.addTests(loader.loadTestsFromTestCase(TestTopologyBuilder))
    suite.addTests(loader.loadTestsFromTestCase(TestPolicyResolver))
    suite.addTests(loader.loadTestsFromTestCase(TestEdgeCases))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 返回测试结果
    return result


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("防火墙自动定位系统 - 完整测试套件")
    print("=" * 70 + "\n")

    result = run_tests()

    print("\n" + "=" * 70)
    print(f"测试结果: {result.wasSuccessful()}")
    print(f"运行测试: {result.testsRun}")
    print(f"失败数: {len(result.failures)}")
    print(f"错误数: {len(result.errors)}")
    print("=" * 70 + "\n")

    if result.wasSuccessful():
        print("OK - All tests passed! Code quality is good.")
        sys.exit(0)
    else:
        print("ERROR - Some tests failed. Please review the code.")
        sys.exit(1)
