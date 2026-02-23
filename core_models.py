"""
核心数据模型
定义系统中使用的所有数据结构
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum


class RouteType(Enum):
    """路由类型枚举"""
    DEFAULT = "default"
    SPECIFIC = "specific"
    LPM = "lpm"
    NO_ROUTE = "no_route"


@dataclass
class RouteEntry:
    """路由条目"""
    prefix: str
    next_hop: str
    zone: str
    interface: str = ""
    vrf: str = "global"
    prefix_len: int = 0

    def __post_init__(self):
        """自动计算前缀长度"""
        import ipaddress
        try:
            network = ipaddress.ip_network(self.prefix, strict=False)
            self.prefix_len = network.prefixlen
        except ValueError as e:
            raise ValueError(f"Invalid CIDR {self.prefix}: {e}")


@dataclass
class InterfaceInfo:
    """接口信息"""
    ip: str
    name: str
    zone: str
    vrf: str = "global"
    is_ingress: bool = True


@dataclass
class ZoneMatch:
    """Zone 匹配结果"""
    network: str
    zone: str
    match_type: RouteType
    matched_prefix: str
    next_hop: str = ""


@dataclass
class FirewallInfo:
    """防火墙信息"""
    hostname: str
    interfaces: dict  # {ip: InterfaceInfo}
    routing_table: list  # [RouteEntry]


@dataclass
class PolicyRule:
    """策略规则"""
    source_subnet: str
    destination_subnet: str
    source_zone: str
    destination_zone: str
    protocol: str
    port: str
    target_firewall: str
    ingress_interface: str
    risk_level: str = "normal"  # normal, high, critical


@dataclass
class AsymmetricRouteWarning:
    """非对称路由警告"""
    forward_path: list
    reverse_path: list
    reason: str


class DataValidationError(Exception):
    """数据验证错误"""
    pass


class RouteNotFoundError(Exception):
    """路由未找到错误"""
    pass
