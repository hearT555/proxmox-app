# FDT CPE Self-Service Infrastructure Portal

MVP สำหรับยื่นคำขอ VM บน Proxmox, จัดสรร IP ผ่าน NetBox, และติดตามผลจาก Jenkins

## โครงสร้าง

- Frontend: React + Vite
- API: FastAPI + PostgreSQL
- Provisioning: Jenkins Pipeline เรียก Terraform
- Proxmox: clone จาก template ที่อนุมัติไว้ตาม node
- NetBox: จอง IP ว่างจาก prefix ที่กำหนดและบันทึก VM/interface
- Terraform State ใหม่: local state แบบหนึ่งไฟล์ต่อ request อยู่ใน persistent directory ของ Jenkins

คำขอเริ่มเป็น Pending ผู้ใช้ส่งงานเข้า Jenkins แล้วผู้ดูแลอนุมัติในขั้น Approval ก่อน Terraform จะเริ่มสร้าง VM

## วาง Portal ในโปรเจกต์เดิมบนเครื่องมหาวิทยาลัย

จากโครงสร้างเดิมที่มี `~/proxmox-app` ให้เพิ่ม Portal เป็นโฟลเดอร์ย่อย `~/proxmox-app/fdt-cpe-portal/` โดยคงไฟล์เดิมระดับบนสุด เช่น `app.py`, `Jenkinsfile`, `Dockerfile` และ `index.html` ไว้ ห้ามวางทับ และห้ามนำไฟล์จาก `~/proxmox-project/terraform/` เข้ามา

Commit โฟลเดอร์ `fdt-cpe-portal/` เข้า Git repository เดิมเพื่อให้ Jenkins checkout ได้ ตั้ง Jenkins job ใหม่ชื่อ `vm-provisioning` ให้ใช้ repository เดิมและกำหนด Script Path เป็น `fdt-cpe-portal/Jenkinsfile` ส่วน Jenkinsfile ระดับบนสุดของแอปเดิมไม่ต้องแก้

## เริ่ม Portal

1. เข้าโฟลเดอร์ `~/proxmox-app/fdt-cpe-portal/`
2. คัดลอก `.env.example` เป็น `.env` แล้วตั้งค่าฐานข้อมูล, `PROVISION_CALLBACK_TOKEN`, และ Jenkins credentials สำหรับ Portal
3. เรียก `docker compose up -d --build`
4. เปิดพอร์ทัลจากเครื่องหรือเครือข่าย VPN ที่เข้าถึง host port 3000 ได้

API เปิดที่ `172.16.46.170:8100` ให้ Jenkins host (`172.16.46.177`) เรียก callback ได้ โดยไม่ชนกับ NetBox port 8000 หรือ Jenkins port 8080; จำกัด firewall ให้เข้าจากเครือข่าย/เครื่องที่จำเป็น

ผู้ขอเลือกชื่อบัญชี Linux ภายใน VM ได้ในฟอร์ม ค่าเริ่มต้นคือ `ubuntu`; อนุญาตตัวพิมพ์เล็ก ตัวเลข `_` และ `-` สูงสุด 32 ตัว โดยต้องขึ้นต้นด้วยตัวอักษรและห้ามใช้ `root` บัญชีจะรับ SSH public key จาก Jenkins Credentials `vm-ssh-public-key` และสามารถตั้งรหัสผ่านสำหรับ Console ผ่าน HTTPS ได้ตามขั้นตอนด้านล่าง
เมื่อ API เริ่มทำงาน จะเพิ่มคอลัมน์ `vm_user` ให้ตารางเดิมโดยอัตโนมัติ และกำหนดคำขอเก่าที่ไม่มีค่านี้เป็น `ubuntu`

## ข้อมูลระบบที่นำมาใช้

- Proxmox API URL: https://172.16.46.151:8006/
- NetBox URL: http://172.16.46.170:8000
- NetBox prefix ID และ cluster ID: 1
- Storage: local-zfs
- Bridge: vmbr0
- Gateway: 172.16.46.254
- Node pve12 ใช้ template VM ID 9001
- Node pveCPE13 ใช้ template VM ID 9003
- Node pveCPE14 ใช้ template VM ID 9004

