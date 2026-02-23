"""
综合策略解析器 - 整合所有核心功能
- 网段碎裂检测
- 自动拆单
- 全局策略生成
- 深坑防御（非对称路由、NAT、多VRF等）
"""

import ipaddress
import logging
from typing import Dict, List, Optional, Tuple
from core_models import (PolicyRule, ZoneMatch, RouteType, AsymmetricRouteWarning,
                         RouteNotFoundError, DataValidationError)
from firewall_device import FirewallDevice
from topology_builder import TopologyBuilder

# 配置日志
logger = logging.getLogger(__name__)


class NetworkFragmentationWarning:
    """网段碎裂警告"""
    def __init__(self, subnet: str, fragments: list):
        self.subnet = subnet
        self.fragments = fragments  # 每个碎片: {network, zone}

    def to_dict(self):
        return {
            "subnet": self.subnet,
            "fragments": self.fragments,
            "action": "auto_split"
        }


class PolicyResolver:
    """
    综合策略解析器

    核心职责：
    1. 接收用户提交的大网段对大网段策略请求
    2. 检测网段碎裂情况
    3. 自动拆单生成精确策略
    4. 检测非对称路由等风险
    5. 生成可执行的安全策略
    """

    def __init__(self):
        """初始化策略解析器"""
        # 防火墙设备注册表
        self._firewalls: Dict[str, FirewallDevice] = {}

        # 拓扑构建器
        self.topology_builder: Optional[TopologyBuilder] = None

        logger.info("策略解析器初始化完成")

    def register_firewall(self, fw_name: str, routes: List[dict], interfaces: List[dict]) -> bool:
        """
        注册防火墙并加载配置

        Args:
            fw_name: 防火墙名称
            routes: 路由表
            interfaces: 接口表

        Returns:
            bool: 注册是否成功
        """
        try:
            fw_device = FirewallDevice(fw_name)
            fw_device.load_routes(routes)
            fw_device.load_interfaces(interfaces)

            self._firewalls[fw_name] = fw_device

            # 如果拓扑构建器已存在，同时注册
            if self.topology_builder:
                self.topology_builder.register_firewall(fw_name, fw_device)

            logger.info(f"防火墙 [{fw_name}] 注册成功")
            return True

        except Exception as e:
            logger.error(f"防火墙 [{fw_name}] 注册失败: {e}")
            return False

    def set_topology_builder(self, builder: TopologyBuilder):
        """
        设置拓扑构建器

        Args:
            builder: TopologyBuilder 实例
        """
        self.topology_builder = builder

        # 将已注册的防火墙也注册到拓扑构建器
        for fw_name, fw_device in self._firewalls.items():
            builder.register_firewall(fw_name, fw_device)

        logger.info("拓扑构建器已关联")

    def resolve_subnet_fragmentation(self, subnet: str, firewall_device: FirewallDevice,
                                     vrf: str = "global") -> Tuple[List[dict], Optional[NetworkFragmentationWarning]]:
        """
        【核心算法】网段碎裂检测与拆分

        处理逻辑：
        1. 查找大网段内部的明细路由
        2. 计算剩余空间
        3. 对剩余空间进行 LPM 匹配
        4. 检测是否跨 Zone，自动拆分

        Args:
            subnet: 目标网段（CIDR）
            firewall_device: 防火墙设备对象
            vrf: VRF 名称

        Returns:
            tuple: (拆分后的网段列表, 碎裂警告)
        """
        try:
            target_net = ipaddress.ip_network(subnet, strict=False)
            result_mapping = []

            # 1. 查找所有落在目标大网段内部的"明细路由"
            internal_routes = firewall_device.get_routes_in_subnet(str(target_net), vrf)

            if not internal_routes:
                # 没有明细路由，直接进行 LPM 查询
                zone_match = firewall_device.get_zone_by_ip(str(target_net), vrf)
                if zone_match:
                    result_mapping.append({
                        "network": str(target_net),
                        "zone": zone_match.zone,
                        "matched_prefix": zone_match.matched_prefix,
                        "match_type": zone_match.match_type.value
                    })
                else:
                    raise RouteNotFoundError(f"未找到网段 {subnet} 的路由")
                return result_mapping, None

            # 2. 检测是否跨多个不同 Zone
            zones_set = set([r.zone for r in internal_routes])

            if len(zones_set) > 1:
                # 网段碎裂！需要拆分
                logger.warning(f"网段 {subnet} 横跨多个 Zone: {zones_set}")

                # 2.1 计算未被明细路由覆盖的"剩余空间"
                remaining_spaces = [target_net]
                for route in internal_routes:
                    new_remaining = []
                    route_net = ipaddress.ip_network(route.prefix, strict=False)

                    for space in remaining_spaces:
                        if route_net.subnet_of(space):
                            # 从父网段中剔除明细网段，返回剩余的网段碎片
                            excluded = list(space.address_exclude(route_net))
                            new_remaining.extend(excluded)
                        else:
                            new_remaining.append(space)
                    remaining_spaces = new_remaining

                # 2.2 将明细路由加入结果
                for route in internal_routes:
                    result_mapping.append({
                        "network": route.prefix,
                        "zone": route.zone,
                        "matched_prefix": route.prefix,
                        "match_type": "specific"
                    })

                # 2.3 对剩余的网段空间，进行最长前缀匹配 (LPM)
                for space in remaining_spaces:
                    zone_match = firewall_device.get_zone_by_ip(str(space), vrf)
                    if zone_match:
                        result_mapping.append({
                            "network": str(space),
                            "zone": zone_match.zone,
                            "matched_prefix": zone_match.matched_prefix,
                            "match_type": zone_match.match_type.value
                        })
                    else:
                        # 没有命中任何路由
                        result_mapping.append({
                            "network": str(space),
                            "zone": "UNKNOWN",
                            "matched_prefix": "None",
                            "match_type": "no_route"
                        })

                # 生成碎裂警告
                warning = NetworkFragmentationWarning(subnet, result_mapping)
                return result_mapping, warning

            else:
                # 所有明细路由都在同一个 Zone，不需要拆分
                result_mapping.append({
                    "network": str(target_net),
                    "zone": zones_set.pop(),
                    "matched_prefix": str(target_net),
                    "match_type": "combined"
                })
                return result_mapping, None

        except ValueError as e:
            logger.error(f"网段格式错误 [{subnet}]: {e}")
            raise DataValidationError(f"网段格式错误: {e}")

    def generate_policies(self, src_subnet: str, dst_subnet: str, protocol: str = "tcp",
                          port: str = "any", src_vrf: str = "global", dst_vrf: str = "global",
                          auto_split: bool = True) -> Tuple[List[PolicyRule], List[dict]]:
        """
        生成安全策略（支持自动拆单）

        Args:
            src_subnet: 源网段
            dst_subnet: 目的网段
            protocol: 协议
            port: 端口
            src_vrf: 源 VRF
            dst_vrf: 目的 VRF
            auto_split: 是否自动拆分网段碎裂

        Returns:
            tuple: (策略列表, 警告列表)
        """
        logger.info(f"开始生成策略: {src_subnet} ({src_vrf}) -> {dst_subnet} ({dst_vrf}) [{protocol}:{port}]")

        all_policies: List[PolicyRule] = []
        all_warnings: List[dict] = []

        # 1. 通过拓扑查找目标防火墙
        if not self.topology_builder:
            logger.error("拓扑构建器未设置")
            raise RouteNotFoundError("拓扑构建器未初始化")

        path_list = self.topology_builder.find_path_subnets(src_subnet, dst_subnet, src_vrf, dst_vrf)

        if not path_list:
            logger.warning(f"未找到路径: {src_subnet} -> {dst_subnet}")
            raise RouteNotFoundError(f"未找到路径: {src_subnet} -> {dst_subnet}")

        # 2. 对每条路径生成策略
        for path in path_list:
            fw_name = path["firewall"]
            fw_device = self._firewalls.get(fw_name)

            if not fw_device:
                logger.warning(f"防火墙 [{fw_name}] 未加载")
                continue

            # 2.1 解析目的网段的 Zone（可能需要拆分）
            try:
                dst_fragments, dst_warning = self.resolve_subnet_fragmentation(
                    dst_subnet, fw_device, path.get("dst_vrf", dst_vrf)
                )

                if dst_warning and auto_split:
                    all_warnings.append(dst_warning.to_dict())

            except Exception as e:
                logger.error(f"目的网段解析失败: {e}")
                continue

            # 2.2 解析源网段的 Zone（可能需要拆分）
            try:
                src_fragments, src_warning = self.resolve_subnet_fragmentation(
                    src_subnet, fw_device, path.get("src_vrf", src_vrf)
                )

                if src_warning and auto_split:
                    all_warnings.append(src_warning.to_dict())

            except Exception as e:
                logger.error(f"源网段解析失败: {e}")
                continue

            # 2.3 生成策略（笛卡尔积）
            for src_frag in src_fragments:
                for dst_frag in dst_fragments:
                    # 检查是否有 unknown zone
                    if src_frag["zone"] == "UNKNOWN" or dst_frag["zone"] == "UNKNOWN":
                        all_warnings.append({
                            "type": "unknown_zone",
                            "message": f"存在未知 Zone 的网段: Src={src_frag['zone']}, Dst={dst_frag['zone']}",
                            "risk_level": "high"
                        })
                        continue

                    policy = PolicyRule(
                        source_subnet=src_frag["network"],
                        destination_subnet=dst_frag["network"],
                        source_zone=src_frag["zone"],
                        destination_zone=dst_frag["zone"],
                        protocol=protocol,
                        port=port,
                        target_firewall=fw_name,
                        ingress_interface=path.get("ingress_interface", ""),
                        risk_level="normal"
                    )

                    all_policies.append(policy)

        # 3. 非对称路由检测
        asymmetric_warnings = self.topology_builder.detect_asymmetric_routing(
            src_subnet, dst_subnet, src_vrf, dst_vrf
        )
        if asymmetric_warnings:
            for warning in asymmetric_warnings:
                all_warnings.append(warning)
                # 标记所有相关策略为高风险
                for policy in all_policies:
                    policy.risk_level = "high"

        logger.info(f"策略生成完成，共 {len(all_policies)} 条策略，{len(all_warnings)} 个警告")
        return all_policies, all_warnings

    def format_policy_commands(self, policies: List[PolicyRule], vendor: str = "generic") -> List[str]:
        """
        格式化策略为可执行的命令

        Args:
            policies: 策略列表
            vendor: 厂商类型

        Returns:
            list: 命令列表
        """
        commands = []

        if vendor == "generic":
            # 通用格式
            for policy in policies:
                cmd = (
                    f"rule {policy.source_zone} -> {policy.destination_zone}\n"
                    f"  src: {policy.source_subnet}\n"
                    f"  dst: {policy.destination_subnet}\n"
                    f"  proto: {policy.protocol}\n"
                    f"  port: {policy.port}\n"
                    f"  device: {policy.target_firewall}\n"
                )
                commands.append(cmd)

        elif vendor == "huawei":
            # 华为防火墙命令格式
            for policy in policies:
                cmd = (
                    f"security-policy\n"
                    f"  rule name policy_{len(commands)+1}\n"
                    f"    source-zone {policy.source_zone}\n"
                    f"    destination-zone {policy.destination_zone}\n"
                    f"    source-address {policy.source_subnet}\n"
                    f"    destination-address {policy.destination_subnet}\n"
                    f"    source-port {policy.port}\n"
                    f"    destination-port {policy.port}\n"
                    f"    protocol {policy.protocol}\n"
                    f"    action permit"
                )
                commands.append(cmd)

        elif vendor == "paloalto":
            # Palo Alto 命令格式
            for policy in policies:
                cmd = (
                    f"set security rules from \"{policy.source_zone}\" to \"{policy.destination_zone}\"\n"
                    f"  name \"policy_{len(commands)+1}\"\n"
                    f"  source [{policy.source_subnet}]\n"
                    f"  destination [{policy.destination_subnet}]\n"
                    f"  application any\n"
                    f"  service {policy.protocol}/{policy.port}\n"
                    f"  action allow"
                )
                commands.append(cmd)

        return commands

    def get_statistics(self) -> dict:
        """
        获取统计信息

        Returns:
            dict: 统计信息
        """
        stats = {
            "total_firewalls": len(self._firewalls),
            "firewall_list": list(self._firewalls.keys()),
        }

        if self.topology_builder:
            stats.update(self.topology_builder.get_topology_summary())

        return stats


