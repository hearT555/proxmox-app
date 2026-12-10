output "vm_id" {
  description = "Proxmox VM ID."
  value       = proxmox_virtual_environment_vm.portal_vm.vm_id
}

output "ip_address" {
  description = "Static address allocated from NetBox."
  value       = netbox_available_ip_address.vm_ip.ip_address
}
