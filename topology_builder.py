"""
利用核心路由构建全网 FW 拓扑关系（全局拓扑）
通过比对 Core Switch 的路由 Next-Hop 与防火墙接口 IP，缝合全局拓扑
"""

import logging
from typing import Dict, List
from core_models import RouteEntry, FirewallInfo

# 配置日志
logger = logging.getLogger(__name__)


class TopologyBuilder:
    """
    全网拓扑构建器，通过核心交换机的路由下一跳来定位流量穿过哪台防火墙。

    核心功能：
    - 将核心交换机路由表中的 Next-Hop 与防火墙接口 IP "缝合"
    - 生成全局路径映射表
    - 支持多防火墙、多核心交换机环境
    """

    def __init__(self):
        """初始化拓扑构建器"""
        # 核心交换机路由表: [{"prefix": "192.168.0.0/16", "next_hop": "10.255.0.2", ...}]
        self.core_routes: List[dict] = []

        # 防火墙注册表: {hostname: FirewallDevice实例}
        self._firewalls: Dict[str, any] = {}

        # 全局接口 IP 查找表: {(vrf, ip): {"fw_name": "FW-Core-01", "interface": {...}}}
        self.global_fw_interfaces: Dict[tuple, dict] = {}

        # 拓扑映射表: {(src_vrf, dst_vrf, prefix): {...}}
        self.topology_map: Dict[tuple, dict] = {}

        logger.info("拓扑构建器初始化完成")

    def register_firewall(self, fw_name: str, firewall_device: any) -> bool:
        """
        注册防火墙到拓扑系统

        Args:
            fw_name: 防火墙名称
            firewall_device: FirewallDevice 实例

        Returns:
            bool: 注册是否成功
        """
        try:
            if not fw_name or not firewall_device:
                logger.error("防火墙注册失败：参数为空")
                return False

            self._firewalls[fw_name] = firewall_device

            # 收集该防火墙的所有接口到全局查找表
            interfaces = firewall_device.get_all_interfaces()
            for intf in interfaces:
                key = (intf['vrf'], intf['clean_ip'])
                self.global_fw_interfaces[key] = {
                    "fw_name": fw_name,
                    "interface": intf,
                    "device": firewall_device
                }

            logger.info(f"防火墙 [{fw_name}] 注册成功，接口数: {len(interfaces)}")
            return True

        except Exception as e:
            logger.error(f"防火墙 [{fw_name}] 注册异常: {e}")
            return False

    def load_core_routes(self, routes: List[dict], core_name: str = "Core") -> bool:
        """
        加载核心交换机的路由表

        Args:
            routes: 路由列表，格式: [{"prefix": "192.168.0.0/16", "next_hop": "10.255.0.2", "vrf": "global"}]
            core_name: 核心交换机名称

        Returns:
            bool: 加载是否成功
        """
        try:
            count = 0
            for route in routes:
                route['core_name'] = core_name
                self.core_routes.append(route)
                count += 1

            logger.info(f"核心交换机 [{core_name}] 路由表加载完成，共 {count} 条")
            return True

        except Exception as e:
            logger.error(f"核心交换机 [{core_name}] 路由表加载异常: {e}")
            return False

    def build_topology_mapping(self) -> Dict[tuple, dict]:
        """
        【核心算法】：遍历核心路由，通过下一跳 IP 匹配防火墙接口，生成全局路径映射

        处理流程：
        1. 遍历每个核心路由
        2. 通过 Next-Hop IP 查找对应的防火墙
        3. 构建路径映射

        Returns:
            dict: 拓扑映射表
        """
        logger.info("开始构建全网拓扑映射...")

        topology_map: Dict[tuple, dict] = {}
        matched_count = 0
        unmatched_count = 0

        for route in self.core_routes:
            prefix = route.get("prefix")
            next_hop = route.get("next_hop")
            src_vrf = route.get("vrf", "global")
            core_name = route.get("core_name", "Core")

            if not prefix or not next_hop:
                continue

            # 核心缝合逻辑：核心路由的下一跳是否指向了某台已注册的防火墙接口？
            fw_interface_info = None
            for vrf in [src_vrf, "global"]:  # 尝试匹配 VRF 和 default
                key = (vrf, next_hop)
                if key in self.global_fw_interfaces:
                    fw_interface_info = self.global_fw_interfaces[key]
                    break

            if fw_interface_info:
                fw_info = fw_interface_info["interface"]
                fw_device = fw_interface_info["device"]

                topology_map[(src_vrf, prefix)] = {
                    "next_hop_ip": next_hop,
                    "target_firewall": fw_interface_info["fw_name"],
                    "ingress_interface": fw_info["name"],
                    "ingress_zone": fw_info["zone"],
                    "ingress_vrf": fw_info["vrf"],
                    "path": [f"{core_name} -> {fw_interface_info['fw_name']}"],
                    "source": "core_route_analysis"
                }
                matched_count += 1
            else:
                # 下一跳指向其他路由器或未知设备
                topology_map[(src_vrf, prefix)] = {
                    "next_hop_ip": next_hop,
                    "target_firewall": "Unknown",
                    "ingress_interface": "",
                    "ingress_zone": "",
                    "ingress_vrf": "",
                    "path": [f"{core_name} -> Unknown({next_hop})"],
                    "source": "core_route_analysis"
                }
                unmatched_count += 1

        self.topology_map = topology_map

        logger.info(f"拓扑映射构建完成。成功缝合: {matched_count} 条，未知目标: {unmatched_count} 条")
        logger.info(f"已注册防火墙数: {len(self._firewalls)}")

        return topology_map

    def find_path_subnets(self, src_subnet: str, dst_subnet: str, src_vrf: str = "global",
                          dst_vrf: str = "global") -> List[dict]:
        """
        查找两个网段之间的路径和涉及的防火墙

        Args:
            src_subnet: 源网段
            dst_subnet: 目的网段
            src_vrf: 源 VRF
            dst_vrf: 目的 VRF

        Returns:
            list: 路径信息列表
        """
        logger.info(f"查询路径: {src_subnet} ({src_vrf}) -> {dst_subnet} ({dst_vrf})")

        # 1. 查找目的网段经过的防火墙（通过拓扑映射）
        target_firewalls = []
        for (vrf, prefix), topology_info in self.topology_map.items():
            # 检查目的网段是否在拓扑映射的网段内
            try:
                import ipaddress
                top_network = ipaddress.ip_network(prefix, strict=False)
                dst_network = ipaddress.ip_network(dst_subnet, strict=False)

                # 如果是同一个 VRF 且拓扑网段包含目的网段
                if vrf == dst_vrf and dst_network.subnet_of(top_network):
                    if topology_info["target_firewall"] != "Unknown":
                        target_firewalls.append(topology_info)
            except (ValueError, TypeError):
                continue

        if not target_firewalls:
            logger.warning(f"未找到网段 {dst_subnet} ({dst_vrf}) 的防火墙路径")
            return []

        # 2. 对每个目标防火墙，查询源 Zone 和目的 Zone
        results = []
        for fw_info in target_firewalls:
            fw_name = fw_info["target_firewall"]
            fw_device = self._firewalls.get(fw_name)

            if not fw_device:
                logger.warning(f"防火墙 [{fw_name}] 未加载")
                continue

            ingress_vrf = fw_info.get("ingress_vrf", dst_vrf)

            # 查询目的 Zone
            dst_zone_result = fw_device.get_zone_by_ip(dst_subnet, ingress_vrf)

            # 查询源 Zone（RPF 逆向路由检查）
            src_zone_result = fw_device.get_zone_by_ip(src_subnet, ingress_vrf)

            if dst_zone_result:
                result = {
                    "firewall": fw_name,
                    "src_zone": src_zone_result.zone if src_zone_result else "Unknown",
                    "dst_zone": dst_zone_result.zone,
                    "src_subnet": src_subnet,
                    "dst_subnet": dst_subnet,
                    "src_vrf": src_vrf,
                    "dst_vrf": dst_vrf,
                    "ingress_interface": fw_info["ingress_interface"],
                    "ingress_zone": fw_info["ingress_zone"],
                    "path": fw_info["path"],
                    "dst_matched_prefix": dst_zone_result.matched_prefix,
                    "src_matched_prefix": src_zone_result.matched_prefix if src_zone_result else ""
                }
                results.append(result)

        return results

    def detect_asymmetric_routing(self, src_subnet: str, dst_subnet: str,
                                  src_vrf: str = "global", dst_vrf: str = "global") -> list:
        """
        检测非对称路由：比较 A->B 和 B->A 的路径是否一致

        Args:
            src_subnet: 源网段
            dst_subnet: 目的网段
            src_vrf: 源 VRF
            dst_vrf: 目的 VRF

        Returns:
            list: 非对称路由警告列表
        """
        forward_path = self.find_path_subnets(src_subnet, dst_subnet, src_vrf, dst_vrf)
        reverse_path = self.find_path_subnets(dst_subnet, src_subnet, dst_vrf, src_vrf)

        warnings = []

        # 提取防火墙列表进行比较
        forward_fws = set([p["firewall"] for p in forward_path if p["firewall"] != "Unknown"])
        reverse_fws = set([p["firewall"] for p in reverse_path if p["firewall"] != "Unknown"])

        if forward_fws != reverse_fws:
            warnings.append({
                "reason": "路径防火墙不一致",
                "forward_firewalls": list(forward_fws),
                "reverse_firewalls": list(reverse_fws),
                "risk_level": "high"
            })

        return warnings

    def get_topology_summary(self) -> dict:
        """
        获取拓扑摘要信息

        Returns:
            dict: 拓扑摘要
        """
        fw_count = len(self._firewalls)
        route_count = len(self.topology_map)
        interface_count = len(self.global_fw_interfaces)

        summary = {
            "total_firewalls": fw_count,
            "total_core_routes": len(self.core_routes),
            "topology_mapping_count": route_count,
            "total_interfaces": interface_count,
            "registered_fws": list(self._firewalls.keys())
        }

        return summary


