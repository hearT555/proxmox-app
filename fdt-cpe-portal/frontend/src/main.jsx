import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, ArrowRight, Boxes, Check, ChevronDown, CircleHelp, Clock3,
  Cloud, Cpu, LayoutDashboard, LoaderCircle, Plus, Server,
  ShieldCheck, Trash2, X,
} from "lucide-react";
import "./styles.css";

const emptyForm = {
  name: "",
  owner: "",
  purpose: "",
  vm_user: "ubuntu",
  vm_password: "",
  password_confirm: "",
  proxmox_node: "pve12",
  vcpus: 2,
  memory_mib: 2048,
  disk_gib: 20,
};

const statusLabels = {
  pending: "รอส่งงาน",
  queued: "รออนุมัติ",
  provisioning: "กำลังสร้าง",
  ready: "พร้อมใช้งาน",
  failed: "ไม่สำเร็จ",
  delete_queued: "รออนุมัติลบ",
  deleting: "กำลังลบ",
  deleted: "ลบแล้ว",
  delete_failed: "ลบไม่สำเร็จ",
};

const currentPage = () => window.location.hash === "#requests" ? "requests" : "overview";

function App() {
  const [requests, setRequests] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [page, setPage] = useState(currentPage);
  const [formError, setFormError] = useState("");
  const https = window.location.protocol === "https:";

  useEffect(() => {
    const syncPage = () => setPage(currentPage());
    window.addEventListener("hashchange", syncPage);
    window.addEventListener("popstate", syncPage);
    return () => {
      window.removeEventListener("hashchange", syncPage);
      window.removeEventListener("popstate", syncPage);
    };
  }, []);

  function navigate(event, destination) {
    event.preventDefault();
    if (page !== destination) window.history.pushState(null, "", "#" + destination);
    setPage(destination);
    window.scrollTo(0, 0);
  }

  function closeDialog() {
    setDialogOpen(false);
    setForm(emptyForm);
    setFormError("");
  }

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/requests");
      if (!response.ok) throw new Error("โหลดรายการคำขอไม่สำเร็จ");
      setRequests(await response.json());
      setError("");
    } catch {
      setError("เชื่อมต่อระบบไม่ได้ ตรวจสอบว่า API และฐานข้อมูลเริ่มทำงานแล้ว");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 6000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const stats = useMemo(() => ({
    total: requests.length,
    running: requests.filter((item) => ["provisioning", "deleting"].includes(item.status)).length,
    ready: requests.filter((item) => item.status === "ready").length,
    review: requests.filter((item) => ["pending", "queued", "delete_queued"].includes(item.status)).length,
  }), [requests]);

  async function submitRequest(event) {
    event.preventDefault();
    setFormError("");
    if (form.vm_password !== form.password_confirm) {
      setFormError("รหัสผ่านและการยืนยันรหัสผ่านไม่ตรงกัน");
      return;
    }
    if (form.vm_password && !https) {
      setFormError("กรุณาเปิด Portal ผ่าน HTTPS เพื่อตั้งรหัสผ่าน");
      return;
    }
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      const { password_confirm, vm_password, ...details } = form;
      const response = await fetch("/api/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...details,
          vm_password: vm_password || null,
          vcpus: Number(form.vcpus),
          memory_mib: Number(form.memory_mib),
          disk_gib: Number(form.disk_gib),
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "ข้อมูลไม่ถูกต้อง กรุณาตรวจสอบอีกครั้ง");
      setRequests((previous) => [result, ...previous]);
      setForm(emptyForm);
      setDialogOpen(false);
      setNotice("สร้างคำขอแล้ว ส่งต่อเข้า Jenkins เพื่อขออนุมัติได้เลย");
    } catch (submitError) {
      setFormError(submitError.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function deleteRequest(item) {
    const confirmation = window.prompt(`พิมพ์ชื่อ ${item.name} เพื่อส่งคำขอลบ VM และรายการ NetBox ที่เกี่ยวข้องไปให้ผู้ดูแลอนุมัติ`);
    if (confirmation === null) return;
    if (confirmation !== item.name) { setError("ชื่อ VM ที่ยืนยันไม่ตรงกัน"); return; }
    setError("");
    setNotice("");
    try {
      const response = await fetch(`/api/requests/${item.id}/delete`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirmation }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "ส่งคำขอลบไม่สำเร็จ");
      setRequests((previous) => previous.map((request) => request.id === result.id ? result : request));
      setNotice("ส่งคำขอลบเข้า Jenkins แล้ว รอผู้ดูแลตรวจสอบและอนุมัติ");
    } catch (deleteError) {
      setError(deleteError.message);
      refresh();
    }
  }

  async function queueRequest(item) {
    setError("");
    setNotice("");
    const recovering = item.status === "failed";
    if (recovering && !window.confirm("ให้ผู้ดูแลตรวจว่าไม่มี VM ชื่อนี้ใน Proxmox และมี State ของคำขอเดิมก่อนดำเนินการกู้คืน ต้องการส่งเข้า Jenkins หรือไม่")) return;
    try {
      const response = await fetch("/api/requests/" + item.id + (recovering ? "/recover" : "/provision"), { method: "POST" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "ส่งงานเข้า Jenkins ไม่สำเร็จ");
      setRequests((previous) => previous.map((request) => request.id === result.id ? result : request));
      setNotice("ส่งงานเข้า Jenkins แล้ว รอผู้ดูแลอนุมัติก่อนเริ่มสร้าง VM");
    } catch (queueError) {
      setError(queueError.message);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Boxes size={21} strokeWidth={2.3} /></div>
          <div><strong>FDT CPE</strong><span>INFRASTRUCTURE</span></div>
        </div>
        <div className="side-caption">WORKSPACE</div>
        <nav className="side-nav">
          <a className={"nav-link" + (page === "overview" ? " active" : "")} aria-current={page === "overview" ? "page" : undefined} href="#overview" onClick={(event) => navigate(event, "overview")}><LayoutDashboard size={17} /> ภาพรวม</a>
          <a className={"nav-link" + (page === "requests" ? " active" : "")} aria-current={page === "requests" ? "page" : undefined} href="#requests" onClick={(event) => navigate(event, "requests")}><Server size={17} /> คำขอ VM <span className="nav-count">{requests.length}</span></a>
        </nav>
        <div className="sidebar-bottom">
          <div className="security-card">
            <ShieldCheck size={17} />
            <div><strong>อนุมัติก่อนสร้าง</strong><span>Jenkins approval required</span></div>
          </div>
          <div className="profile">
            <div className="avatar">C</div>
            <div className="profile-name"><strong>CPE Workspace</strong><span>Infrastructure team</span></div>
            <ChevronDown size={15} className="muted-icon" />
          </div>
        </div>
      </aside>

      <main className="main-content" id="overview">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><span className="crumb-sep">/</span><strong>{page === "overview" ? "ภาพรวม" : "คำขอ VM"}</strong></div>
          <div className="topbar-right">
            <span className="environment"><i /> Proxmox · Campus</span><span className="topbar-divider" />
            <button className="icon-button" aria-label="ช่วยเหลือ"><CircleHelp size={18} /></button>
            <div className="top-avatar">CP</div>
          </div>
        </header>

        <div className="page-wrap">
          <section className="welcome-row">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> SELF-SERVICE INFRASTRUCTURE</div>
              <h1>{page === "overview" ? "จัดการโครงสร้างพื้นฐาน" : "คำขอ VM"}</h1>
              <p className="subtitle">ส่งคำขอ VM และติดตามการจัดเตรียมได้จากที่เดียว</p>
            </div>
            <button className="primary-button" onClick={() => { setError(""); setDialogOpen(true); }}><Plus size={17} /> ขอ VM ใหม่</button>
          </section>

          {(error || notice) && <div className={"alert " + (error ? "alert-error" : "alert-success")}><span>{error || notice}</span><button onClick={() => { setError(""); setNotice(""); }} aria-label="ปิด"><X size={16} /></button></div>}

          {page === "overview" && <section className="stats-grid" aria-label="สรุปคำขอ">
            <StatCard icon={<Boxes size={18} />} label="คำขอทั้งหมด" value={stats.total} foot="คำขอใน workspace" tone="blue" />
            <StatCard icon={<Activity size={18} />} label="กำลังดำเนินการ" value={stats.running} foot="VM ที่กำลังจัดเตรียม" tone="amber" />
            <StatCard icon={<Check size={18} />} label="พร้อมใช้งาน" value={stats.ready} foot="จัดเตรียมสำเร็จ" tone="green" />
            <StatCard icon={<Clock3 size={18} />} label="รอดำเนินการ" value={stats.review} foot="รอคิวหรือการอนุมัติ" tone="violet" />
          </section>}

          <section className="section-heading" id="requests">
            <div><h2>คำขอล่าสุด</h2><p>รายการ VM ที่ส่งจาก workspace นี้</p></div>
            <button className="text-button" onClick={refresh}>รีเฟรชรายการ <Activity size={15} /></button>
          </section>

          <section className="table-card">
            <div className="table-toolbar">
              <div className="table-title"><span className="table-icon"><Server size={16} /></span><strong>คำขอ VM</strong><span className="total-pill">{requests.length}</span></div>
              <div className="updated"><i /> อัปเดตอัตโนมัติ</div>
            </div>
            <div className="table-scroll">
              <table>
                <thead><tr><th>ชื่อ VM</th><th>โหนด / ขนาด</th><th>ผู้ขอ</th><th>สร้างเมื่อ</th><th>สถานะ</th><th /></tr></thead>
                <tbody>
                  {loading ? <tr><td colSpan="6" className="loading-cell"><LoaderCircle className="spin" size={19} /> กำลังโหลดรายการ…</td></tr> :
                    requests.length === 0 ? <tr><td colSpan="6"><EmptyState onCreate={() => setDialogOpen(true)} /></td></tr> :
                    requests.map((item) => <RequestRow key={item.id} item={item} onProvision={queueRequest} onDelete={deleteRequest} />)}
                </tbody>
              </table>
            </div>
            <div className="table-footer"><span>แสดง {requests.length} รายการ</span><span className="footer-status"><i /> ระบบทำงานปกติ</span></div>
          </section>

          <section className="info-strip">
            <div className="info-symbol"><ShieldCheck size={17} /></div>
            <div><strong>ทุกการสร้าง VM ต้องได้รับอนุมัติ</strong><span>ผู้ดูแลจะตรวจสอบคำขอใน Jenkins ก่อนเริ่มจัดเตรียมทรัพยากร</span></div>
            <a href="#requests" onClick={(event) => navigate(event, "requests")}>ดูคำขอ VM <ArrowRight size={14} /></a>
          </section>
          <footer className="page-footer"><span>FDT CPE Infrastructure Portal <b>·</b> MVP</span><span>Secure provisioning through Jenkins</span></footer>
        </div>
      </main>

      {dialogOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) closeDialog(); }}>
        <div className="modal">
          <div className="modal-head">
            <div><div className="modal-icon"><Cloud size={19} /></div><div><h2>ขอ VM ใหม่</h2><p>ระบุรายละเอียดเพื่อสร้างคำขอ</p></div></div>
            <button className="icon-button" onClick={closeDialog} aria-label="ปิดหน้าต่าง"><X size={18} /></button>
          </div>
          <form onSubmit={submitRequest}>
            <label>ชื่อ VM <span className="required">*</span><input autoFocus required minLength="3" maxLength="48" pattern="[a-z][a-z0-9-]*" placeholder="เช่น dev-api-01" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value.toLowerCase() })} /><small>ตัวพิมพ์เล็ก ตัวเลข และขีดกลาง เริ่มด้วยตัวอักษร</small></label>
            <label>อีเมลผู้ขอ <span className="required">*</span><input type="email" required placeholder="name@company.com" value={form.owner} onChange={(event) => setForm({ ...form, owner: event.target.value })} /></label>
            <label>ชื่อบัญชี Linux ภายใน VM <span className="required">*</span><input required minLength="1" maxLength="32" pattern="[a-z][a-z0-9_-]{0,31}" placeholder="เช่น ubuntu หรือ student01" value={form.vm_user} onChange={(event) => setForm({ ...form, vm_user: event.target.value.toLowerCase() })} /><small>ตัวพิมพ์เล็ก ตัวเลข _ และ - ได้ สูงสุด 32 ตัว ห้ามใช้ root; ค่าเริ่มต้นคือ ubuntu</small></label>
            <label>รหัสผ่านบัญชี Linux สำหรับ Console<input type="password" autoComplete="new-password" minLength="12" maxLength="128" disabled={!https} placeholder="อย่างน้อย 12 ตัวอักษร" value={form.vm_password} onChange={(event) => setForm({ ...form, vm_password: event.target.value })} /><small>{https ? "เว้นว่างได้หากใช้ SSH key เท่านั้น" : "เปิด Portal ผ่าน HTTPS เพื่อใช้ช่องนี้"}</small></label>
            {form.vm_password && <label>ยืนยันรหัสผ่าน<input type="password" autoComplete="new-password" required value={form.password_confirm} onChange={(event) => setForm({ ...form, password_confirm: event.target.value })} /></label>}
            <label>วัตถุประสงค์ <span className="required">*</span><textarea required minLength="3" maxLength="200" rows="3" placeholder="อธิบายการใช้งานของ VM นี้" value={form.purpose} onChange={(event) => setForm({ ...form, purpose: event.target.value })} /></label>
            <div className="form-row">
              <label>Proxmox node<select value={form.proxmox_node} onChange={(event) => setForm({ ...form, proxmox_node: event.target.value })}><option value="pve12">pve12 · Template 9001</option><option value="pveCPE13">pveCPE13 · Template 9003</option><option value="pveCPE14">pveCPE14 · Template 9004</option></select></label>
              <label>vCPU<select value={form.vcpus} onChange={(event) => setForm({ ...form, vcpus: event.target.value })}><option value="2">2 vCPU</option><option value="4">4 vCPU</option></select></label>
            </div>
            <div className="form-row">
              <label>หน่วยความจำ<select value={form.memory_mib} onChange={(event) => setForm({ ...form, memory_mib: event.target.value })}><option value="2048">2 GiB</option><option value="4096">4 GiB</option><option value="8192">8 GiB</option></select></label>
              <label>ดิสก์ระบบ<select value={form.disk_gib} onChange={(event) => setForm({ ...form, disk_gib: event.target.value })}>{[20, 40, 60, 80].map((size) => <option key={size} value={size}>{size} GiB</option>)}</select></label>
            </div>
            <div className="approval-note"><ShieldCheck size={16} /><span>คำขอจะเข้าคิว Jenkins และต้องรอผู้ดูแลอนุมัติก่อนเริ่มสร้าง</span></div>
            {formError && <div className="alert alert-error" role="alert">{formError}</div>}
            <div className="modal-actions"><button type="button" className="secondary-button" onClick={closeDialog}>ยกเลิก</button><button type="submit" className="primary-button" disabled={submitting}>{submitting ? <LoaderCircle className="spin" size={16} /> : <Plus size={16} />} สร้างคำขอ</button></div>
          </form>
        </div>
      </div>}
    </div>
  );
}