คำขอใหม่เลือกได้เฉพาะสาม node นี้ และขนาด 2 หรือ 4 vCPU, RAM 2/4/8 GiB, disk 20/40/60/80 GiB ค่าเหล่านี้เป็น MVP allowlist ที่แก้ได้ภายหลัง

## Jenkins

ตั้ง Pipeline job ชื่อ vm-provisioning ให้โหลด Jenkinsfile นี้ และให้ agent ทำงานบนเครื่องมหาวิทยาลัยที่เข้าถึง Proxmox, NetBox และ API ได้

สร้าง Jenkins Credentials:

- proxmox-api-token: Secret text เป็น Proxmox API token รูปแบบเต็ม token-id=secret; Pipeline bind เป็น PROXMOX_VE_API_TOKEN
- netbox-api-token: Secret text สำหรับ NetBox; Pipeline bind เป็น NETBOX_API_TOKEN
- vm-ssh-public-key: Secret text ที่เก็บ SSH public key สำหรับ cloud-init
- portal-callback-token: Secret text ให้ตรงกับ PROVISION_CALLBACK_TOKEN ใน .env

ตั้ง Jenkins environment variables:

- PORTAL_API_URL ถูกกำหนดใน Jenkinsfile เป็น `http://172.16.46.170:8100` ตามที่ Jenkins host ใช้เรียก API ได้
- PROXMOX_API_URL=https://172.16.46.151:8006/
- PROXMOX_TLS_INSECURE=true เฉพาะกรณีใบรับรอง Proxmox ยังไม่ trusted; ให้ตั้ง false เมื่อใช้ certificate ที่เชื่อถือได้
- NETBOX_URL=http://172.16.46.170:8000
- NETBOX_PREFIX_ID=1 และ NETBOX_CLUSTER_ID=1
- PROXMOX_STORAGE_POOL=local-zfs
- PROXMOX_NETWORK_BRIDGE=vmbr0
- PROXMOX_GATEWAY=172.16.46.254

ติดตั้ง Jenkins Pipeline, Git, Workflow Basic Steps, Pipeline Utility Steps และ Credentials Binding plugins รวมถึง Terraform CLI บน agent

## Terraform State แยกจากของเดิม

Pipeline ใช้ local backend ที่ /var/lib/jenkins/fdt-cpe-self-service-state/requests/<request-uuid>/terraform.tfstate ซึ่งเป็น path ใหม่แยกจากโฟลเดอร์ Terraform เดิมที่แนบมา สร้าง path นี้บน Jenkins host ให้ user ของ agent เขียนได้และจำกัดสิทธิ์อ่าน:

    sudo install -d -o jenkins -g jenkins -m 0700 /var/lib/jenkins/fdt-cpe-self-service-state/requests

ปรับ owner/group ให้ตรงกับ Jenkins agent ของมหาวิทยาลัยถ้าไม่ได้ใช้ชื่อ jenkins ตั้งระบบ backup สำหรับ directory นี้ด้วย
ถ้า Jenkins agent อยู่ใน container ให้ mount directory เดียวกันนี้เป็น persistent volume ที่ path เดิมใน container ด้วย

แต่ละคำขอมี state ของตัวเอง Pipeline ใช้ path นี้เท่านั้น ห้ามเปลี่ยน TF_STATE_ROOT ไปยังโฟลเดอร์เดิม งานลบสร้างแผนลบจาก state ของคำขอ Portal เท่านั้น ตรวจสอบ VM ID, node, ชื่อ และรายการ NetBox ก่อนให้ผู้ดูแลอนุมัติแผนลบ

## ความปลอดภัย

- จำกัด Proxmox token ให้สร้าง/clone VM และจัดการ resource ที่จำเป็นเท่านั้น
- จำกัด NetBox token ให้จอง IP ใน prefix และสร้าง VM/interface ที่จำเป็น
- อย่าเก็บ API token, VM password หรือ SSH private key ใน tfvars หรือใน repository
- เก็บ API tokens ใน Jenkins Credentials และอย่าใส่ secrets, `.env`, Terraform state หรือ plan files เข้า Git
- ตัวอย่างนี้ยังไม่มี SSO/RBAC สำหรับ Portal; จำกัดการเข้าถึงผ่าน VPN/firewall และ Jenkins approval ก่อนเปิดให้ผู้ใช้ทั่วไป

