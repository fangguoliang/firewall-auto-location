"""
防火墙自动定位系统 - 主演示程序
完整展示系统的所有核心功能
"""

import sys
from firewall_device import FirewallDevice
from topology_builder import TopologyBuilder
from policy_resolver import PolicyResolver, DataValidationError, RouteNotFoundError


def print_section(title):
    """打印分节标题"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70 + "\n")


def demo_firewall_device():
    """演示 FirewallDevice - 单台防火墙的精确映射"""
    print_section("Demo 1: FirewallDevice - 最长前缀匹配（LPM）")

    # 创建防火墙实例
    fw_core = FirewallDevice("FW-Core-01")

    # 加载路由表（模拟从设备采集的数据）
    fw_routes = [
        {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        {"prefix": "10.0.0.0/8", "next_hop": "192.168.254.1", "zone": "Intranet", "vrf": "global"},
        {"prefix": "10.1.0.0/16", "next_hop": "192.168.254.2", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "10.2.0.0/16", "next_hop": "192.168.254.3", "zone": "APP_Zone", "vrf": "global"},
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.0.5", "zone": "Trust", "vrf": "global"},
        # 多 VRF 示例
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.1.1", "zone": "VRF_A_Trust", "vrf": "VRF-A"},
    ]

    print("加载路由表...")
    fw_core.load_routes(fw_routes)
    print(f"[OK] 路由表加载完成，共 {fw_core.get_route_count()} 条\n")

    # 测试 LPM 查询
    print("LPM 查询测试:")
    test_cases = [
        ("10.1.5.5/32", "global", "命中 10.1.0.0/16 (DB_Zone)"),
        ("10.2.1.1/32", "global", "命中 10.2.0.0/16 (APP_Zone)"),
        ("10.3.1.1/32", "global", "命中 10.0.0.0/8 (Intranet)"),
        ("8.8.8.8/32", "global", "命中 0.0.0.0/0 (Untrust)"),
        ("172.16.1.1/32", "VRF-A", "命中 172.16.0.0/16 (VRF_A_Trust)"),
    ]

    for ip, vrf, expected in test_cases:
        result = fw_core.get_zone_by_ip(ip, vrf)
        print(f"  查询: {ip:<20} (VRF: {vrf:<8}) -> Zone: {result}")
        print(f"      预期: {expected}")

    return fw_core


def demo_topology_builder(fw_core):
    """演示 TopologyBuilder - 全网拓扑构建"""
    print_section("Demo 2: TopologyBuilder - 全网拓扑构建")

    # 创建拓扑构建器
    builder = TopologyBuilder()

    # 创建第二个防火墙
    fw_branch = FirewallDevice("FW-Branch-A")

    # 加载防火墙接口配置
    fw_core.load_interfaces([
        {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Core_Trust", "vrf": "global"},
        {"ip": "10.255.0.1/30", "name": "eth1/2", "zone": "Core_Untrust", "vrf": "global"},
    ])

    fw_branch.load_interfaces([
        {"ip": "10.255.0.6/30", "name": "vlan100", "zone": "Branch_Trust", "vrf": "global"},
    ])

    # 加载防火墙路由
    fw_branch.load_routes([
        {"prefix": "192.168.200.0/24", "next_hop": "10.255.1.1", "zone": "Trust", "vrf": "global"},
    ])

    # 注册防火墙到拓扑系统
    builder.register_firewall("FW-Core-01", fw_core)
    builder.register_firewall("FW-Branch-A", fw_branch)

    # 加载核心交换机路由表
    print("加载核心交换机路由表...")
    core_routing_data = [
        {"prefix": "172.16.0.0/12", "next_hop": "10.255.0.2", "vrf": "global"},
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.0.6", "vrf": "global"},
        {"prefix": "8.8.0.0/16", "next_hop": "10.0.0.1", "vrf": "global"},  # 未知设备路由
    ]
    builder.load_core_routes(core_routing_data, core_name="Core-Switch-01")

    # 构建拓扑映射
    print("构建全网拓扑映射...\n")
    topology = builder.build_topology_mapping()

    # 输出拓扑摘要
    summary = builder.get_topology_summary()
    print("拓扑摘要:")
    print(f"  注册防火墙: {summary['registered_fws']}")
    print(f"  拓扑映射数: {summary['topology_mapping_count']}")
    print(f"  总接口数: {summary['total_interfaces']}\n")

    # 展示部分拓扑映射
    print("拓扑映射示例（前3条）:")
    count = 0
    for key, info in topology.items():
        if count >= 3:
            break
        vrf, prefix = key
        print(f"  [{vrf}] {prefix:<20} -> Firewall: {info['target_firewall']}")
        print(f"    接口: {info['ingress_interface']} (Zone: {info['ingress_zone']})")
        print(f"    路径: {info['path']}")
        count += 1

    return builder


def demo_network_fragmentation(resolver):
    """演示网段碎裂检测与自动拆单"""
    print_section("Demo 3: 网段碎裂检测与自动拆单")

    # 注册一个存在网段碎裂的防火墙
    print("注册测试防火墙（存在网段碎裂）...")

    # 这个路由表中，192.168.0.0/16 被拆分为多个不同 Zone 的明细路由
    fragmented_routes = [
        {"prefix": "0.0.0.0/0", "zone": "Untrust", "vrf": "global"},
        {"prefix": "192.168.1.0/24", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "192.168.2.0/24", "zone": "APP_Zone", "vrf": "global"},
        {"prefix": "192.168.3.0/24", "zone": "WEB_Zone", "vrf": "global"},
    ]

    resolver.register_firewall(
        "FW-Fragment-Test",
        fragmented_routes,
        [{"ip": "10.255.0.10/30", "name": "eth1", "zone": "Trust", "vrf": "global"}]
    )

    print("网段碎裂情况:")
    print("  192.168.0.0/16 (大网段)")
    print("    ├─ 192.168.1.0/24 -> DB_Zone")
    print("    ├─ 192.168.2.0/24 -> APP_Zone")
    print("    └─ 192.168.3.0/24 -> WEB_Zone\n")

    # 触发网段拆分
    print("生成策略（会自动检测并拆分）...")
    policies, warnings = resolver.generate_policies(
        src_subnet="10.1.0.0/24",
        dst_subnet="192.168.0.0/16",
        protocol="tcp",
        port="443",
        auto_split=True
    )

    print(f"\n✓ 生成策略数: {len(policies)}")
    print(f"✓ 警告数: {len(warnings)}\n")

    # 显示拆分结果
    print("网段碎裂警告:")
    for i, warning in enumerate(warnings[:3], 1):  # 只显示前3个
        print(f"\n  警告 {i}:")
        if 'subnet' in warning:
            print(f"    网段: {warning['subnet']}")
            print(f"    行动: {warning.get('action', 'unknown')}")

    print("\n自动拆分后的策略:")
    for i, policy in enumerate(policies[:5], 1):
        print(f"\n  策略 {i}:")
        print(f"    源: {policy.source_zone} ({policy.source_subnet})")
        print(f"    目: {policy.destination_zone} ({policy.destination_subnet})")
        print(f"    服务: {policy.protocol}:{policy.port}")
        print(f"    防火墙: {policy.target_firewall}")


def demo_complete_workflow():
    """演示完整的工作流程"""
    print_section("Demo 4: 完整工作流程")

    # 初始化系统
    print("初始化防火墙自动定位系统...\n")

    resolver = PolicyResolver()
    builder = TopologyBuilder()
    resolver.set_topology_builder(builder)

    # 注册防火墙
    print("注册防火墙...")
    fw_routes = [
        {"prefix": "0.0.0.0/0", "zone": "Untrust", "vrf": "global"},
        {"prefix": "10.0.0.0/8", "zone": "Intranet", "vrf": "global"},
        {"prefix": "10.1.0.0/16", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "10.2.0.0/16", "zone": "APP_Zone", "vrf": "global"},
        {"prefix": "172.16.0.0/16", "zone": "Trust", "vrf": "global"},
    ]

    fw_interfaces = [
        {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"},
    ]

    resolver.register_firewall("FW-Core-01", fw_routes, fw_interfaces)

    # 加载核心路由
    builder.load_core_routes([
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.0.2", "vrf": "global"},
    ], "Core-Switch-01")

    builder.build_topology_mapping()

    # 用户提交策略订单
    print("\n用户提交策略订单:")
    print("  源: 10.1.0.0/24 (办公网)")
    print("  目: 172.16.0.0/16 (生产网)")
    print("  协议: TCP 443 (HTTPS)\n")

    # 生成策略
    try:
        policies, warnings = resolver.generate_policies(
            src_subnet="10.1.0.0/24",
            dst_subnet="172.16.0.0/16",
            protocol="tcp",
            port="443"
        )

        print(f"✓ 策略生成成功")
        print(f"  生成策略数: {len(policies)}")
        print(f"  警告数: {len(warnings)}\n")

        # 显示策略详情
        print("策略详情:")
        for i, policy in enumerate(policies, 1):
            print(f"\n  策略 #{i}:")
            print(f"    源 Zone:      {policy.source_zone} ({policy.source_subnet})")
            print(f"    目 Zone:      {policy.destination_zone} ({policy.destination_subnet})")
            print(f"    服务:         {policy.protocol}:{policy.port}")
            print(f"    目标防火墙:   {policy.target_firewall}")
            print(f"    入接口:       {policy.ingress_interface}")
            print(f"    风险等级:     {policy.risk_level}")

        # 生成可执行命令
        print("\n可执行命令（通用格式）:")
        commands = resolver.format_policy_commands(policies, vendor="generic")
        for i, cmd in enumerate(commands, 1):
            print(f"\n  命令 #{i}:")
            for line in cmd.split('\n'):
                print(f"    {line}")

    except RouteNotFoundError as e:
        print(f"❌ 策略生成失败: {e}")
    except Exception as e:
        print(f"❌ 发生错误: {e}")

    # 统计信息
    print("\n" + "-" * 70)
    print("系统统计:")
    stats = resolver.get_statistics()
    print(f"  总防火墙数: {stats['total_firewalls']}")
    print(f"  拓扑映射数: {stats['topology_mapping_count']}")
    print(f"  已注册防火墙: {', '.join(stats['firewall_list'])}")
    print("-" * 70)


def main():
    """主函数"""
    print("\n" + "=" * 70)
    print("  防火墙自动定位系统 - 产品级完整演示")
    print("  Firewall Auto Locator System v1.0")
    print("=" * 70)

    try:
        # Demo 1: FirewallDevice
        fw_core = demo_firewall_device()

        # Demo 2: TopologyBuilder
        builder = demo_topology_builder(fw_core)

        # Demo 3: 网段碎裂检测
        resolver = PolicyResolver()
        resolver.set_topology_builder(builder)
        demo_network_fragmentation(resolver)

        # Demo 4: 完整工作流程
        demo_complete_workflow()

        print("\n" + "=" * 70)
        print(f"[OK] 演示完成！")
        print("=" * 70 + "\n")

        print("提示: 运行 'python -m tests.test_all' 执行完整的单元测试")

    except Exception as e:
        print(f"\n[X] 演示过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