# ================= 测试代码 =================

if __name__ == "__main__":
    print("\n=== 策略解析器演示 ===\n")

    from topology_builder import TopologyBuilder

    # 创建解析器
    resolver = PolicyResolver()

    # 创建拓扑构建器
    builder = TopologyBuilder()
    resolver.set_topology_builder(builder)

    # 注册防火墙
    fw_core_routes = [
        {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        {"prefix": "10.0.0.0/8", "next_hop": "192.168.254.1", "zone": "Intranet", "vrf": "global"},
        {"prefix": "10.1.0.0/16", "next_hop": "192.168.254.2", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "192.168.1.0/24", "next_hop": "10.255.0.1", "zone": "Trust", "vrf": "global"},
    ]

    fw_core_interfaces = [
        {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Core_Trust", "vrf": "global"},
    ]

    resolver.register_firewall("FW-Core-01", fw_core_routes, fw_core_interfaces)

    # 加载核心路由
    core_routes = [
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.0.2", "vrf": "global"},
    ]
    builder.load_core_routes(core_routes)
    builder.build_topology_mapping()

    print("=== 测试1: 普通策略生成 ===")
    policies, warnings = resolver.generate_policies("10.1.0.0/16", "172.16.0.0/16", "tcp", "80")
    print(f"生成策略数: {len(policies)}")
    print(f"警告数: {len(warnings)}")

    for i, p in enumerate(policies, 1):
        print(f"\n策略 {i}:")
        print(f"  防火墙: {p.target_firewall}")
        print(f"  {p.source_zone} ({p.source_subnet}) -> {p.destination_zone} ({p.destination_subnet})")
        print(f"  {p.protocol}:{p.port}")

    print("\n=== 测试2: 网段碎裂检测（需要拆单）===")
    # 测试网段碎裂：192.168.0.0/16 跨越了多个 Zone
    fragmented_routes = [
        {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        {"prefix": "192.168.1.0/24", "next_hop": "10.1.1.1", "zone": "Zone_DB", "vrf": "global"},
        {"prefix": "192.168.2.0/24", "next_hop": "10.1.1.2", "zone": "Zone_APP", "vrf": "global"},
    ]
    resolver.register_firewall("FW-Fragment-Test", fragmented_routes, [])

    # 触发拆单测试
    policies2, warnings2 = resolver.generate_policies("10.1.0.0/16", "192.168.0.0/16", "tcp", "443")
    print(f"生成策略数: {len(policies2)} (预期拆分)")
    print(f"警告数: {len(warnings2)}")

    for i, w in enumerate(warnings2, 1):
        print(f"\n警告 {i}:")
        print(f"  类型: {w.get('subnet' if 'subnet' in w else 'type')}")
        if 'fragments' in w:
            print(f"  网段: {w['subnet']}")
            print(f"  拆分结果:")
            for f in w['fragments']:
                print(f"    - {f['network']} -> {f['zone']} ({f['match_type']})")

    print("\n=== 测试3: 生成命令 ===")
    commands = resolver.format_policy_commands(policies2[:2], vendor="generic")
    for i, cmd in enumerate(commands, 1):
        print(f"\n命令 {i}:")
        print(cmd)

    print("\n=== 统计信息 ===")
    import json
    print(json.dumps(resolver.get_statistics(), indent=2, ensure_ascii=False))
