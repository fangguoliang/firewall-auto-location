"""
单台防火墙的 Zone -> IP 段精确映射（局部归属）
负责维护路由与 Zone 的映射，并提供高速 LPM 查询
"""

import ipaddress
import logging
from typing import Dict, List, Optional, Tuple
from core_models import RouteEntry, ZoneMatch, RouteType, DataValidationError

# 配置产品级日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s')
logger = logging.getLogger(__name__)


class FirewallDevice:
    """
    单台防火墙实例模型，负责维护路由与 Zone 的映射，并提供 LPM 查询。

    特性：
    - 支持最长前缀匹配（LPM）
    - 支持多 VRF/vSys
    - 自动路由表索引优化
    - 完整的错误处理和日志
    """

    def __init__(self, hostname: str):
        """
        初始化防火墙实例

        Args:
            hostname: 防火墙主机名
        """
        self.hostname = hostname
        # 存储格式: {(vrf, network): RouteEntry}
        self._route_lookup: Dict[Tuple[str, ipaddress._BaseNetwork], RouteEntry] = {}

        # 按 VRF 分组的路由表，已按前缀长度降序排序（LPM 性能优化）
        self._routing_tables: Dict[str, List[Tuple[ipaddress._BaseNetwork, RouteEntry]]] = {}

        # 接口信息: {(vrf, ip): InterfaceInfo}
        self._interfaces: Dict[Tuple[str, str], any] = {}

        logger.info(f"防火墙实例初始化完成: [{self.hostname}]")

    def load_routes(self, route_list: List[dict]) -> bool:
        """
        加载标准化后的路由表并构建高速查询结构

        Args:
            route_list: 路由列表，格式: [{"prefix": "10.1.0.0/16", "next_hop": "192.168.1.1", "zone": "Trust", "vrf": "global"}]

        Returns:
            bool: 加载是否成功

        Raises:
            DataValidationError: 数据格式错误时抛出
        """
        try:
            if not route_list:
                logger.warning(f"防火墙 [{self.hostname}] 收到空路由列表")
                return False

            temp_tables: Dict[str, List[Tuple[ipaddress._BaseNetwork, RouteEntry]]] = {}
            count = 0

            for route_data in route_list:
                # 数据验证
                if not isinstance(route_data, dict):
                    raise DataValidationError(f"路由数据必须是字典格式: {route_data}")

                prefix = route_data.get('prefix')
                zone = route_data.get('zone')
                if not prefix or not zone:
                    raise DataValidationError(f"路由数据缺少必填字段 (prefix/zone): {route_data}")

                # 解析 CIDR，strict=False 自动容错
                try:
                    network = ipaddress.ip_network(prefix, strict=False)
                except ValueError as e:
                    raise DataValidationError(f"无效的 CIDR 格式 '{prefix}': {e}")

                vrf = route_data.get('vrf', 'global')
                next_hop = route_data.get('next_hop', '')
                interface = route_data.get('interface', '')

                # 创建路由条目
                route_entry = RouteEntry(
                    prefix=prefix,
                    next_hop=next_hop,
                    zone=zone,
                    interface=interface,
                    vrf=vrf
                )

                # 按前缀长度降序排序（LPM 性能优化核心）
                if vrf not in temp_tables:
                    temp_tables[vrf] = []
                temp_tables[vrf].append((network, route_entry))

                # 构建快速查找索引
                self._route_lookup[(vrf, network)] = route_entry
                count += 1

            # 对每个 VRF 的路由表按前缀长度降序排序
            for vrf, routes in temp_tables.items():
                temp_tables[vrf] = sorted(routes, key=lambda x: x[0].prefixlen, reverse=True)

            self._routing_tables = temp_tables
            logger.info(f"防火墙 [{self.hostname}] 路由表加载完成，共 {count} 条，VRF 数: {len(temp_tables)}")
            return True

        except (ValueError, KeyError) as e:
            logger.error(f"防火墙 [{self.hostname}] 路由数据格式异常: {e}")
            raise DataValidationError(f"路由数据解析失败: {e}")

    def load_interfaces(self, interface_list: List[dict]) -> bool:
        """
        加载接口配置

        Args:
            interface_list: 接口列表，格式: [{"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Trust", "vrf": "global"}]

        Returns:
            bool: 加载是否成功
        """
        try:
            count = 0
            for intf_data in interface_list:
                ip_str = intf_data.get('ip')
                if not ip_str:
                    continue

                # 提取纯 IP（去除掩码）
                clean_ip = ip_str.split('/')[0] if '/' in ip_str else ip_str

                interface_info = {
                    'ip': ip_str,
                    'clean_ip': clean_ip,
                    'name': intf_data.get('name', ''),
                    'zone': intf_data.get('zone', ''),
                    'vrf': intf_data.get('vrf', 'global')
                }

                vrf = interface_info['vrf']
                self._interfaces[(vrf, clean_ip)] = interface_info
                count += 1

            logger.info(f"防火墙 [{self.hostname}] 接口配置加载完成，共 {count} 个接口")
            return True

        except Exception as e:
            logger.error(f"防火墙 [{self.hostname}] 接口数据加载异常: {e}")
            return False

    def get_zone_by_ip(self, target_ip: str, vrf: str = "global") -> Optional[ZoneMatch]:
        """
        通过最长前缀匹配（LPM）查找目标 IP 或网段所在的 Zone

        Args:
            target_ip: 目标 IP 或网段（CIDR）
            vrf: VRF 名称（默认: global）

        Returns:
            ZoneMatch: Zone 匹配结果，未找到返回 None
        """
        try:
            target = ipaddress.ip_network(target_ip, strict=False)
        except ValueError as e:
            logger.error(f"IP 格式无效 [{target_ip}]: {e}")
            return None

        # 获取该 VRF 的路由表
        if vrf not in self._routing_tables:
            logger.warning(f"VRF [{vrf}] 在防火墙 [{self.hostname}] 中不存在")
            return None

        # LPM 查找：遍历已排序的路由表，第一个匹配的就是最长前缀
        for net, route in self._routing_tables[vrf]:
            if target.subnet_of(net):
                return ZoneMatch(
                    network=str(target),
                    zone=route.zone,
                    match_type=RouteType.SPECIFIC if net.prefixlen >= 16 else RouteType.LPM,
                    matched_prefix=str(net),
                    next_hop=route.next_hop
                )

        logger.warning(f"防火墙 [{self.hostname}] (VRF: {vrf}) 未找到 [{target_ip}] 的路由匹配项")
        return None

    def get_interface_by_ip(self, ip: str, vrf: str = "global") -> Optional[dict]:
        """
        根据接口 IP 获取接口信息

        Args:
            ip: 接口 IP
            vrf: VRF 名称

        Returns:
            dict: 接口信息，未找到返回 None
        """
        return self._interfaces.get((vrf, ip))

    def get_all_interfaces(self, vrf: str = "global") -> List[dict]:
        """
        获取所有接口信息

        Args:
            vrf: VRF 名称

        Returns:
            list: 接口信息列表
        """
        return [intf for (v, ip), intf in self._interfaces.items() if v == vrf]

    def get_routes_in_subnet(self, subnet: str, vrf: str = "global") -> List[RouteEntry]:
        """
        查找某个大网段内部的所有明细路由（用于网段碎裂检测）

        Args:
            subnet: 大网段（CIDR）
            vrf: VRF 名称

        Returns:
            list: 所有明细路由条目
        """
        try:
            target_net = ipaddress.ip_network(subnet, strict=False)
            if vrf not in self._routing_tables:
                return []

            # 查找所有是 target_net 子集的路由
            subnets = []
            for net, route in self._routing_tables[vrf]:
                if net.subnet_of(target_net):
                    subnets.append(route)

            return subnets

        except ValueError as e:
            logger.error(f"无效的网段格式 [{subnet}]: {e}")
            return []

    def get_route_count(self, vrf: str = "global") -> int:
        """
        获取路由表条目数量

        Args:
            vrf: VRF 名称

        Returns:
            int: 路由条目数量
        """
        return len(self._routing_tables.get(vrf, []))

    def reload_routes(self, route_list: List[dict]) -> bool:
        """
        重新加载路由表（用于热更新）

        Args:
            route_list: 新的路由列表

        Returns:
            bool: 重载是否成功
        """
        logger.info(f"防火墙 [{self.hostname}] 开始重载路由表...")
        self._routing_tables.clear()
        self._route_lookup.clear()
        return self.load_routes(route_list)


