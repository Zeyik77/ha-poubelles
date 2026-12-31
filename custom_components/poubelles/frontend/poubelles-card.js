/* Carte Poubelles, servie par l'intégration poubelles. */
const VERSION = "1.0.0";
const DOMAIN = "poubelles";
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const join = (l) => (l.length < 2 ? l[0] ?? "" : `${l.slice(0, -1).join(", ")} et ${l.at(-1)}`);

const DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
const MONTHS = ["janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const KINDS = { ordures: "Ordures ménagères", tri: "Emballages et tri", verre: "Verre", vegetaux: "Végétaux, compost", papier: "Papier, carton" };
const HOLIDAYS = {
  choisir: "Me demander la date", non: "Collecte inchangée", veille_3: "Avancée la veille (1er janv., 1er mai, 25 déc.)", lendemain_3: "Reportée au lendemain (1er janv., 1er mai, 25 déc.)",
  veille: "Avancée la veille (tous les fériés)", lendemain: "Reportée au lendemain (tous les fériés)",
};
const COLORS = { "#8d6e63": "Marron", "#f5c518": "Jaune", "#43a047": "Vert", "#1e88e5": "Bleu", "#78828c": "Gris", "#37474f": "Noir", "#e53935": "Rouge", "#fb8c00": "Orange" };

const local = (iso) => new Date(`${iso}T00:00`);
const daysTo = (iso) => { const t = new Date(); return Math.round((local(iso) - new Date(t.getFullYear(), t.getMonth(), t.getDate())) / 864e5); };
const dayName = (iso) => DAYS[(local(iso).getDay() + 6) % 7];
const long = (iso) => { const d = local(iso); return `${dayName(iso)} ${d.getDate() === 1 ? "1er" : d.getDate()} ${MONTHS[d.getMonth()]}`; };
const eveOf = (iso) => { const d = local(iso); return DAYS[(d.getDay() + 5) % 7]; };
const near = (iso) => ({ "-1": "hier", 0: "aujourd'hui", 1: "demain", 2: "après-demain" })[daysTo(iso)];
const inDays = (iso) => { const n = daysTo(iso); return near(iso) ?? (n < 0 ? `il y a ${-n} jours` : `dans ${n} jours`); };
const color = (c) => (/^#[0-9a-f]{6}$/i.test(c) ? c : "#78828c");
const lum = (c) => [1, 3, 5].reduce((s, i, k) => s + parseInt(color(c).slice(i, i + 2), 16) * [0.299, 0.587, 0.114][k], 0);

/* ---------- dessins ---------- */
const MOTIFS = {
  ordures: '<path d="M-5-5q5 3 10 0M-3-8l3 3 3-3M-5-5q-7 14 5 14t5-14" fill="none"/>',
  tri: '<path d="M0-9 8 5H-8z" fill="none" stroke-dasharray="11 5.07" stroke-dashoffset="5.5"/>',
  verre: '<path d="M-2-10h4v5q4 2 4 6v7q0 2-2 2h-8q-2 0-2-2v-7q0-4 4-6z" fill="none"/>',
  vegetaux: '<path d="M-7 8Q-9-8 8-8 9 7-4 5M-7 8 2-2" fill="none"/>',
  papier: '<path d="M-6-8H3l3 3V9H-6zM-3-2h6M-3 2h6M-3 6h4" fill="none"/>',
};
// Bac à roulettes ; x est son axe, y le sol, s l'échelle (1 = 60 px de haut).
const bin = (b, x, y, s = 1, { cls = "", lid = "" } = {}) => {
  const c = color(b.color);
  const ink = lum(c) > 150 ? "#0009" : "#fffc";
  return `<g transform="translate(${x} ${y}) scale(${s})"><g class="${cls}">
    <path d="M-17-46h34l-4 42q0 2-3 2h-20q-3 0-3-2z" fill="${c}"/><path d="M-17-46h34l-.8 8h-32.4z" fill="#0002"/><path d="M-12-36l3 30" stroke="#fff5" stroke-width="3" stroke-linecap="round"/>
    <g transform="translate(1 -21)" stroke="${ink}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${MOTIFS[b.kind] ?? MOTIFS.ordures}</g>
    <circle cx="-11" cy="-3.5" r="4.5" fill="var(--char)"/><circle cx="-11" cy="-3.5" r="1.5" fill="var(--steel-hi)"/><circle cx="11" cy="-3.5" r="4.5" fill="var(--char)"/><circle cx="11" cy="-3.5" r="1.5" fill="var(--steel-hi)"/>
    <g class="${lid}"><path d="M-20-47q0-7 8-8h24q8 1 8 8z" fill="${c}"/><path d="M-20-47q0-7 8-8h24q8 1 8 8z" fill="#fff3"/><rect x="-6" y="-58" width="12" height="4" rx="2" fill="${c}"/></g></g></g>`;
};
const icon = (b) => `<svg class="ico" viewBox="-22 -60 44 62" aria-hidden="true">${bin(b, 0, 0)}</svg>`;
// Emblème de 120 x 64 : un dessin au centre d'un anneau de n segments, dont `done` remplis.
const [CX, CY, R] = [73, 32, 23];
const at = (deg) => `${(CX + R * Math.sin(deg * Math.PI / 180)).toFixed(2)} ${(CY - R * Math.cos(deg * Math.PI / 180)).toFixed(2)}`;
const ring = (n, done, current = -1) => {
  const gap = Math.min(5, 90 / n);
  return `<circle class="halo" cx="${CX}" cy="${CY}" r="31"/><circle class="halo far" cx="${CX}" cy="${CY}" r="41"/>${Array.from({ length: n }, (_, i) => `<path class="seg${i === current ? " now" : i < done ? " full" : ""}" d="M${at(i * 360 / n + gap)}A${R} ${R} 0 ${360 / n - 2 * gap > 180 ? 1 : 0} 1 ${at((i + 1) * 360 / n - gap)}"/>`).join("")}`;
};

function scene(stage, focus, n, done) {
  const l = focus.slice(0, 3);
  const s = [0.44, 0.34, 0.26][l.length - 1];
  const out = stage === "sortir";
  const bins = l.map((b, i) => bin(b, CX + (i - (l.length - 1) / 2) * 38 * s, CY + 27 * s, s, out ? { cls: "jig", lid: "lid" } : {})).join("");
  const none = `<g opacity=".45">${bin({ color: "#78828c", kind: "ordures" }, CX, CY + 12, 0.44)}</g>`;
  const mark = { dehors: ["var(--ok)", "M-4 0l3 3 5-6"], rentrer: ["var(--back)", "M4 0h-8M-1-3l-3 3 3 3"] }[stage];
  return `${ring(n, done, out ? n - 1 : -1)}${bins || none}${mark ? `<g class="pop"><circle cx="90" cy="49" r="8" fill="${mark[0]}" stroke="var(--card)" stroke-width="1.5"/><path transform="translate(90 49)" d="${mark[1]}" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>` : ""}`;
}

const CSS = `
:host{display:block;--accent:#2e7d5b;--ok:#3f8f46;--warn:#d2402b;--char:#4d4a48;--steel-hi:#d6dde1;--moon:#f2b632;
--line:var(--divider-color,#8883);--soft:color-mix(in srgb,var(--primary-text-color,#222) 7%,transparent);--ink:var(--primary-text-color,#222);--mut:var(--secondary-text-color,#666);--card:var(--card-background-color,#fff);--tint:#78828c}
*{box-sizing:border-box}ha-card{--seg:color-mix(in srgb,var(--tint) 65%,var(--ink));--back:#1e88e5;overflow:hidden;color:var(--ink);font-size:14px;line-height:1.4}
button,input,select{font:inherit;color:inherit}button{cursor:pointer;border:0;background:none;padding:0}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hero{position:relative;display:flex;align-items:center;min-height:64px;padding:8px 112px 8px 16px;overflow:hidden;background:radial-gradient(circle at calc(100% - 47px) 50%,color-mix(in srgb,var(--tint) 47%,var(--card)),color-mix(in srgb,var(--tint) 15%,var(--card)) 75%)}
.hero svg{position:absolute;right:0;top:50%;width:120px;height:64px;margin-top:-32px;overflow:visible}.head{min-width:0}
.halo{fill:none;stroke:var(--ink);stroke-opacity:.12}.far{stroke-opacity:.07}.seg{fill:none;stroke:var(--seg);stroke-width:4;stroke-opacity:.28}.seg.full{stroke-opacity:1}.seg.now{stroke:var(--ink);stroke-opacity:1;stroke-width:5;animation:now 2s ease-in-out infinite}@keyframes now{50%{stroke-opacity:.35}}
.big{font-size:18px;line-height:1.25;font-weight:600;overflow-wrap:break-word}.sub{font-size:13px;color:color-mix(in srgb,var(--ink) 80%,transparent);overflow-wrap:anywhere}
.bar{height:4px;background:var(--tint)}
.tabs{display:flex;padding:0 8px;border-bottom:1px solid var(--line)}.tabs button{flex:1;min-height:44px;color:var(--mut);border-bottom:3px solid transparent}
.tabs .gear{flex:0 0 52px;display:grid;place-items:center}.gear svg{width:22px;height:22px}.tabs button[aria-selected=true]{color:var(--ink);font-weight:600;border-color:var(--accent)}
.body{padding:14px 16px 16px;display:grid;gap:14px}.body[hidden]{display:none}
.cta{min-height:46px;padding:8px 16px;border-radius:12px;background:var(--accent);color:#fff;font-weight:600;width:100%}
.ghost{min-height:44px;padding:6px 14px;border-radius:12px;background:var(--soft)}.row{display:flex;gap:8px;flex-wrap:wrap}.row>*{flex:1}
.item{border:1px solid var(--line);border-radius:12px;padding:10px 12px;display:grid;gap:12px}.top{display:flex;align-items:center;gap:12px;width:100%;text-align:left}.rows{display:grid;margin:-6px 0}.rows .top{padding:6px 0}.rows .top+.top{border-top:1px solid var(--line)}.rows .who{display:flex;flex-direction:column;justify-content:center}.chev{width:22px;height:22px;flex:none;color:var(--mut)}[aria-expanded=true]>.chev{transform:rotate(180deg)}.top .who{flex:1;min-width:0;text-align:left;min-height:48px}
.who b{display:block;overflow-wrap:anywhere}.who span{color:var(--mut);font-size:13px;display:block}.ico{width:36px;height:50px;flex:none}
.pill{min-height:44px;padding:0 14px;border-radius:12px;background:var(--soft);flex:none;display:flex;align-items:center;gap:8px}.pill i{width:20px;height:20px;border-radius:50%;border:2px solid var(--mut);display:grid;place-items:center;font:700 13px/1 sans-serif}.pill.on i{background:var(--ok);border-color:var(--ok);color:#fff}.pill.on{background:color-mix(in srgb,var(--ok) 22%,transparent);font-weight:600}
.field{display:grid;gap:6px}.lab{font-size:13px;color:var(--mut)}
select,.txt{width:100%;min-height:44px;border-radius:12px;border:1px solid var(--line);background:var(--card);padding:8px 10px}
.set{display:flex;gap:4px}.set button{flex:1;min-width:0;min-height:44px;border-radius:10px;background:var(--soft)}.set button[aria-pressed=true]{background:var(--accent);color:#fff;font-weight:600}.months{display:grid;grid-template-columns:repeat(6,1fr)}.months button{font-size:13px}
.sw{display:grid;grid-template-columns:repeat(9,1fr);gap:4px}.sw>*{height:40px;border-radius:10px;border:0;width:100%;display:grid;place-items:center}.sw input{padding:0;background:none;cursor:pointer}.sw button[aria-pressed=true]{box-shadow:0 0 0 2px var(--card),0 0 0 4px var(--ink)}
.check{display:flex;align-items:center;justify-content:space-between;min-height:44px}.check input{width:22px;height:22px;accent-color:var(--accent)}
.note{color:var(--mut);font-size:13px;margin:0}.warn{border-radius:12px;padding:10px 12px;background:color-mix(in srgb,var(--moon) 20%,transparent);margin:0}
ol{list-style:none;margin:0;padding:0}ol li{display:grid;grid-template-columns:82px 18px minmax(0,1fr);gap:0 8px;position:relative;padding-bottom:6px}
ol li:not(:last-child)::before{content:"";position:absolute;left:98px;top:14px;bottom:-14px;width:2px;background:var(--line)}
time{text-align:right}time b{display:block}time small{color:var(--mut)}.dot{width:14px;height:14px;border-radius:50%;margin:3px 2px;z-index:1;box-shadow:0 0 0 1px var(--line)}
.line{display:flex;flex-direction:column;justify-content:flex-start;text-align:left;min-height:46px;width:100%;align-self:start}.line b{font-weight:600}.line p{margin:0;font-size:13px;color:var(--mut)}.gone b{text-decoration:line-through;font-weight:400;color:var(--mut)}
.edit{grid-column:1/-1;display:grid;gap:8px;padding:6px 0 14px;background:var(--card);z-index:1}
.pick{display:flex;gap:8px}.pick .txt{min-width:0;flex:1}.item>.who{text-align:left;min-height:44px}.ask{display:grid;gap:10px}
.past time,.past .line b{font-weight:400;color:var(--mut)}.past .dot{opacity:.5}
.link{min-height:44px;padding:0;text-decoration:underline;text-underline-offset:3px;text-align:left}
@keyframes jig{0%,60%,100%{transform:rotate(0)}66%,78%{transform:rotate(-4deg)}72%,84%{transform:rotate(4deg)}}@keyframes lid{0%,55%,100%{transform:rotate(0)}65%,85%{transform:rotate(-24deg)}}@keyframes pop{50%{transform:scale(1.12)}}
.jig{animation:jig 3.2s ease-in-out infinite}.lid{transform-origin:-19px -48px;animation:lid 3.2s ease-in-out infinite}.pop{transform-origin:90px 49px;animation:pop 2.4s ease-in-out infinite}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
`;

const picker = (id, label, value) => `<label class="field"><span class="lab">${label}</span><span class="pick"><input class="txt" type="date" value="${value}"><button class="ghost" data-do="move" data-arg="${id}">Valider</button></span></label>`;

const CHEVRON = '<svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const TOOTH = "M10.6 2h2.8l.5 2.6 1.9.8 2.2-1.5 2 2-1.5 2.2.8 1.9 2.7.5v2.8l-2.7.5-.8 1.9 1.5 2.2-2 2-2.2-1.5-1.9.8-.5 2.8h-2.8l-.5-2.7-1.9-.8-2.2 1.5-2-2 1.5-2.2-.8-1.9L2 13.4v-2.8l2.7-.5.8-1.9L4 6l2-2 2.2 1.5 1.9-.8z";
const GEAR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${TOOTH}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>`;

class PoubellesCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "bacs";
    this._pending = {};
    this._html = {};
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [{ name: "compact", selector: { boolean: {} } }],
      computeLabel: () => "Version compacte (en-tête et bouton seuls)",
    };
  }

  setConfig(config) { this._config = config; this._html = {}; if (this._hass) this._render(); }
  getCardSize() { return this._config?.compact ? 2 : 6; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  connectedCallback() {
    this._tick = setInterval(() => this._render(), 60000);
    if (this._bound) return;
    this._bound = true;
    this.shadowRoot.addEventListener("click", (e) => this._click(e));
    this.shadowRoot.addEventListener("change", (e) => this._change(e));
    this.shadowRoot.addEventListener("focusout", () => setTimeout(() => this._render(), 0));
  }

  disconnectedCallback() { clearInterval(this._tick); }

  set hass(hass) {
    const before = this._state;
    this._hass = hass;
    const known = hass.states["sensor.poubelles_a_faire"];
    this._state = known?.attributes.integration === DOMAIN ? known
      : Object.values(hass.states).find((s) => s.entity_id.startsWith("sensor.") && s.attributes.integration === DOMAIN);
    if (before !== this._state || !this._html.head) this._render();
  }

  _toast(message) { this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message } })); }

  async _call(service, data = {}) {
    try {
      await this._hass.callService(DOMAIN, service, data, undefined, false); // l'erreur est affichée ici
      return true;
    } catch (err) {
      this._toast((err?.message || "Action refusée").replace(/^Validation error: /, ""));
      return false;
    }
  }

  // Affiche le réglage tout de suite, sans attendre Home Assistant.
  async _update(id, change) {
    this._pending[id] = { ...this._pending[id], ...change };
    const mine = this._pending[id];
    this._render();
    await this._call("update_bin", { bin: id, ...change });
    if (this._pending[id] === mine) delete this._pending[id];
    this._render();
  }

  _bins() { return this._state.attributes.bins.map((b) => ({ ...b, ...this._pending[b.id] })); }

  _change(e) {
    const t = e.target;
    const { set } = t.dataset;
    if (set) {
      const value = t.type === "checkbox" ? t.checked : t.value.trim();
      if (value === "") return this._render(true);
      this._update(this._edit, { [set]: value });
    }
  }

  async _click(e) {
    const b = e.target.closest("[data-do]");
    if (!b) return;
    const { do: act, arg, key } = b.dataset;
    if (act === "delete_bin" && this._confirm !== arg) {
      this._confirm = arg;
      setTimeout(() => { this._confirm = null; this._render(); }, 4000);
      return this._render();
    }
    this._confirm = null;
    const [id, date] = (arg ?? "").split("|");
    const edited = this._state.attributes.bins && this._bins().find((x) => x.id === this._edit);
    if (act === "tab") this._tab = arg === "reglages" && this._tab === arg ? "bacs" : arg;
    else if (act === "edit") this._edit = this._edit === arg ? null : arg;
    else if (act === "line") this._line = this._line === arg ? null : arg;
    else if (act === "toggle") {
      const n = Number(arg);
      const list = edited[key];
      this._update(edited.id, { [key]: list.includes(n) ? list.filter((x) => x !== n) : [...list, n].sort((x, y) => x - y) });
    } else if (act === "set") this._update(edited.id, { [key]: key === "interval" ? Number(arg) : arg });
    else if (act === "add_bin") {
      const known = this._state.attributes.bins.map((x) => x.id);
      const free = Object.keys(COLORS).find((c) => !this._state.attributes.bins.some((x) => x.color === c)) ?? "#78828c";
      this._wait = known;
      await this._call("add_bin", { name: `Poubelle ${{ Vert: "verte", Bleu: "bleue", Gris: "grise", Noir: "noire" }[COLORS[free]] ?? COLORS[free].toLowerCase()}`, color: free });
    } else if (act === "add_date") {
      const [bin, day] = ["newbin", "newday"].map((x) => this.shadowRoot.getElementById(x).value);
      if (!day) return this.shadowRoot.getElementById("newday").focus();
      if (await this._call("add_date", { bin, date: day })) this._adding = false;
    } else if (act === "adding") this._adding = !this._adding;
    else if (act === "move") {
      // Validée par un bouton : iOS remplit la date du jour dès l'ouverture du sélecteur.
      const to = b.parentElement.querySelector("input").value;
      if (to && await this._call("move_date", { bin: id, date, to })) this._line = null;
    } else if (act === "keep") { this._line = null; await this._call("move_date", { bin: id, date, to: date }); }
    else if (act === "cancel_date" || act === "restore_date") { this._line = null; await this._call(act, { bin: id, date }); }
    else if (act === "delete_bin") { if (await this._call(act, { bin: arg })) this._edit = null; }
    else if (act === "reminders") this._more = !this._more;
    else if (act === "settings") {
      history.pushState(null, "", "/config/integrations/integration/poubelles");
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      return;
    } else if (act === "test_critical") { if (await this._call("test_notification", { critical: true })) this._toast("Alerte critique envoyée"); }
    else if (act === "test_notification") { if (await this._call(act)) this._toast("Notification de test envoyée"); }
    else await this._call(act, arg ? { bin: arg.includes(",") ? arg.split(",") : arg } : {});
    this._render();
  }

  _put(id, html) {
    if (this._html[id] === html) return;
    this._html[id] = html;
    this.shadowRoot.getElementById(id).innerHTML = html;
  }

  _render(force) {
    if (!this._config || !this._hass) return;
    const root = this.shadowRoot;
    if (!root.getElementById("body")) {
      root.innerHTML = `<style>${CSS}</style><ha-card><div class="hero"><div class="head" id="head"></div><svg viewBox="0 0 120 64" aria-hidden="true" id="scene"></svg></div><div id="bar"></div><div id="tabs"></div><div class="body" id="body"></div></ha-card>`;
      this._html = {};
    }
    if (force) this._html.body = null;
    const st = this._state;
    const body = root.getElementById("body");
    if (!st?.attributes.bins) {
      this._put("scene", scene("aucune", [], 7, 0));
      this._put("head", '<div class="big">Poubelles</div>');
      this._put("bar", ""); this._put("tabs", "");
      body.hidden = false;
      return this._put("body", `<p class="note">${st ? "L'intégration démarre…" : "Ajoute d'abord l'intégration « Poubelles » dans Paramètres → Appareils et services."}</p>`);
    }
    const a = st.attributes;
    const bins = this._bins();
    if (this._wait) {
      const fresh = bins.find((x) => !this._wait.includes(x.id));
      if (fresh) { this._edit = fresh.id; this._wait = null; }
    }
    const focus = bins.filter((x) => a.focus.includes(x.id));
    const lead = focus[0];
    root.querySelector("ha-card").style.setProperty("--tint", color(lead?.color));
    // Un segment par jour depuis la collecte précédente (deux semaines au plus) ; le dernier est la veille.
    const left = lead?.date ? Math.max(0, daysTo(lead.date)) : 0;
    const total = lead?.date && lead.previous ? Math.round((local(lead.date) - local(lead.previous)) / 864e5) : 7;
    const n = Math.min(14, Math.max(2, total));
    const done = !lead?.date ? 0 : ["dehors", "rentrer"].includes(st.state) ? n : Math.max(0, n - left);
    this._put("scene", scene(st.state, focus, n, done));
    this._put("head", this._head(st.state, focus, a));
    this._put("bar", '<div class="bar"></div>');
    const cta = this._cta(bins);
    if (this._config.compact) {
      this._put("tabs", "");
      body.hidden = !cta;
      return this._put("body", cta);
    }
    body.hidden = false;
    this._put("tabs", `<div class="tabs" role="tablist">${[["bacs", "Bacs"], ["planning", "Planning"]].map(([k, l]) => `<button role="tab" data-do="tab" data-arg="${k}" aria-selected="${this._tab === k}">${l}</button>`).join("")}<button role="tab" class="gear" data-do="tab" data-arg="reglages" aria-label="Réglages" aria-selected="${this._tab === "reglages"}">${GEAR}</button></div>`);
    // Ne pas effacer une saisie en cours.
    const focused = root.activeElement;
    if (!force && focused?.matches("input:not([type=checkbox]),select") && body.contains(focused)) return;
    this._put("body", (this._tab === "bacs" ? cta + this._holidays(a, bins) : "") + this[`_${this._tab}`](a, bins));
  }

  _head(state, focus, a) {
    const names = esc(join(focus.map((b) => b.name)));
    const d = focus[0]?.date;
    const why = [...new Set(focus.map((b) => b.reason).filter(Boolean))].map((x) => `. ${esc(x)}`).join("");
    const text = (title, sub) => `<div class="big">${title}</div><div class="sub">${sub}</div>`;
    if (state === "sortir") return daysTo(d) > 0 ? text("À sortir ce soir", `${names}, collecte demain${why}`) : text("À sortir maintenant", `${names}, collecte aujourd'hui${why}`);
    if (state === "dehors") return text(focus.length > 1 ? "Les bacs sont dehors" : "Le bac est dehors", `${names}, collecte ${near(d) ?? long(d)}${why}`);
    if (state === "rentrer") return text("À rentrer", `${names}, la collecte est passée`);
    if (state === "aucune") return a.bins.length ? text("Aucune collecte prévue", "Choisis les jours de passage") : text("Aucun bac", "Ajoute ton premier bac");
    const n = daysTo(d);
    const hour = a.eve.slice(0, 5);
    const eve = n > 2 ? `${eveOf(d)} soir` : n === 2 ? "demain soir" : `ce soir dès ${hour}`;
    return text(n > 2 ? cap(long(d)) : `Collecte ${near(d)}`, `${names}, à sortir ${eve}${why}`);
  }

  // Collectes tombant un jour férié : à toi de dire quand elles passent.
  _holidays(a, bins) {
    return a.upcoming.filter((o) => o.why === "a_confirmer" && daysTo(o.date) <= 14).map((o) => {
      const b = bins.find((x) => x.id === o.bin);
      const id = `${o.bin}|${o.planned}`;
      return !b ? "" : `<div class="warn ask"><div><b>${cap(long(o.planned))} est férié</b><br>${esc(b.name)} : quand passe la collecte ?</div>
        ${picker(id, "Choisir la date", o.date)}
        <div class="row"><button class="ghost" data-do="keep" data-arg="${id}">Comme d'habitude</button><button class="ghost" data-do="cancel_date" data-arg="${id}">Pas de collecte</button></div></div>`;
    }).join("");
  }

  // Ce qu'il y a à valider : bacs à sortir, à partir de la veille, sinon bacs à rentrer.
  _todo(bins) {
    const back = bins.filter((b) => b.stage === "rentrer");
    const out = bins.filter((b) => b.date && daysTo(b.date) <= 1 && !b.out_at && !back.includes(b));
    return { out, back, main: out.length ? out : back };
  }

  _cta(bins) {
    const { out, main } = this._todo(bins);
    if (!main.length) return "";
    const many = main.length > 1;
    const text = out.length ? (many ? "ils sont dehors" : "il est dehors") : many ? "ils sont rentrés" : "il est rentré";
    return `<button class="cta" data-do="${out.length ? "mark_out" : "mark_back"}" data-arg="${main.map((b) => b.id).join(",")}">C'est fait, ${text}</button>`;
  }

  _rhythm(b) {
    if (!b.weekdays.length) return "Aucun jour choisi";
    const days = join(b.weekdays.map((d) => DAYS[d]));
    const every = b.interval > 1 ? `, toutes les ${b.interval} semaines` : "";
    const [m, n] = [b.months[0], b.months.at(-1)];
    const season = !b.months.length ? "" : b.months.length > 1 && n - m === b.months.length - 1 ? `, de ${MONTHS[m - 1]} à ${MONTHS[n - 1]}` : `, ${b.months.map((x) => MONTHS[x - 1]).join(" ")}`;
    return `${cap(days)}${every}${season}`;
  }

  // Vue de tous les jours. Un bac n'a son propre bouton que si le grand bouton vert ne suffit pas, ou pour annuler.
  _bacs(a, bins) {
    if (!bins.length) return '<button class="ghost" data-do="tab" data-arg="reglages">Ajouter un bac</button>';
    const todo = this._todo(bins);
    return `<div class="rows">${bins.map((b) => {
      const back = b.stage === "rentrer";
      const [act, text, name] = b.out_at ? ["undo_out", "Sorti", "annuler la sortie"] : back ? ["mark_back", "Rentré", "marquer rentré"] : ["mark_out", "Sorti", "marquer sorti"];
      const alone = todo.main.length === 1 && todo.main[0] === b;
      const button = b.out_at || ((back || todo.out.includes(b)) && !alone) ? `<button class="pill${b.out_at ? " on" : ""}" data-do="${act}" data-arg="${b.id}" aria-pressed="${!!b.out_at}" aria-label="${esc(b.name)} : ${name}"><i>${b.out_at ? "✓" : ""}</i>${text}</button>` : "";
      return `<div class="top">${icon(b)}<div class="who"><b>${esc(b.name)}</b><span>${b.date ? `${cap(long(b.date))}, ${inDays(b.date)}` : "Aucun jour choisi"}</span></div>${button}</div>`;
    }).join("")}</div>`;
  }

  _reglages(a, bins) {
    return bins.map((b) => {
      const open = this._edit === b.id;
      return `<div class="item"><button class="top" data-do="edit" data-arg="${b.id}" aria-expanded="${open}">${icon(b)}<span class="who"><b>${esc(b.name)}</b><span>${this._rhythm(b)}</span></span>${CHEVRON}</button>${open ? this._editor(b) : ""}</div>`;
    }).join("") + `<button class="ghost" data-do="add_bin">Ajouter un bac</button>${this._reminders(a)}`;
  }

  // Essai des rappels ; les réglages eux-mêmes sont dans l'intégration.
  _reminders(a) {
    return `<div class="item"><button class="top" data-do="reminders" aria-expanded="${!!this._more}"><span class="who"><b>Rappels</b><span>${a.phones ? `${a.phones} ${a.phones > 1 ? "téléphones prévenus" : "téléphone prévenu"}` : "Aucun téléphone choisi"}</span></span>${CHEVRON}</button>${!this._more ? "" : `
      <button class="ghost" data-do="test_notification">Envoyer une notification de test</button>${a.critical ? '<button class="ghost" data-do="test_critical">Tester l\'alerte critique (sonne fort)</button>' : ""}
      ${this._hass.user?.is_admin === false ? "" : '<button class="link" data-do="settings">Téléphones, heures, textes et icône</button>'}`}</div>`;
  }

  _editor(b) {
    const set = (key, entries, on) => entries.map(([v, l, full]) => `<button data-do="${on ? "toggle" : "set"}" data-key="${key}" data-arg="${v}" aria-pressed="${on ? b[key].includes(v) : b[key] === v}"${full ? ` aria-label="${full}"` : ""}>${l}</button>`).join("");
    const select = (key, options) => `<select data-set="${key}">${Object.entries(options).map(([k, l]) => `<option value="${k}"${b[key] === k ? " selected" : ""}>${l}</option>`).join("")}</select>`;
    const custom = !COLORS[b.color.toLowerCase()];
    return `<label class="field"><span class="lab">Nom</span><input class="txt" data-set="name" maxlength="40" value="${esc(b.name)}"></label>
      <div class="field"><span class="lab">Couleur</span><div class="sw">${Object.entries(COLORS).map(([c, l]) => `<button data-do="set" data-key="color" data-arg="${c}" aria-label="${l}" aria-pressed="${b.color.toLowerCase() === c}" style="background:${c}"></button>`).join("")}<input type="color" data-set="color" aria-label="Autre couleur" value="${color(b.color)}"${custom ? ' style="outline:2px solid var(--ink)"' : ""}></div></div>
      <label class="field"><span class="lab">Contenu</span>${select("kind", KINDS)}</label>
      <div class="field"><span class="lab">Jours de passage</span><div class="set">${set("weekdays", DAYS.map((d, i) => [i, d[0].toUpperCase(), d]), true)}</div></div>
      <div class="field"><span class="lab">Toutes les… semaines</span><div class="set">${set("interval", [1, 2, 3, 4].map((n) => [n, n]))}</div></div>
      ${b.interval > 1 ? `<label class="field"><span class="lab">Une date de passage connue, pour caler les semaines</span><input class="txt" type="date" data-set="anchor" value="${esc(b.anchor)}"></label>` : ""}
      <label class="field"><span class="lab">Si le jour est férié</span>${select("holidays", HOLIDAYS)}</label>
      <div class="field"><span class="lab">Mois de passage (aucun coché : toute l'année)</span><div class="set months">${set("months", MONTHS.map((m, i) => [i + 1, m]), true)}</div></div>
      <label class="check"><span>Rappels sur le téléphone</span><input type="checkbox" data-set="notify"${b.notify ? " checked" : ""}></label>
      <button class="link" data-do="delete_bin" data-arg="${b.id}">${this._confirm === b.id ? "Confirmer la suppression" : "Supprimer ce bac"}</button>`;
  }

  _planning(a, bins) {
    const by = Object.fromEntries(bins.map((b) => [b.id, b]));
    const list = a.upcoming.filter((o) => by[o.bin]).slice(0, 8);
    const lines = list.map((o) => {
      const b = by[o.bin];
      const id = `${o.bin}|${o.planned}`;
      const open = this._line === id;
      const gone = o.why === "annulee";
      const out = b.out_at && b.date === o.date;
      const d = local(o.date);
      const edit = !open ? "" : `<div class="edit">${gone ? "" : `${picker(id, "Déplacer cette collecte au", o.date)}`}
        <div class="row">${o.why === "ferie" || o.why === "a_confirmer" ? `<button class="ghost" data-do="keep" data-arg="${id}">Garder le ${long(o.planned)}</button>` : ""}${gone || o.why === "deplacee" ? `<button class="ghost" data-do="restore_date" data-arg="${id}">Rétablir</button>` : ""}${gone ? "" : `<button class="ghost" data-do="cancel_date" data-arg="${id}">Pas de collecte</button>`}</div></div>`;
      return `<li class="${gone ? "gone" : ""}"><time datetime="${o.date}"><b>${d.getDate()} ${MONTHS[d.getMonth()]}</b><small>${near(o.date) ?? dayName(o.date)}</small></time><span class="dot" style="background:${color(b.color)}"></span>
        <button class="line" data-do="line" data-arg="${id}" aria-expanded="${open}"><b>${esc(b.name)}</b>${out ? "<p>Déjà dehors</p>" : ""}${o.reason ? `<p>${esc(o.reason)}</p>` : ""}</button>${edit}</li>`;
    }).join("");
    // Le camion n'est pas venu : la dernière collecte d'un bac peut être reportée.
    const past = bins.filter((b) => a.last?.[b.id] && daysTo(a.last[b.id].date) > -8).map((b) => ({ b, ...a.last[b.id] })).sort((x, y) => x.date.localeCompare(y.date)).map((j) => {
      const id = `${j.b.id}|${j.planned}`;
      const open = this._line === id;
      const d = local(j.date);
      return `<li class="past"><time datetime="${j.date}"><b>${d.getDate()} ${MONTHS[d.getMonth()]}</b><small>${near(j.date) ?? dayName(j.date)}</small></time><span class="dot" style="background:${color(j.b.color)}"></span>
        <button class="line" data-do="line" data-arg="${id}" aria-expanded="${open}"><b>${esc(j.b.name)}</b><p>Passée. Le camion n'est pas venu ?</p></button>${open ? `<div class="edit">${picker(id, "Nouvelle date de passage", new Date().toLocaleDateString("sv-SE"))}</div>` : ""}</li>`;
    }).join("");
    const add = this._adding ? `<div class="item"><label class="field"><span class="lab">Bac</span><select id="newbin">${bins.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</select></label><label class="field"><span class="lab">Date</span><input class="txt" type="date" id="newday"></label><div class="row"><button class="ghost" data-do="adding">Fermer</button><button class="ghost" data-do="add_date">Ajouter</button></div></div>`
      : '<button class="ghost" data-do="adding">Ajouter une collecte exceptionnelle</button>';
    return `${lines ? `<ol>${past}${lines}</ol><p class="note">Touche une collecte pour la déplacer ou l'annuler.</p>` : '<p class="note">Aucune collecte dans les six prochaines semaines.</p>'}${bins.length ? add : ""}`;
  }
}

if (!customElements.get("poubelles-card")) {
  customElements.define("poubelles-card", PoubellesCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "poubelles-card", name: "Poubelles", description: "Bacs à sortir, planning des collectes", preview: true });
  console.info(`poubelles-card ${VERSION}`);
}
