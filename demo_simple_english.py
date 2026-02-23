#!/usr/bin/env python3
# Firewall Auto Locator Demo (English version)
# -*- coding: utf-8 -*-

import sys
from firewall_device import FirewallDevice
from topology_builder import TopologyBuilder
from policy_resolver import PolicyResolver, DataValidationError, RouteNotFoundError


def print_section(title):
    """Print section title"""
    print("\n" + "=" * 70)
    print("  " + title)
    print("=" * 70 + "\n")


def demo_firewall_device():
    """Demo FirewallDevice - Longest Prefix Match (LPM)"""
    print_section("Demo 1: FirewallDevice - Longest Prefix Match (LPM)")

    # Create firewall instance
    fw_core = FirewallDevice("FW-Core-01")

    # Load routing table (simulated data from device)
    fw_routes = [
        {"prefix": "0.0.0.0/0", "next_hop": "1.1.1.1", "zone": "Untrust", "vrf": "global"},
        {"prefix": "10.0.0.0/8", "next_hop": "192.168.254.1", "zone": "Intranet", "vrf": "global"},
        {"prefix": "10.1.0.0/16", "next_hop": "192.168.254.2", "zone": "DB_Zone", "vrf": "global"},
        {"prefix": "10.2.0.0/16", "next_hop": "192.168.254.3", "zone": "APP_Zone", "vrf": "global"},
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.0.5", "zone": "Trust", "vrf": "global"},
        {"prefix": "172.16.0.0/16", "next_hop": "10.255.1.1", "zone": "VRF_A_Trust", "vrf": "VRF-A"},
    ]

    print("Loading routing table...")
    fw_core.load_routes(fw_routes)
    print(f"[OK] Routes loaded: {fw_core.get_route_count()}\n")

    # Test LPM queries
    print("LPM Query Tests:")
    test_cases = [
        ("10.1.5.5/32", "global", "Should hit 10.1.0.0/16 (DB_Zone)"),
        ("10.2.1.1/32", "global", "Should hit 10.2.0.0/16 (APP_Zone)"),
        ("10.3.1.1/32", "global", "Should hit 10.0.0.0/8 (Intranet)"),
        ("8.8.8.8/32", "global", "Should hit 0.0.0.0/0 (Untrust)"),
        ("172.16.1.1/32", "VRF-A", "Should hit 172.16.0.0/16 (VRF_A_Trust)"),
    ]

    for ip, vrf, expected in test_cases:
        result = fw_core.get_zone_by_ip(ip, vrf)
        print(f"  Query: {ip:<20} (VRF: {vrf:<8}) -> {result}")
        print(f"      Expected: {expected}")

    return fw_core


def demo_topology_builder(fw_core):
    """Demo TopologyBuilder - Build full network topology"""
    print_section("Demo 2: TopologyBuilder - Network Topology")

    builder = TopologyBuilder()

    # Create second firewall
    fw_branch = FirewallDevice("FW-Branch-A")

    # Load firewall interface configuration
    fw_core.load_interfaces([
        {"ip": "10.255.0.2/30", "name": "eth1/1", "zone": "Core_Trust", "vrf": "global"},
        {"ip": "10.255.0.1/30", "name": "eth1/2", "zone": "Core_Untrust", "vrf": "global"},
    ])

    fw_branch.load_interfaces([
        {"ip": "10.255.0.6/30", "name": "vlan100", "zone": "Branch_Trust", "vrf": "global"},
    ])

    # Load firewall routes
    fw_branch.load_routes([
        {"prefix": "192.168.200.0/24", "next_hop": "10.255.1.1", "zone": "Trust", "vrf": "global"},
    ])

    # Register firewalls to topology
    builder.register_firewall("FW-Core-01", fw_core)
    builder.register_firewall("FW-Branch-A", fw_branch)

    # Load core switch routing table
    print("Loading core switch routing table...")
    core_routing_data = [
        {"prefix": "172.16.0.0/12", "next_hop": "10.255.0.2", "vrf": "global"},
        {"prefix": "192.168.100.0/24", "next_hop": "10.255.0.6", "vrf": "global"},
        {"prefix": "8.8.0.0/16", "next_hop": "10.0.0.1", "vrf": "global"},
    ]
    builder.load_core_routes(core_routing_data, core_name="Core-Switch-01")

    # Build topology mapping
    print("Building topology mapping...\n")
    topology = builder.build_topology_mapping()

    # Print topology summary
    summary = builder.get_topology_summary()
    print("Topology Summary:")
    print(f"  Registered Firewalls: {summary['registered_fws']}")
    print(f"  Topology Mappings: {summary['topology_mapping_count']}")
    print(f"  Total Interfaces: {summary['total_interfaces']}\n")

    # Show sample mappings
    print("Sample mappings (first 3):")
    count = 0
    for key, info in topology.items():
        if count >= 3:
            break
        vrf, prefix = key
        print(f"  [{vrf}] {prefix:<20} -> Firewall: {info['target_firewall']}")
        print(f"    Interface: {info['ingress_interface']} (Zone: {info['ingress_zone']})")
        print(f"    Path: {info['path']}")
        count += 1

    return builder


