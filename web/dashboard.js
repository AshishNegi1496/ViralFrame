const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let url = "";
async function refresh() {
  const s = await (await fetch("/admin/state")).json();
  url = s.url || url; $("#url").textContent = url || location.origin;
  $("#devs").innerHTML = s.devices.map(d => `<tr><td>${esc(d.name)}</td><td>${d.revoked ? "revoked" : d.online ? "🟢 connected" : "⚪ offline"}</td>
    <td>${d.last_seen ? new Date(d.last_seen * 1000).toLocaleString() : "-"} ${esc(d.last_ip)}</td>
    <td>${d.revoked ? "" : `<button class="bad" data-id="${esc(d.id)}">Revoke</button>`}</td></tr>`).join("") || "<tr><td colspan=4>No devices paired yet</td></tr>";
  $("#jobs").innerHTML = s.active_jobs.map(j => `<div>${esc(j.id)} · ${esc(j.stage)} · ${Math.round(j.progress * 100)}%</div>`).join("") || "none";
}
$("#newcode").onclick = async () => {
  const c = await (await fetch("/admin/pairing", {method: "POST"})).json();
  $("#code").textContent = c.code; $("#ttl").textContent = `(expires in ${c.expires_in / 60} min)`;
  const link = `${url || location.origin}/#pair=${c.code}`;
  $("#qr").src = "/admin/qr.png?data=" + encodeURIComponent(link); $("#qr").hidden = false;
};
$("#devs").onclick = async e => { const id = e.target.dataset.id; if (id && confirm("Revoke this device?")) { await fetch("/admin/devices/" + id, {method: "DELETE"}); refresh(); } };
refresh(); setInterval(refresh, 4000);
