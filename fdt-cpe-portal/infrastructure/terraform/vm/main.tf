locals {
  template_by_node = {
    pve12    = 9001
    pveCPE13 = 9003
    pveCPE14 = 9004
  }
}

resource "netbox_virtual_machine" "vm" {
  name         = var.vm_name
  cluster_id   = var.netbox_cluster_id
  status       = "active"
  vcpus        = var.vcpus
  memory_mb    = var.memory_mib
  disk_size_gb = var.disk_gib
  description  = var.purpose
  comments     = format("Requested by %s; managed by the FDT CPE self-service portal.", var.owner)
}

resource "netbox_interface" "vm_eth0" {
  name               = "eth0"
  virtual_machine_id = netbox_virtual_machine.vm.id
}

resource "netbox_available_ip_address" "vm_ip" {
  prefix_id    = var.netbox_prefix_id
  status       = "active"
  dns_name     = var.vm_name
  description  = "Allocated by the FDT CPE self-service portal."
  interface_id = netbox_interface.vm_eth0.id
  object_type  = "virtualization.vminterface"
}

resource "proxmox_virtual_environment_vm" "portal_vm" {
  name           = var.vm_name
  description    = format("FDT CPE portal request by %s.", var.owner)
  node_name      = var.proxmox_node_name
  timeout_clone  = 3600
  timeout_create = 3600

  clone {
    vm_id = local.template_by_node[var.proxmox_node_name]
  }

  cpu {
    cores = var.vcpus
  }

  memory {
    dedicated = var.memory_mib
  }

  disk {
    datastore_id = var.storage_pool
    size         = var.disk_gib
    interface    = "scsi0"
  }

  network_device {
    bridge = var.network_bridge
  }

  initialization {
    datastore_id = var.storage_pool

    ip_config {
      ipv4 {
        address = netbox_available_ip_address.vm_ip.ip_address
        gateway = var.gateway
      }
    }

    user_account {
      username = var.vm_user
      keys     = [var.ssh_public_key]
      password = var.vm_password
    }
  }
}