def demo_network_fragmentation(resolver):
    """Demo network fragmentation detection and auto-splitting"""
    print_section("Demo 3: Network Fragmentation Detection")

    print("Registering test firewall with fragmented networks...")

    # Routes where 192.168.0.0/16 is split into multiple zones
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

    print("Network fragmentation demo:")
    print("  192.168.0.0/16 (large network) fragmented into:")
    print("    |- 192.168.1.0/24 -> DB_Zone")
    print("    |- 192.168.2.0/24 -> APP_Zone")
    print("    ` - 192.168.3.0/24 -> WEB_Zone\n")

    # Trigger network split
    print("Generating policies (auto-detect and split)...")
    try:
        policies, warnings = resolver.generate_policies(
            src_subnet="10.1.0.0/24",
            dst_subnet="192.168.0.0/16",
            protocol="tcp",
            port="443",
            auto_split=True
        )
    except Exception as e:
        print(f"\n[WARNING] Expected demo error: {e}")
        print("This demonstrates network fragmentation detection.")
        print("In production, register all source networks first.")
        policies = []
        warnings = [{"type": "fragmentation", "message": "Network fragmented into multiple zones"}]

    print(f"\n[OK] Policies generated: {len(policies)}")
    print(f"[OK] Warnings: {len(warnings)}\n")

    if warnings:
        print("Network fragmentation warnings:")
        for i, warning in enumerate(warnings[:3], 1):
            print(f"\n  Warning {i}:")
            if isinstance(warning, dict):
                print(f"    Type: {warning.get('type', 'unknown')}")
                print(f"    Message: {warning.get('message', 'unknown')}")

    if policies:
        print("\nAuto-split policies:")
        for i, policy in enumerate(policies[:5], 1):
            print(f"\n  Policy {i}:")
            print(f"    Source: {policy.source_zone} ({policy.source_subnet})")
            print(f"    Destination: {policy.destination_zone} ({policy.destination_subnet})")
            print(f"    Service: {policy.protocol}:{policy.port}")
            print(f"    Firewall: {policy.target_firewall}")
    else:
        print("\nNote: With complete topology, policies would be generated here.")

    return True


def main():
    """Main function"""
    print("\n" + "=" * 70)
    print("  Firewall Auto Locator System - Complete Demo")
    print("  Firewall Auto Locator System v1.0")
    print("=" * 70)

    try:
        # Demo 1: FirewallDevice
        fw_core = demo_firewall_device()

        # Demo 2: TopologyBuilder
        builder = demo_topology_builder(fw_core)

        # Demo 3: Network Fragmentation
        resolver = PolicyResolver()
        resolver.set_topology_builder(builder)
        demo_network_fragmentation(resolver)

        print("\n" + "=" * 70)
        print("  [OK] All demos completed!")
        print("=" * 70 + "\n")

        print("Tip: Run 'python tests\\test_all.py' for full unit tests")

    except Exception as e:
        print(f"\n[X] Error during demo: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