function StatCard({ icon, label, value, foot, tone }) {
  return <article className="stat-card"><div className={"stat-icon " + tone}>{icon}</div><span className="stat-label">{label}</span><div className="stat-value">{value}</div><span className="stat-foot">{foot}</span></article>;
}

function RequestRow({ item, onProvision, onDelete }) {
  const date = new Date(item.created_at);
  const dateText = new Intl.DateTimeFormat("th-TH", { day: "numeric", month: "short", year: "numeric" }).format(date);
  return <tr>
    <td><div className="vm-cell"><div className="vm-icon"><Server size={16} /></div><div><strong>{item.name}</strong><span>{item.instance_id ? "VM ID " + item.instance_id : item.id.slice(0, 8)}</span><span>บัญชี Linux: {item.vm_user}</span></div></div></td>
    <td><span className="size-chip">{item.proxmox_node}</span><span className="disk-sub"><Cpu size={12} /> {item.vcpus} vCPU · {item.memory_mib / 1024} GiB RAM · {item.disk_gib} GiB disk</span></td>
    <td><span className="owner-email">{item.owner}</span></td>
    <td><span className="date-text">{dateText}</span></td>
    <td><span className={"status-badge " + item.status}><i />{statusLabels[item.status] || item.status}</span>{item.status_message && <span className="status-detail" title={item.status_message}>{item.status_message}</span>}</td>
    <td className="action-cell">{item.status === "pending" || (item.status === "failed" && !item.instance_id) ? <button className="row-action" onClick={() => onProvision(item)}>{item.status === "failed" ? "กู้คำขอ" : "ส่งเข้า Jenkins"} <ArrowRight size={14} /></button> : ["ready", "delete_failed"].includes(item.status) && item.instance_id ? <div className="row-actions"><span className="ready-detail">{item.private_ip || item.instance_id}</span><button className="row-action danger-action" onClick={() => onDelete(item)}><Trash2 size={14} /> ลบ VM</button></div> : <span className="row-dash">—</span>}</td>
  </tr>;
}

function EmptyState({ onCreate }) {
  return <div className="empty-state"><div className="empty-illustration"><Server size={24} /><span><Plus size={12} /></span></div><strong>ยังไม่มีคำขอ VM</strong><p>เริ่มต้นด้วยการส่งคำขอ VM แรกของคุณ</p><button className="secondary-button" onClick={onCreate}><Plus size={15} /> ขอ VM ใหม่</button></div>;
}

createRoot(document.getElementById("root")).render(<React.StrictMode><App /></React.StrictMode>);
