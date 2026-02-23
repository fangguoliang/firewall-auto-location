#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP地址工具模块
提供高效的 IP 地址处理和最长前缀匹配功能
"""

import ipaddress
from typing import Optional, List, Tuple
import bisect

# 使用 Python 标准库的 ipaddress 模块
# 对于大型网络（>10,000 路由），建议使用 pytricia

class IPTrie:
    """
    IP 前缀树实现，用于高效的最长前缀匹配（LPM）
    使用 Python 标准库的 ipaddress 模块实现
    
    时间复杂度：
    - 插入：O(n) 实际中接近 O(log n)
    - 查找：O(n) 对于已排序列表使用 bisect 可达到 O(log n)
    """
    
    def __init__(self):
        """初始化 IP 前缀树"""
        # 存储：(network_obj, value)
        self._entries: List[Tuple[ipaddress._BaseNetwork, any]] = []
    
    def insert(self, prefix: str, value: any) -> None:
        """
        插入一个前缀
        
        Args:
            prefix: CIDR 格式的网络地址
            value: 关联的值（如 RouteEntry）
        """
        network = ipaddress.ip_network(prefix, strict=False)
        self._entries.append((network, value))
        
        # 按前缀长度降序排序（LPM 核心）
        self._entries.sort(key=lambda x: x[0].prefixlen, reverse=True)
    
    def lookup(self, target: str) -> Optional[any]:
        """
        查找目标 IP 的最长前缀匹配
        
        Args:
            target: 目标 IP 地址（CIDR 或单 IP）
            
        Returns:
            匹配的值，未找到返回 None
        """
        try:
            target_net = ipaddress.ip_network(target, strict=False)
        except ValueError:
            return None
        
        # 遍历已排序的条目（按前缀长度降序）
        # 第一个匹配的就是最长前缀
        for network, value in self._entries:
            if target_net.subnet_of(network):
                return value
        
        return None
    
    def clear(self) -> None:
        """清空所有条目"""
        self._entries.clear()
    
    def size(self) -> int:
        """返回条目数量"""
        return len(self._entries)
    
    def get_all_matching(self, target: str) -> List[any]:
        """
        查找所有匹配的前缀（包括不精确匹配）
        
        Args:
            target: 目标 IP 地址
            
        Returns:
            所有匹配的值列表（按前缀长度降序）
        """
        results = []
        try:
            target_net = ipaddress.ip_network(target, strict=False)
        except ValueError:
            return results
        
        for network, value in self._entries:
            if target_net.subnet_of(network):
                results.append(value)
        
        return results


def is_subnet_of(subnet: str, parent: str) -> bool:
    """
    检查 subent 是否为 parent 的子网
    
    Args:
        subnet: 子网 CIDR
        parent: 父网 CIDR
        
    Returns:
        bool: 是子网返回 True
    """
    try:
        sub_net = ipaddress.ip_network(subnet, strict=False)
        parent_net = ipaddress.ip_network(parent, strict=False)
        return sub_net.subnet_of(parent_net)
    except (ValueError, TypeError):
        return False


def get_prefix_length(cidr: str) -> int:
    """
    获取 CIDR 的前缀长度
    
    Args:
        cidr: CIDR 地址
    
    Returns:
        int: 前缀长度（如 24），无效 CIDR 返回 0
    """
    try:
        network = ipaddress.ip_network(cidr, strict=False)
        return network.prefixlen
    except (ValueError, TypeError):
        return 0


def normalize_cidr(cidr: str) -> str:
    """
    规范化 CIDR 地址
    
    Args:
        cidr: 可能不规范的网络地址
        
    Returns:
        规范化的 CIDR 字符串
    """
    try:
        network = ipaddress.ip_network(cidr, strict=False)
        return str(network)
    except (ValueError, TypeError):
        return cidr


def parse_ip_range(start_ip: str, end_ip: str) -> List[str]:
    """
    解析 IP 范围并返回所有 IP 地址
    
    Args:
        start_ip: 起始 IP
        end_ip: 结束 IP
        
    Returns:
        IP 地址列表
    """
    try:
        start = ipaddress.IPv4Address(start_ip)
        end = ipaddress.IPv4Address(end_ip)
        
        if start > end:
            return []
        
        total = int(end) - int(start) + 1
        if total > 100000:  # 限制最大数量
            return []
        
        return [str(ipaddress.IPv4Address(i)) for i in range(int(start), int(end) + 1)]
    
    except (ValueError, TypeError):
        return []