# ================= 测试代码 =================

if __name__ == "__main__":
    # 创建防火墙实例
    fw_core = FirewallDevice("FW-Core-01")

    # 模拟路由数据
    routes = [
        {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        {"prefix": "10.0.0.0/8", "next_hop": "192.168.254.1", "zone": "Intranet", "vrf": "global"},
        {"prefix": "10.1.0.0/16", "next_hop": "192.168.254.2", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "192.168.1.0/24", "next_hop": "10.255.0.1", "zone": "Trust", "vrf": "global"},
        # 多 VRF 示例
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.1.1", "zone": "VRFA_Trust", "vrf": "VRF-A"},
    ]

    # 加载路由表
    fw_core.load_routes(routes)

    # 测试 LPM 逻辑
    print("\n=== LPM 测试 ===")
    test_cases = [
        ("10.1.5.5/32", "global", "命中 10.1.0.0/16 (DB_Zone)"),
        ("10.2.1.1/32", "global", "命中 10.0.0.0/8 (Intranet)"),
        ("8.8.8.8/32", "global", "命中 0.0.0.0/0 (Untrust)"),
        ("192.168.1.100/32", "global", "命中 192.168.1.0/24 (Trust)"),
        ("172.16.1.1/32", "VRF-A", "命中 172.16.0.0/16 (VRFA_Trust)"),
    ]

    for ip, vrf, expected in test_cases:
        result = fw_core.get_zone_by_ip(ip, vrf)
        print(f"查询: {ip:<20} (VRF: {vrf:<8}) => {result}")
        print(f"      预期: {expected}")

    # 测试网段碎裂检测
    print("\n=== 网段碎裂检测 ===")
    subnet = "10.0.0.0/8"
    subnets = fw_core.get_routes_in_subnet(subnet)
    print(f"大网段 {subnet} 内部的明细路由:")
    for route in subnets:
        print(f"  - {route.prefix} -> {route.zone}")

    print(f"\n路由表统计: {fw_core.get_route_count()} 条")
