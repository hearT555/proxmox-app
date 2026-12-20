"""Reject recovery unless the saved state and plan match the expected partial apply."""

import json
import subprocess
import sys


NETBOX = {
    "netbox_available_ip_address.vm_ip",
    "netbox_interface.vm_eth0",
    "netbox_virtual_machine.vm",
}
PROXMOX = "proxmox_virtual_environment_vm.portal_vm"


def stop(message: str) -> None:
    sys.exit("Recovery stopped: " + message)


def terraform_output(*args: str) -> str:
    result = subprocess.run(["terraform", *args], capture_output=True, text=True)
    if result.returncode:
        stop("Terraform could not read the recovery state or plan.")
    return result.stdout


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"state", "plan"}:
        stop("expected state or plan mode.")
    if sys.argv[1] == "state":
        addresses = set(terraform_output("state", "list").splitlines())
        if addresses != NETBOX:
            stop("state must contain exactly the three expected NetBox resources.")
        return

    try:
        plan = json.loads(terraform_output("show", "-json", "approved.tfplan"))
    except (ValueError, TypeError):
        stop("could not read the saved plan.")
    if plan.get("errored") or plan.get("complete") is False or plan.get("deferred_changes"):
        stop("the plan is incomplete.")
    changes = plan.get("resource_changes", [])
    expected = {address: ["no-op"] for address in NETBOX}
    expected[PROXMOX] = ["create"]
    actual = {}
    for resource in changes:
        address = resource.get("address")
        if resource.get("mode") != "managed" or address in actual:
            stop("the plan contains an unexpected resource.")
        actual[address] = resource.get("change", {}).get("actions")
    if actual != expected:
        stop("the plan must preserve all three NetBox resources and create only the Proxmox VM.")
    print("Recovery plan verified. Operator approval is required.")


if __name__ == "__main__":
    main()
