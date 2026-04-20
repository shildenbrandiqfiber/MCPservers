"""Calix SMx MCP Server - provides tools for managing OLTs, ONTs, and services."""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager

from fastmcp import FastMCP, Context

from smx_client import (
    SmxClient,
    build_ont_payload,
    clean_service_payload,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan: create and tear down the SmxClient with the server
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(server: FastMCP):
    host = os.environ.get("SMX_HOST", "")
    port = int(os.environ.get("SMX_PORT", "18443"))
    username = os.environ.get("SMX_USERNAME", "")
    password = os.environ.get("SMX_PASSWORD", "")
    verify_ssl = os.environ.get("SMX_VERIFY_SSL", "false").lower() == "true"

    if not host or not username or not password:
        raise RuntimeError(
            "SMX_HOST, SMX_USERNAME, and SMX_PASSWORD environment variables are required"
        )

    client = SmxClient(host, port, username, password, verify_ssl)
    try:
        yield {"smx": client}
    finally:
        await client.close()


mcp = FastMCP(
    "Calix SMx",
    instructions="MCP server for the Calix SMx network management API. "
                 "Provides tools to query and manage OLT devices, ONTs, "
                 "services, and system configuration.",
    lifespan=lifespan,
)


def _get_client(ctx: Context) -> SmxClient:
    return ctx.lifespan_context["smx"]


# ============================= READ-ONLY TOOLS =============================

@mcp.tool()
async def search_devices(
    ctx: Context,
    name_filter: str | None = None,
) -> str:
    """Search for OLT/network devices managed by SMx.

    Args:
        name_filter: Optional wildcard filter for device name (e.g. "E9*").
                     Omit to list all devices.

    Returns a list of devices with name, type, model, IP, software version, etc.
    """
    client = _get_client(ctx)
    devices = await client.search_devices(name_filter)
    return json.dumps(devices, indent=2)


@mcp.tool()
async def get_onts(
    ctx: Context,
    device_name: str,
    limit: int = 1000,
    include_ips: bool = False,
) -> str:
    """List all ONTs provisioned on a specific OLT device.

    Args:
        device_name: The OLT device name (e.g. "E9_15").
        limit: Maximum number of ONTs to return (default 1000).
        include_ips: If true, also fetch DHCP lease data and include IP addresses.

    Returns ONT details: ont-id, serial-number, ont-profile-id, subscriber-id, etc.
    """
    client = _get_client(ctx)
    onts = await client.get_onts(device_name, limit)

    if include_ips:
        try:
            l3hosts = await client.get_l3hosts(device_name)
            ip_lookup: dict[str, list[str]] = {}
            for host in l3hosts:
                interface = host.get("interface", "")
                ont_id = interface.split("/")[0] if interface else ""
                ip_addr = host.get("ip", "")
                if ont_id and ip_addr:
                    ip_lookup.setdefault(ont_id, []).append(ip_addr)
            for ont in onts:
                oid = str(ont.get("ont-id", ""))
                if oid in ip_lookup:
                    ont["_ip_addresses"] = ip_lookup[oid]
        except Exception:
            pass

    return json.dumps(onts, indent=2)


@mcp.tool()
async def get_ont_config(
    ctx: Context,
    ont_id: str,
    device_name: str | None = None,
) -> str:
    """Get the full configuration for a specific ONT.

    If device_name is provided, looks up the ONT as a local ONT on that device.
    If device_name is omitted, looks up the ONT as a global ONT.

    Args:
        ont_id: The ONT identifier.
        device_name: The OLT device name for local ONTs. Omit for global ONTs.
    """
    client = _get_client(ctx)
    if device_name:
        config = await client.get_local_ont_config(device_name, ont_id)
    else:
        config = await client.get_global_ont_config(ont_id)

    if not config:
        return json.dumps({"error": f"ONT {ont_id} not found"})
    return json.dumps(config, indent=2)


@mcp.tool()
async def get_services(
    ctx: Context,
    device_name: str,
    ont_id: str,
) -> str:
    """Get all services provisioned on an ONT.

    Args:
        device_name: The device name (e.g. "E9_15" or "virtualOLT" for global ONTs).
        ont_id: The ONT identifier.

    Returns service details: service-name, ont-port-id, policy-map, serviceType, etc.
    """
    client = _get_client(ctx)
    services = await client.get_services(device_name, ont_id)
    return json.dumps(services, indent=2)


@mcp.tool()
async def get_l3hosts(
    ctx: Context,
    device_name: str,
    limit: int = 1000,
) -> str:
    """Get DHCP lease / L3 host entries for a device.

    Useful for finding IP addresses assigned to ONTs.

    Args:
        device_name: The OLT device name.
        limit: Maximum entries to return (default 1000).
    """
    client = _get_client(ctx)
    hosts = await client.get_l3hosts(device_name, limit)
    return json.dumps(hosts, indent=2)


@mcp.tool()
async def get_throttle_info(ctx: Context) -> str:
    """Get the current API rate limit configuration and hardware default.

    Returns both the current config and the hardware profile default.
    """
    client = _get_client(ctx)
    config = await client.get_throttle_config()
    default = await client.get_throttle_default()
    return json.dumps({"current_config": config, "hardware_default": default}, indent=2)


# ============================ WRITE TOOLS ==================================

@mcp.tool()
async def reboot_ont(
    ctx: Context,
    device_name: str,
    ont_id: str,
) -> str:
    """Reboot (reset) an ONT.

    Args:
        device_name: Device the ONT is on (e.g. "E9_15" or "virtualOLT").
        ont_id: The ONT identifier.
    """
    client = _get_client(ctx)
    result = await client.reboot_ont(device_name, ont_id)
    return json.dumps({"status": "reboot initiated", "device": device_name,
                        "ont_id": ont_id, "response": result})


@mcp.tool()
async def create_service(
    ctx: Context,
    device_name: str,
    ont_id: str,
    service_name: str,
    ont_port_id: str = "g1",
    policy_map: str | None = None,
    subscriber_id: str | None = None,
    admin_state: str = "enabled",
) -> str:
    """Create a new service on an ONT.

    Args:
        device_name: Device name (e.g. "E9_15" or "virtualOLT").
        ont_id: The ONT identifier.
        service_name: Service template/name (e.g. "INTERNET_DHCP_PUBLIC").
        ont_port_id: ONT port (default "g1"). Common values: g1, x1, gp4.
        policy_map: Optional policy map / speed profile (e.g. "INT_1G").
        subscriber_id: Optional subscriber identifier.
        admin_state: Admin state (default "enabled").
    """
    client = _get_client(ctx)
    payload = {
        "device-name": device_name,
        "ont-id": ont_id,
        "service-name": service_name,
        "ont-port-id": ont_port_id,
        "admin-state": admin_state,
    }
    if policy_map:
        payload["policy-map"] = policy_map
    if subscriber_id:
        payload["subscriber-id"] = subscriber_id

    result = await client.create_service(payload)
    return json.dumps({"status": "service created", "payload": payload, "response": result})


@mcp.tool()
async def delete_service(
    ctx: Context,
    device_name: str,
    ont_id: str,
    ont_port_id: str,
    service_name: str,
) -> str:
    """Delete a service from an ONT.

    Args:
        device_name: Device name the ONT is on.
        ont_id: The ONT identifier.
        ont_port_id: The ONT port (e.g. "g1").
        service_name: The service name to delete.
    """
    client = _get_client(ctx)
    result = await client.delete_service(device_name, ont_id, ont_port_id, service_name)
    return json.dumps({"status": "service deleted", "device": device_name,
                        "ont_id": ont_id, "service_name": service_name,
                        "response": result})


@mcp.tool()
async def delete_ont(
    ctx: Context,
    ont_id: str,
    device_name: str | None = None,
    is_global: bool = False,
) -> str:
    """Delete an ONT.

    Args:
        ont_id: The ONT identifier.
        device_name: Device name for local ONTs. Ignored for global ONTs.
        is_global: If true, deletes from virtualOLT (global). Otherwise local.
    """
    client = _get_client(ctx)
    if is_global:
        result = await client.delete_global_ont(ont_id)
        return json.dumps({"status": "global ONT deleted", "ont_id": ont_id,
                            "response": result})
    if not device_name:
        return json.dumps({"error": "device_name is required for local ONT deletion"})
    result = await client.delete_local_ont(device_name, ont_id)
    return json.dumps({"status": "local ONT deleted", "device": device_name,
                        "ont_id": ont_id, "response": result})


@mcp.tool()
async def create_ont(
    ctx: Context,
    device_name: str,
    ont_id: str,
    is_global: bool = False,
    serial_number: str | None = None,
    ont_profile_id: str | None = None,
    subscriber_id: str | None = None,
    description: str | None = None,
) -> str:
    """Create a new ONT on a device.

    Args:
        device_name: Target device (e.g. "E9_15" or "virtualOLT" for global).
        ont_id: The ONT identifier to assign.
        is_global: Whether this is a global ONT.
        serial_number: ONT serial number.
        ont_profile_id: Hardware profile (e.g. "803G", "844G", "GP1101X").
        subscriber_id: Customer/subscriber identifier.
        description: Optional description.
    """
    client = _get_client(ctx)
    payload: dict = {
        "ont-id": ont_id,
        "device-name": device_name,
        "isGlobalOnt": is_global,
    }
    if serial_number:
        payload["serial-number"] = serial_number
    if ont_profile_id:
        payload["ont-profile-id"] = ont_profile_id
    if subscriber_id:
        payload["subscriber-id"] = subscriber_id
    if description:
        payload["description"] = description

    target = "virtualOLT" if is_global else device_name
    result = await client.create_ont(target, payload)
    return json.dumps({"status": "ONT created", "payload": payload, "response": result})


@mcp.tool()
async def update_throttle(
    ctx: Context,
    limit: str,
) -> str:
    """Update the SMx API rate limit.

    Args:
        limit: Rate limit string, e.g. "300/min".
    """
    client = _get_client(ctx)
    result = await client.update_throttle_config(limit)
    return json.dumps({"status": "throttle updated", "limit": limit, "response": result})


# ======================== WORKFLOW TOOLS ====================================

@mcp.tool()
async def convert_ont_to_global(
    ctx: Context,
    device_name: str,
    ont_id: str,
    service_template: str | None = None,
    dry_run: bool = False,
) -> str:
    """Convert a locally-provisioned ONT to global provisioning (virtualOLT).

    This is a multi-step workflow that:
    1. Captures existing services and ONT config
    2. Deletes services from the local device
    3. Deletes the local ONT
    4. Creates the ONT as global on virtualOLT
    5. Recreates services on virtualOLT
    6. Reboots the ONT

    Args:
        device_name: Source OLT device name (e.g. "E9_15").
        ont_id: The ONT identifier on the device.
        service_template: Optional service template to apply (overrides existing service names).
        dry_run: If true, only shows what would happen without making changes.
    """
    client = _get_client(ctx)
    log = []

    # Step 1: Capture current state
    services = await client.get_services(device_name, ont_id)
    log.append(f"Found {len(services)} service(s) on {device_name}")

    ont_config = await client.get_local_ont_config(device_name, ont_id)
    if not ont_config:
        return json.dumps({"error": f"Could not retrieve ONT {ont_id} config from {device_name}"})
    log.append(f"Retrieved ONT config: profile={ont_config.get('ont-profile-id')}, "
               f"serial={ont_config.get('serial-number')}")

    plan = {
        "action": "convert_to_global",
        "source_device": device_name,
        "ont_id": ont_id,
        "services_count": len(services),
        "ont_profile": ont_config.get("ont-profile-id"),
        "serial_number": ont_config.get("serial-number"),
        "service_template": service_template,
    }

    if dry_run:
        return json.dumps({"dry_run": True, "plan": plan, "log": log,
                            "services": services, "ont_config": ont_config}, indent=2)

    completed = []

    # Step 2: Delete services
    for svc in services:
        svc_name = svc.get("service-name", svc.get("name", "unknown"))
        port = svc.get("ont-port-id", "")
        try:
            await client.delete_service(device_name, ont_id, port, svc_name)
            completed.append(f"Deleted service '{svc_name}'")
        except Exception as e:
            return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 3: Delete local ONT
    try:
        await client.delete_local_ont(device_name, ont_id)
        completed.append(f"Deleted local ONT {ont_id} from {device_name}")
    except Exception as e:
        return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 4: Create global ONT
    ont_payload = build_ont_payload(ont_config, "virtualOLT", is_global=True)
    try:
        await client.create_ont("virtualOLT", ont_payload)
        completed.append(f"Created global ONT {ont_id} on virtualOLT")
    except Exception as e:
        return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan,
                            "ont_payload": ont_payload})

    # Step 5: Recreate services
    ont_profile = ont_config.get("ont-profile-id")
    if services:
        for svc in services:
            svc_name = svc.get("service-name", svc.get("name", "unknown"))
            svc_payload = clean_service_payload(
                svc, "virtualOLT", ont_id,
                ont_profile=ont_profile, service_template=service_template,
            )
            try:
                await client.create_service(svc_payload)
                completed.append(f"Created service '{svc_name}' on virtualOLT")
            except Exception as e:
                return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})
    elif service_template:
        svc_payload = clean_service_payload(
            {}, "virtualOLT", ont_id,
            ont_profile=ont_profile, service_template=service_template,
        )
        try:
            await client.create_service(svc_payload)
            completed.append(f"Created service '{service_template}' on virtualOLT")
        except Exception as e:
            return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 6: Verify
    new_services = await client.get_services("virtualOLT", ont_id)
    completed.append(f"Verified {len(new_services)} service(s) on virtualOLT")

    # Step 7: Reboot
    try:
        await client.reboot_ont("virtualOLT", ont_id)
        completed.append("Rebooted ONT")
    except Exception:
        completed.append("WARNING: Reboot failed")

    return json.dumps({
        "status": "success",
        "plan": plan,
        "completed_steps": completed,
        "verification": {"services_on_virtualOLT": len(new_services)},
    }, indent=2)


