terraform {
  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.46.5"
    }
    netbox = {
      source  = "e-breuninger/netbox"
      version = "~> 3.9.0"
    }
  }
}

provider "proxmox" {
  endpoint  = var.proxmox_api_url
  insecure  = var.proxmox_tls_insecure
}

provider "netbox" {
  server_url = var.netbox_url
}