# ================= 测试代码 =================

if __name__ == "__main__":
    # 重新导入 FireWallDevice（避免循环导入）
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from firewall_device import FirewallDevice

    print("\n=== 拓扑构建器演示 ===\n")

    # 创建拓扑构建器
    builder = TopologyBuilder()

    # 创建两个防火墙实例
    fw_core = FirewallDevice("FW-Core-01")
    fw_branch = FirewallDevice("FW-Branch-A")

    # 加载防火墙接口
    fw_core.load_interfaces([
        {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Core_Trust", "vrf": "global"},
        {"ip": "10.255.0.1/30", "name": "eth1/2", "zone": "Core_Untrust", "vrf": "global"},
    ])

    fw_branch.load_interfaces([
        {"ip": "10.255.0.6/30", "name": "vlan100", "zone": "Branch_Trust", "vrf": "global"},
    ])

    # 加载防火墙路由
    fw_core.load_routes([
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.1.1", "zone": "Trust", "vrf": "global"},
        {"prefix": "0.0.0.0/0", "next_hop": "10.255.0.3", "zone": "Untrust", "vrf": "global"},
    ])

    fw_branch.load_routes([
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.1.1", "zone": "Trust", "vrf": "global"},
    ])

    # 注册防火墙
    builder.register_firewall("FW-Core-01", fw_core)
    builder.register_firewall("FW-Branch-A", fw_branch)

    # 加载核心交换机路由
    core_routing_data = [
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.0.2", "vrf": "global"},
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.0.6", "vrf": "global"},
        {"prefix": "8.8.8.8/32", "next_hop": "10.0.0.1", "vrf": "global"},  # 未知设备
    ]
    builder.load_core_routes(core_routing_data, core_name="Core-Switch-01")

    # 构建拓扑
    topology = builder.build_topology_mapping()

    # 拓扑摘要
    summary = builder.get_topology_summary()
    print("拓扑摘要:")
    import json
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    # 查询路径
    print("\n=== 路径查询 ===")
    path = builder.find_path_subnets("10.1.0.0/16", "172.16.0.0/16")
    print(f"路径: 10.1.0.0/16 -> 172.16.0.0/16")
    for p in path:
        print(json.dumps(p, indent=2, ensure_ascii=False))

    # 非对称路由检测
    print("\n=== 非对称路由检测 ===")
    warnings = builder.detect_asymmetric_routing("10.1.0.0/16", "172.16.0.0/16")
    if warnings:
        print("发现非对称路由风险！")
        for w in warnings:
            print(json.dumps(w, indent=2, ensure_ascii=False))
    else:
        print("未发现非对称路由")
