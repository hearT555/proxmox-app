variable "proxmox_api_url" {
  type = string
}

variable "proxmox_tls_insecure" {
  type    = bool
  default = false
}

variable "netbox_url" {
  type = string
}

variable "netbox_prefix_id" {
  type    = number
  default = 1
}

variable "netbox_cluster_id" {
  type    = number
  default = 1
}

variable "proxmox_node_name" {
  type = string
  validation {
    condition     = contains(["pve12", "pveCPE13", "pveCPE14"], var.proxmox_node_name)
    error_message = "Choose one of the approved Proxmox nodes."
  }
}

variable "vm_name" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,47}$", var.vm_name))
    error_message = "vm_name must be 3-48 lowercase letters, numbers, or hyphens."
  }
}

variable "owner" {
  type = string
}

variable "purpose" {
  type = string
}

variable "vcpus" {
  type = number
  validation {
    condition     = contains([2, 4], var.vcpus)
    error_message = "Only the approved 2 or 4 vCPU sizes are allowed."
  }
}

variable "memory_mib" {
  type = number
  validation {
    condition     = contains([2048, 4096, 8192], var.memory_mib)
    error_message = "Only the approved 2048, 4096 or 8192 MiB sizes are allowed."
  }
}

variable "disk_gib" {
  type = number
  validation {
    condition     = contains([20, 40, 60, 80], var.disk_gib)
    error_message = "Choose a disk size between 20 and 80 GiB."
  }
}

variable "storage_pool" {
  type    = string
  default = "local-zfs"
}

variable "network_bridge" {
  type    = string
  default = "vmbr0"
}

variable "gateway" {
  type    = string
  default = "172.16.46.254"
}

variable "vm_user" {
  type    = string
  default = "ubuntu"
  validation {
    condition     = can(regex("^[a-z][a-z0-9_-]{0,31}$", var.vm_user)) && var.vm_user != "root"
    error_message = "vm_user must be 1-32 lowercase letters, digits, '_' or '-', and cannot be root."
  }
}

variable "ssh_public_key" {
  type      = string
  sensitive = true
}

variable "vm_password" {
  type      = string
  sensitive = true
  default   = null
  nullable  = true
}