## รหัสผ่าน Console และการลบ VM

ช่องรหัสผ่าน Linux เป็นตัวเลือก ความยาว 12–128 ตัวอักษร ใช้กับ VM ที่สร้างใหม่ผ่าน cloud-init และยังคงใช้ SSH public key เดิมได้ ต้องใช้ HTTPS และตั้งค่าการเข้ารหัสก่อนจึงจะกรอกรหัสผ่านได้ VM เดิมจะไม่เปลี่ยนรหัสผ่านอัตโนมัติ

สร้าง Fernet key และ proxy token คนละค่าบนเครื่องที่ปลอดภัยด้วย `python3 -c 'import os,base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())'` และ `openssl rand -hex 32` ตามลำดับ เก็บค่าที่ได้ใน `.env` เป็น `PORTAL_PASSWORD_KEY` และ `PORTAL_PROXY_TOKEN` ตามลำดับ สร้าง Jenkins Secret text ชื่อ `portal-password-key` โดยใช้ค่าเดียวกับ `PORTAL_PASSWORD_KEY` ให้ Python 3 บน Jenkins agent import `cryptography` ได้ด้วย เช่นติดตั้งแพ็กเกจ `python3-cryptography` บน Ubuntu

จัดเตรียมใบรับรองที่เครื่องผู้ใช้เชื่อถือได้และตรงกับชื่อหรือ IP ที่เปิดเว็บ วาง certificate พร้อม chain ที่ `tls/portal.crt` และ private key ที่ `tls/portal.key` บนเครื่อง Portal จำกัดสิทธิ์อ่านไฟล์และห้าม commit ไฟล์เหล่านี้ จากนั้นรันในโฟลเดอร์ Portal

    sudo docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build

เปิด `https://172.16.46.170:3443` หากใบรับรองครอบคลุม IP นี้ หรือใช้ชื่อ DNS ที่ตรงกับใบรับรอง หากยังไม่มีใบรับรองที่เชื่อถือได้ให้ขอจากผู้ดูแลมหาวิทยาลัย ระหว่างนั้นใช้งานแบบไม่ตั้งรหัสผ่านได้

รหัสผ่านถูกเข้ารหัสในฐานข้อมูลจนกว่าจะสร้างสำเร็จ Jenkins ถอดรหัสเพื่อส่งให้ Terraform และ Proxmox ดังนั้น **Terraform plan และ state อาจมีรหัสผ่าน** จำกัดสิทธิ์ Jenkins workspace, state และ backup อย่างเข้มงวด ใช้ช่องทาง TLS ที่เชื่อถือได้สำหรับระบบภายในด้วย และอย่าเปิด debug log ของ Terraform

สร้าง Pipeline job ชื่อ `vm-deletion` ใน Jenkins ใช้ Git repository และ branch เดียวกับ `vm-provisioning` ตั้ง Script Path เป็น `fdt-cpe-portal/Jenkinsfile.delete` และใช้ credentials กับค่า environment ของโครงสร้างพื้นฐานชุดเดียวกัน ตั้ง `PORTAL_DELETE_APPROVERS` เป็น Jenkins user ID หรือกลุ่มที่อนุญาตให้อนุมัติการลบ คั่นด้วย comma ตามที่ Jenkins รองรับ จำกัดสิทธิ์ Job/Build และ Credentials ตามผู้ดูแลที่ได้รับอนุญาต

ปุ่มลบแสดงเฉพาะ VM ที่ Portal รายงานว่าสร้างสำเร็จหรือเคยลบไม่สำเร็จ ผู้ใช้ต้องพิมพ์ชื่อ VM ยืนยัน จากนั้นผู้ดูแลตรวจแผนและอนุมัติใน Jenkins การลบจะทำลาย VM และลบ VM/interface/IP ที่เกี่ยวข้องใน NetBox โดยใช้ state เฉพาะคำขอ Portal หาก state หรือข้อมูลไม่ตรง ระบบจะหยุด ให้ตรวจ Proxmox, NetBox และ state ก่อนแก้ไขกรณีลบบางส่วน ห้ามใช้ state เดิมของโครงการอื่น