@mcp.tool()
async def convert_ont_to_local(
    ctx: Context,
    ont_id: str,
    target_device: str,
    service_template: str = "INTERNET_DHCP_PUBLIC",
    policy_map: str | None = None,
    vlan_id: str | None = None,
    ont_port_id: str | None = None,
    dry_run: bool = False,
) -> str:
    """Convert a globally-provisioned ONT to local provisioning on a specific device.

    This is a multi-step workflow that:
    1. Captures existing services from virtualOLT and target device
    2. Deletes all services
    3. Deletes the global ONT from virtualOLT
    4. Creates the ONT locally on the target device
    5. Recreates services on the target device
    6. Reboots the ONT

    Args:
        ont_id: The global ONT identifier.
        target_device: Target OLT device name (e.g. "E9_15").
        service_template: Service template to apply (default "INTERNET_DHCP_PUBLIC").
        policy_map: Optional policy map override (e.g. "INT_1G").
        vlan_id: Optional VLAN ID override.
        ont_port_id: Optional ONT port override (e.g. "g1", "x1").
        dry_run: If true, only shows what would happen without making changes.
    """
    client = _get_client(ctx)

    # Step 1: Capture current state
    volt_services = await client.get_services("virtualOLT", ont_id)
    device_services = await client.get_services(target_device, ont_id)
    all_services = volt_services + device_services

    ont_config = await client.get_global_ont_config(ont_id)
    if not ont_config:
        return json.dumps({"error": f"Could not retrieve global ONT {ont_id} config"})

    plan = {
        "action": "convert_to_local",
        "ont_id": ont_id,
        "target_device": target_device,
        "virtualOLT_services": len(volt_services),
        "device_services": len(device_services),
        "ont_profile": ont_config.get("ont-profile-id"),
        "serial_number": ont_config.get("serial-number"),
        "service_template": service_template,
    }

    if dry_run:
        return json.dumps({"dry_run": True, "plan": plan,
                            "services": all_services, "ont_config": ont_config}, indent=2)

    completed = []

    # Step 2: Delete services from virtualOLT
    for svc in volt_services:
        svc_name = svc.get("service-name", svc.get("name", "unknown"))
        port = svc.get("ont-port-id", "")
        try:
            await client.delete_service("virtualOLT", ont_id, port, svc_name)
            completed.append(f"Deleted service '{svc_name}' from virtualOLT")
        except Exception as e:
            return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 2b: Delete services from target device
    for svc in device_services:
        svc_name = svc.get("service-name", svc.get("name", "unknown"))
        port = svc.get("ont-port-id", "")
        try:
            await client.delete_service(target_device, ont_id, port, svc_name)
            completed.append(f"Deleted service '{svc_name}' from {target_device}")
        except Exception as e:
            return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 3: Delete global ONT
    try:
        await client.delete_global_ont(ont_id)
        completed.append(f"Deleted global ONT {ont_id}")
    except Exception as e:
        return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 4: Create local ONT
    ont_payload = build_ont_payload(ont_config, target_device, is_global=False)
    try:
        await client.create_ont(target_device, ont_payload)
        completed.append(f"Created local ONT {ont_id} on {target_device}")
    except Exception as e:
        return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 5: Recreate services (deduplicated)
    seen: set[tuple[str, str]] = set()
    unique_services = []
    for svc in all_services:
        key = (svc.get("service-name", svc.get("name", "")), svc.get("ont-port-id", ""))
        if key not in seen:
            seen.add(key)
            unique_services.append(svc)

    local_overrides: dict = {}
    if policy_map:
        local_overrides["policy-map"] = policy_map
    if vlan_id:
        local_overrides["vlan-id"] = vlan_id
    if ont_port_id:
        local_overrides["ont-port-id"] = ont_port_id

    ont_profile = ont_config.get("ont-profile-id")
    if unique_services:
        for svc in unique_services:
            svc_name = svc.get("service-name", svc.get("name", "unknown"))
            svc_payload = clean_service_payload(
                svc, target_device, ont_id,
                ont_profile=ont_profile, service_template=service_template,
            )
            svc_payload.update(local_overrides)
            try:
                await client.create_service(svc_payload)
                completed.append(f"Created service '{svc_name}' on {target_device}")
            except Exception as e:
                return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})
    elif service_template:
        svc_payload = clean_service_payload(
            {}, target_device, ont_id,
            ont_profile=ont_profile, service_template=service_template,
        )
        svc_payload.update(local_overrides)
        try:
            await client.create_service(svc_payload)
            completed.append(f"Created service '{service_template}' on {target_device}")
        except Exception as e:
            return json.dumps({"error": str(e), "completed_steps": completed, "plan": plan})

    # Step 6: Verify
    new_services = await client.get_services(target_device, ont_id)
    completed.append(f"Verified {len(new_services)} service(s) on {target_device}")

    # Step 7: Reboot
    try:
        await client.reboot_ont(target_device, ont_id)
        completed.append("Rebooted ONT")
    except Exception:
        completed.append("WARNING: Reboot failed")

    return json.dumps({
        "status": "success",
        "plan": plan,
        "completed_steps": completed,
        "verification": {"services_on_device": len(new_services)},
    }, indent=2)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
