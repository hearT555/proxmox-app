"""Allow deletion only for the exact resources and VM recorded by this Portal request."""

import json
import os
from pathlib import Path
import subprocess
import sys


EXPECTED = {
    "netbox_virtual_machine.vm",
    "netbox_interface.vm_eth0",
    "netbox_available_ip_address.vm_ip",
    "proxmox_virtual_environment_vm.portal_vm",
}
VM = "proxmox_virtual_environment_vm.portal_vm"
NETBOX_VM = "netbox_virtual_machine.vm"
INTERFACE = "netbox_interface.vm_eth0"
IP = "netbox_available_ip_address.vm_ip"


def stop(message: str) -> None:
    sys.exit("Deletion stopped: " + message)


def main() -> None:
    root = Path("/var/lib/jenkins/fdt-cpe-self-service-state/requests")
    state = root / os.environ["REQUEST_ID"] / "terraform.tfstate"
    if state.resolve() != state or not state.is_file():
        stop("dedicated Portal state is missing or resolves outside its expected path.")
    result = subprocess.run(["terraform", "show", "-json", "delete.tfplan"], capture_output=True, text=True)
    if result.returncode:
        stop("could not read the saved plan.")
    try:
        plan = json.loads(result.stdout)
        if plan.get("errored") or plan.get("complete") is False or plan.get("deferred_changes"):
            stop("the plan is incomplete.")
        changes = plan["resource_changes"]
        resources = {}
        for change in changes:
            address = change["address"]
            if change.get("mode") != "managed" or address in resources or change["change"]["actions"] != ["delete"]:
                stop("the plan contains an unexpected action.")
            resources[address] = change["change"]["before"]
        if set(resources) != EXPECTED:
            stop("the plan must delete exactly the four Portal resources.")
        vm = resources[VM]
        if (str(vm["vm_id"]) != os.environ["DELETE_VM_ID"] or vm["name"] != os.environ["DELETE_VM_NAME"]
                or vm["node_name"] != os.environ["DELETE_NODE"]):
            stop("Proxmox VM identity does not match the Portal request.")
        if (resources[NETBOX_VM]["name"] != os.environ["DELETE_VM_NAME"]
                or str(resources[INTERFACE]["virtual_machine_id"]) != str(resources[NETBOX_VM]["id"])
                or str(resources[IP]["interface_id"]) != str(resources[INTERFACE]["id"])):
            stop("NetBox resources do not match the Portal VM.")
    except (KeyError, TypeError, ValueError):
        stop("the plan is missing expected identity information.")
    print("Deletion plan verified for the requested VM and its three NetBox resources.")


if __name__ == "__main__":
    main()
