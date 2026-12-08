const app = document.querySelector("#app");
const dialog = document.querySelector("#sms-dialog");
const receiptDialog = document.querySelector("#receipt-dialog");
const toast = document.querySelector("#toast");
const paths = {
  scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.1 8.1 20 20M14 14l6-6M8.1 15.9 12 12M3 3l1 1"/>',
  home: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/><path d="M9 21v-8h6v8"/>',
  users: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2m3-6a4 4 0 0 1 3 4v2m-5-15a3 3 0 0 1 0 6"/>',
  orders: '<rect x="5" y="5" width="14" height="16" rx="2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="M9 12h6m-6 4h5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 5 5"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  message: '<path d="M4 5h16v12H9l-5 4z"/><path d="M8 9h8m-8 4h5"/>',
  print: '<path d="M7 8V3h10v5M7 17H4V8h16v9h-3M7 14h10v7H7zM17 11h.01"/>',
  ruler: '<path d="m3 16 13-13 5 5L8 21zM7 12l2 2m2-6 2 2m2-6 2 2"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]}</svg>`;
const measureGroups = [
  ["Measurements", "ناپ", [
    ["kameezLambai", "Kameez length", "قمیض لمبائی"],
    ["tera", "Shoulder", "تیرا"],
    ["bazoo", "Sleeve", "بازو"],
    ["chathi", "Chest", "چھاتی"],
    ["shirtWidth", "Kameez width", "چوڑائی"],
    ["shalwarLambai", "Shalwar length", "شلوار لمبائی"],
    ["pancha", "Ankle opening", "پائنچہ"],
  ]],
  ["Stitching details", "سلائی کی تفصیل", [
    ["collarPattaType", "Collar / band", "کالر / بین", [
      ["collar", "Collar", "کالر"], ["band", "Band", "بین"],
    ]],
    ["collarPattaSize", "Size", "سائز"],
    ["cuffStyle", "Cuff / plain sleeve", "کف / آستین سادہ", [
      ["cuff", "Cuff", "کف ہے"], ["plainSleeve", "Plain sleeve", "آستین سادہ ہے"],
    ]],
    ["kafSize", "Cuff / plain sleeve measurement", "کف / آستین سادہ کا ناپ"],
    ["frontPocket", "Front pocket", "فرنٹ جیب", [
      ["yes", "Yes", "ہاں"], ["no", "No", "نہیں"],
    ]],
    ["frontPocketSize", "Front pocket size", "فرنٹ جیب کا سائز"],
    ["sidePockets", "Side pockets", "سائیڈ جیب", [
      ["1", "1", "۱"], ["2", "2", "۲"],
    ]],
    ["hemShape", "Hem shape", "دامن", [
      ["round", "Round", "گول"], ["square", "Square", "چورس"],
    ]],
    ["buttonType", "Button type", "بٹن کی قسم", [
      ["ring", "Ring button", "رِنگ بٹن"], ["buttonhole", "Kaaj button", "کاج بٹن"],
      ["forpart", "Forpart button", "فور پارٹ بٹن"],
    ]],
  ]],
];
const measureFields = measureGroups.flatMap(group => group[2]);
const nav = [
  ["home", "home", "Home", "گھر"], ["customers", "users", "Customers", "گاہک"], ["orders", "orders", "Orders", "آرڈر"],
];
let lang = localStorage.getItem("darzi-language") || "ur";
let state = {customers: [], orders: [], autoSms: false};
let page = "home";
let editing = null;
let orderDefault = false;
let filter = "all";
const search = {name: "", number: ""};
let error = false;
let loading = true;
let signedIn = null;
let signingUp = false;
let toastTimer;
const tr = (en, ur) => lang === "ur" ? ur : en;
const safe = value => String(value ?? "").replace(/[&<>"']/g, char => (
  {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[char]
));
const dateText = value => value
  ? new Intl.DateTimeFormat(tr("en-PK", "ur-PK"), {day: "numeric", month: "short", timeZone: "UTC"}).format(new Date(value))
  : "";
const customerFor = order => state.customers.find(customer => customer.id === order.customer_id);
function splitHalf(value = "") {
  const half = /^(?:([0-9٠-٩۰-۹]+)\.50*|(?:([0-9٠-٩۰-۹]+)\s*)?(?:1\/2|½))$/.exec(value);
  return half ? {whole: half[1] ?? half[2] ?? "", half: true} : {whole: value, half: false};
}

function joinHalf(whole, half) {
  return half ? [whole, "1/2"].filter(Boolean).join(" ") : whole;
}

const collarSizeLabels = type => {
  if (type === "collar") return ["Collar size", "کالر کا سائز"];
  if (type === "band") return ["Band size", "بین کا سائز"];
  return ["Size", "سائز"];
};
const serial = id => String(id).padStart(3, "0");
const localPhone = phone => phone.startsWith("+92") ? "0" + phone.slice(3) : phone;
const smsLink = (phone, message) => `sms:${phone}${/iPhone|iPad|iPod/.test(navigator.userAgent) ? "&" : "?"}body=${encodeURIComponent(message)}`;

async function api(path, data) {
  const response = await fetch(path, data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
  });
  if (response.status === 401 && !["/api/login", "/api/signup"].includes(path)) {
    signedIn = false;
    state = {customers: [], orders: [], autoSms: false};
    editing = null;
    page = "home";
    if (dialog.open) dialog.close();
    dialog.replaceChildren();
    if (receiptDialog.open) receiptDialog.close();
    receiptDialog.replaceChildren();
    toast.hidden = true;
    render();
  }
  if (!response.ok) {
    throw new Error(String(response.status));
  }
  return response.json();
}

async function refresh() {
  try {
    state = await api("/api/state");
    signedIn = true;
    error = false;
  } catch {
    signedIn ??= false;
    error = true;
  }
  loading = false;
}

function notify(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4500);
}

function go(next) {
  page = next;
  search.name = "";
  search.number = "";
  if (next !== "orders") filter = "all";
  render();
  window.scrollTo({top: 0, behavior: "instant"});
}

function edit(customer, newOrder = false) {
  editing = customer;
  orderDefault = newOrder;
  go("form");
  document.querySelector("[name=name]").focus();
}

function navigation() {
  return nav.map(([route, symbol, en, ur]) => `
    <button data-page="${route}" class="nav-item ${page === route ? "active" : ""}" ${page === route ? 'aria-current="page"' : ""}>
      ${icon(symbol)}<span>${tr(en, ur)}</span>
    </button>`).join("");
}

function languageButton() {
  return `<button class="language" id="language" lang="${tr("ur", "en")}">${tr("اردو", "English")}</button>`;
}

function loginScreen() {
  const action = signingUp ? tr("Create account", "اکاؤنٹ بنائیں") : tr("Log in", "لاگ اِن");
  return `<main class="login-page" aria-labelledby="login-title">
    <section class="login-card">
      <div class="login-cover"><span class="brand-icon">${icon("scissors")}</span>${languageButton()}</div>
      <div class="login-body">
        <h1 id="login-title" lang="en" dir="ltr">Jalal Tailors</h1>
        <form id="login-form">
          <label>${tr("Username", "یوزر نیم")}
            <input name="username" autocomplete="username" required minlength="3" maxlength="32" pattern="[A-Za-z0-9_.\\-]+" dir="ltr" autocapitalize="none" spellcheck="false">
          </label>
          <label>${tr("Password", "پاس ورڈ")}
            <input type="password" name="password" autocomplete="${signingUp ? "new-password" : "current-password"}" ${signingUp ? 'minlength="8"' : ""} required maxlength="256" dir="ltr">
          </label>
          ${signingUp ? `<label>${tr("Confirm password", "پاس ورڈ دوبارہ لکھیں")}
            <input type="password" name="confirm" autocomplete="new-password" required maxlength="256" dir="ltr">
          </label>
          <p class="auth-hint">${tr("Use 3–32 letters, numbers, dots, hyphens or underscores for your username and at least 8 characters for your password.", "یوزر نیم میں ۳ سے ۳۲ انگریزی حروف، اعداد، نقطہ، ہائفن یا انڈر اسکور استعمال کریں۔ پاس ورڈ کم از کم ۸ حروف کا رکھیں۔")}</p>` : ""}
          <p id="login-error" role="alert" hidden></p>
          <button type="submit" class="button primary">${action}</button>
          <button type="button" class="text-button auth-toggle" id="auth-toggle">${signingUp
            ? tr("Already have an account? Log in", "پہلے سے اکاؤنٹ ہے؟ لاگ اِن کریں")
            : tr("Create an account", "نیا اکاؤنٹ بنائیں")}</button>
        </form>
      </div>
    </section>
  </main>`;
}

function render() {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ur" ? "rtl" : "ltr";
  if (!signedIn) {
    app.innerHTML = signedIn === null
      ? `<main class="login-page" role="status">${tr("Loading…", "کھل رہا ہے…")}</main>`
      : loginScreen();
    return;
  }
  app.innerHTML = `
    <aside class="sidebar">
      <button class="brand" data-page="home"><span class="brand-icon">${icon("scissors")}</span>
        <strong lang="en" dir="ltr">Jalal Tailors</strong>
      </button>
      <nav aria-label="${tr("Main navigation", "مینو")}">${navigation()}</nav>
    </aside>
    <div class="workspace">
      <header class="topbar">
        <button class="brand mobile-brand" data-page="home"><span class="brand-icon">${icon("scissors")}</span><strong lang="en" dir="ltr">Jalal Tailors</strong></button>
        <span class="breadcrumb"><strong>${pageTitle()}</strong></span>
        <div class="account-actions">
          ${languageButton()}
          <button class="language logout" id="logout">${tr("Log out", "لاگ آؤٹ")}</button>
        </div>
      </header>
      <main>${page === "home" ? home() : page === "form" ? form() : listing()}</main>
    </div>
    <nav class="bottom-nav" aria-label="${tr("Main navigation", "مینو")}">${navigation()}</nav>`;
}

function pageTitle() {
  const current = nav.find(item => item[0] === page);
  return current ? tr(current[2], current[3]) : tr("Measurements", "ناپ");
}

function home() {
  const pending = state.orders.filter(order => order.status === "pending").length;
  return `
    <section class="hero">
      <div class="hero-copy">
        <h1><bdi lang="en">Jalal Tailors</bdi></h1>
        <p>${tr("Save measurements, track orders, and let customers know when their clothes are ready.", "ناپ محفوظ کریں، آرڈر دیکھیں اور کپڑے تیار ہوں تو گاہک کو بتائیں۔")}</p>
        <button class="button hero-button" data-new>${icon("plus")} ${tr("New measurement", "نیا ناپ")}</button>
      </div>
    </section>
    <section class="stats" aria-label="${tr("Shop summary", "دکان کا خلاصہ")}">
      ${stat("users", state.customers.length, tr("Customers", "گاہک"), "customers", "mint")}
      ${stat("clock", pending, tr("In progress", "زیرِ کام"), "orders", "sand", "pending")}
      ${stat("check", state.orders.length - pending, tr("Ready for pickup", "تیار کپڑے"), "orders", "sky", "ready")}
    </section>
    <section class="activity">
      <div class="section-head"><div><h2>${tr("Recent orders", "حالیہ آرڈر")}</h2>
        <p>${tr("See what’s being stitched and what’s ready.", "دیکھیں کون سے کپڑے سل رہے ہیں اور کون سے تیار ہیں۔")}</p></div>
        <button class="text-button" data-page="orders">${tr("All orders", "تمام آرڈر")} ${icon("arrow")}</button>
      </div>
      <div class="records">${loading || error ? empty("orders") : state.orders.length ? state.orders.slice(0, 5).map(orderRow).join("") : empty("orders", true)}</div>
    </section>`;
}

function stat(symbol, count, label, route, color, status = "all") {
  return `<button class="stat" data-page="${route}" data-filter="${status}">
    <span class="stat-icon ${color}">${icon(symbol)}</span>
    <span class="stat-copy"><strong>${loading || error ? "–" : count}</strong><span>${label}</span></span>
    <span class="stat-arrow">${icon("arrow")}</span>
  </button>`;
}

function empty(type, onHome = false) {
  const title = loading ? tr("Loading…", "کھل رہا ہے…") : error
    ? tr("Couldn’t load your records", "ریکارڈ نہیں کھل سکا")
    : type === "orders" ? tr("No orders yet", "کوئی آرڈر نہیں") : tr("No customers yet", "کوئی گاہک نہیں");
  return `<div class="empty">
    <div class="empty-icon">${icon(type === "orders" ? "orders" : "users")}</div>
    <h3>${title}</h3>
    ${error ? `<button class="text-button" data-retry>${tr("Try again", "دوبارہ کوشش کریں")}</button>` : ""}
    ${onHome && !error && !loading ? `<p>${tr("Take a measurement and save it with a new order.", "ناپ لیں اور نئے آرڈر کے ساتھ محفوظ کریں۔")}</p>
      <button class="text-button" data-new>${icon("plus")} ${tr("Add first measurement", "پہلا ناپ شامل کریں")}</button>` : ""}
  </div>`;
}

function orderRow(order) {
  const customer = customerFor(order);
  const ready = order.status === "ready";
  const labels = {
    manual: tr("SMS to send", "پیغام بھیجیں"),
    queued: tr("SMS queued", "پیغام بھیجنے کی قطار میں"),
    failed: tr("SMS rejected", "پیغام قبول نہیں ہوا"),
    unknown: tr("SMS status unknown", "پیغام کی حالت معلوم نہیں"),
    sending: tr("SMS status pending", "پیغام کی حالت زیرِ انتظار"),
  };
  return `<article class="record">
    <span class="avatar" aria-hidden="true">${icon("orders")}</span>
    <div class="record-copy"><strong><bdi>${safe(customer?.name)}</bdi></strong>
      <small>#${order.id} · ${order.due ? tr("Due", "تاریخ") + " " + dateText(order.due) : dateText(order.created_at)}${ready ? " · " + (labels[order.sms] || "") : ""}</small>
    </div>
    <button class="button secondary small" data-receipt="${order.id}">${icon("print")} ${tr("Slip", "پرچی")}</button>
    <span class="badge ${ready ? "ready" : ""}">${ready ? tr("Ready", "تیار") : tr("In progress", "زیرِ کام")}</span>
    ${ready
      ? (["manual", "failed"].includes(order.sms) ? `<button class="button secondary small" data-sms="${order.id}">${icon("message")} ${tr("SMS", "پیغام")}</button>` : "")
      : `<button class="button secondary small" data-ready="${order.id}">${icon("check")} ${tr("Mark ready", "تیار ہوگیا")}</button>`}
  </article>`;
}

function customerRow(customer) {
  return `<article class="record"><span class="avatar">${icon("users")}</span>
    <div class="record-copy"><strong><bdi>${safe(customer.name)}</bdi></strong>
      <small><bdi>${safe(localPhone(customer.phone))}</bdi> · <bdi>${serial(customer.serial_no)}</bdi></small></div>
    <div class="record-actions">
      <button class="button secondary small" data-edit="${customer.id}">${icon("ruler")} ${tr("Edit measurements", "ناپ بدلیں")}</button>
      <button class="button secondary small" data-print-customer="${customer.id}">${icon("print")} ${tr("Print measurements", "ناپ پرنٹ کریں")}</button>
      <button class="button primary small" data-order="${customer.id}">${icon("plus")} ${tr("New order", "نیا آرڈر")}</button>
    </div>
  </article>`;
}

function results() {
  if (error || loading) return empty(page);
  const name = search.name.trim().toLocaleLowerCase().replace(/\s+/g, " ");
  const number = search.number.trim().toLowerCase().replace(/[٠-٩۰-۹]/g, digit => String(digit.charCodeAt(0) % 16));
  const mobileDigits = /^[+\d ()-]+$/.test(number) ? number.replace(/\D/g, "") : "";
  const serialDigits = /^(?:n-)?\d+$/.test(number) ? number.replace(/^n-/, "").replace(/^0+(?=\d)/, "") : "";
  const matches = customer => customer &&
    customer.name.toLocaleLowerCase().replace(/\s+/g, " ").includes(name) &&
    (!number || String(customer.serial_no) === serialDigits || (mobileDigits && (
      customer.phone.slice(1).includes(mobileDigits) || localPhone(customer.phone).includes(mobileDigits)
    )));
  const rows = page === "customers"
    ? state.customers.filter(matches).map(customerRow)
    : state.orders.filter(order => (filter === "all" || order.status === filter) && matches(customerFor(order))).map(orderRow);
  if (rows.length) return rows.join("");
  return search.name.trim() || search.number.trim() || filter !== "all" ? `<div class="empty"><h3>${tr("No matching records", "کوئی ریکارڈ نہیں ملا")}</h3></div>` : empty(page);
}

function listing() {
  return `<section class="list-page">
    <div class="section-head"><div><h1>${pageTitle()}</h1><p>${page === "customers"
      ? tr("Find saved measurements or start a repeat order.", "محفوظ ناپ دیکھیں یا دوبارہ آرڈر بنائیں۔")
      : tr("Manage stitching and notify customers when clothes are ready.", "سلائی کے آرڈر دیکھیں اور کپڑے تیار ہوں تو بتائیں۔")}</p></div>
      <button class="button primary" data-new>${icon("plus")} ${tr("New measurement", "نیا ناپ")}</button>
    </div>
    <div class="search-fields">
      <label class="search">${icon("search")}
        <input type="search" data-search="name" aria-label="${tr("Search by name", "نام سے تلاش کریں")}" placeholder="${tr("Search by name", "نام سے تلاش کریں")}" value="${safe(search.name)}">
      </label>
      <label class="search">${icon("search")}
        <input type="search" data-search="number" aria-label="${tr("Search by mobile or serial number", "موبائل یا سیریل نمبر سے تلاش کریں")}" placeholder="${tr("Mobile or serial number", "موبائل یا سیریل نمبر")}" value="${safe(search.number)}">
      </label>
    </div>
    ${page === "orders" ? `<div class="filters">${[
      ["all", "All", "تمام"], ["pending", "In progress", "زیرِ کام"], ["ready", "Ready", "تیار"],
    ].map(([value, en, ur]) => `<button data-status="${value}" class="${filter === value ? "selected" : ""}" aria-pressed="${filter === value}">${tr(en, ur)}</button>`).join("")}</div>` : ""}
    <div class="records" id="results">${results()}</div>
  </section>`;
}

function form() {
  const field = ([key, en, ur, options]) => {
    const value = editing?.measurements[key] ?? "";
    if (!Array.isArray(options)) {
      const type = editing?.measurements.collarPattaType;
      const collarSize = key === "collarPattaSize";
      const pocketSize = key === "frontPocketSize";
      const label = collarSize ? tr(...collarSizeLabels(type)) : tr(en, ur);
      const {whole, half} = splitHalf(value);
      const attributes = collarSize
        ? `data-collar-size ${type ? "" : "hidden"}`
        : pocketSize ? `data-pocket-size ${editing?.measurements.frontPocket === "yes" ? "" : "hidden"}` : "";
      return `<div class="size-field" ${attributes}>
        <label for="size-${key}" class="size-label">${label}</label>
        <div class="size-control">
          <input id="size-${key}" name="${key}" inputmode="decimal" maxlength="60" placeholder="—" value="${safe(whole)}" data-size>
          <label class="half-choice">
            <input type="checkbox" name="${key}Half" data-half ${half ? "checked" : ""} ${whole && !/^[0-9٠-٩۰-۹]+$/.test(whole) ? "disabled" : ""}
              aria-label="${tr("Add half an inch", "آدھا انچ شامل کریں")} · ${label}">
            <span aria-hidden="true" dir="ltr">1/2</span>
          </label>
        </div>
      </div>`;
    }
    if (key === "cuffStyle") {
      return `<fieldset class="cuff-choice">
        <legend>${tr(en, ur)}</legend>
        ${options.map(([option, labelEn, labelUr]) => `<label class="cuff-option">
          <input type="radio" name="${key}" value="${option}" ${option === value ? "checked" : ""}>
          <span>${tr(labelEn, labelUr)}</span>
        </label>`).join("")}
      </fieldset>`;
    }
    const choices = value && !options.some(([option]) => option === value)
      ? [[value, value, value], ...options]
      : options;
    return `<label>${tr(en, ur)}<select name="${key}">
      <option value="">—</option>
      ${choices.map(([option, labelEn, labelUr]) => `<option value="${safe(option)}" ${option === value ? "selected" : ""}>${safe(tr(labelEn, labelUr))}</option>`).join("")}
    </select></label>`;
  };
  const group = ([en, ur, fields]) => {
    const pairedSizes = {collarPattaType: "collarPattaSize", cuffStyle: "kafSize", frontPocket: "frontPocketSize"};
    const inputs = fields.filter(([key]) => !Object.values(pairedSizes).includes(key)).map(spec => {
      const size = fields.find(([key]) => key === pairedSizes[spec[0]]);
      if (!size) return field(spec);
      const layout = spec[0] === "collarPattaType" ? "collar-row" : "measurement-pair";
      return `<div class="${layout}">${field(spec)}${field(size)}</div>`;
    });
    return `<section class="form-card"><h2>${icon("ruler")} ${tr(en, ur)}</h2>
      <div class="form-grid measurements">${inputs.join("")}</div></section>`;
  };
  return `<section class="form-page">
    <button class="text-button back" data-page="${editing ? "customers" : "home"}">${icon("arrow")} ${tr("Back", "واپس")}</button>
    <h1>${editing ? (orderDefault ? tr("New order", "نیا آرڈر") : tr("Saved measurements", "محفوظ ناپ")) : tr("New measurement", "نیا ناپ")}</h1>
    <form id="measurement-form">
      <section class="form-card"><h2>${icon("users")} ${tr("Customer details", "گاہک کی تفصیل")}</h2>
        ${editing ? `<p class="form-serial">${tr("Serial number", "سیریل نمبر")} <bdi>${serial(editing.serial_no)}</bdi></p>` : ""}
        <div class="form-grid">
          <label>${tr("Full name", "پورا نام")}<input name="name" maxlength="100" autocomplete="off" required value="${safe(editing?.name)}"></label>
          <label>${tr("Mobile number", "موبائل نمبر")}<input name="phone" type="tel" dir="ltr" placeholder="03XX XXXXXXX" maxlength="25" autocomplete="off" required value="${safe(editing?.phone)}"></label>
        </div>
      </section>
      <p class="form-hint">${tr("Measurements in inches. Fill in the boxes you need.", "ناپ انچ میں لکھیں۔ صرف ضروری خانے بھریں۔")}</p>
      <div class="measure-sections">${measureGroups.map(group).join("")}</div>
      <section class="form-card">
        <label>${tr("Notes", "مزید تفصیل")}<textarea name="notes" maxlength="500" rows="2">${safe(editing?.notes)}</textarea></label>
        <label class="checkbox"><input type="checkbox" name="newOrder" ${orderDefault ? "checked" : ""}> ${tr("Add a stitching order", "سلائی کا آرڈر بنائیں")}</label>
        <fieldset class="form-grid order-details" data-order-details ${orderDefault ? "" : "hidden disabled"}>
          <label>${tr("Pickup date", "واپسی تاریخ")}<input name="due" type="date"></label>
          <label>${tr("Number of suits", "سوٹوں کی تعداد")}<input name="quantity" type="number" inputmode="numeric" min="1" max="999999999" step="1" required value="1"></label>
          <label>${tr("Price (Rs.)", "قیمت (روپے)")}<input name="price" type="number" inputmode="numeric" min="0" max="999999999" step="1"></label>
        </fieldset>
      </section>
      <p id="form-error" role="alert" hidden></p>
      <div class="save-actions">
        <button class="button primary save" type="submit">${icon("check")} ${tr("Save measurements", "ناپ محفوظ کریں")}</button>
        <button class="button secondary save" type="submit" value="print">${icon("print")} ${tr("Save & print", "محفوظ کریں اور پرنٹ کریں")}</button>
      </div>
    </form>
  </section>`;
}

async function load() {
  await refresh();
  if (!signedIn || page !== "form") render();
}

async function openOrderSlip(id) {
  const order = state.orders.find(order => order.id === id);
  if (!order) return;
  try {
    const {receipt} = await api(`/api/orders/${id}/receipt`);
    const customer = customerFor(order);
    if (customer) showSlip(receipt || customer, customer.serial_no, order);
  } catch {
    if (signedIn) notify(tr("Couldn’t open the slip. Try again.", "پرچی نہیں کھلی۔ دوبارہ کوشش کریں۔"));
  }
}

function showSlip(details, customerSerial, order = null) {
  const money = amount => amount == null ? "—" : `Rs. ${new Intl.NumberFormat("en-PK").format(amount)}`;
  const phone = localPhone(details.phone);
  const orderNumber = order && "JT-" + String(order.id).padStart(3, "0");
  const pair = (label, value) => `<div class="slip-pair"><span>${label}</span><bdi>${safe(value || "—")}</bdi></div>`;
  const header = title => `<header class="slip-header"><strong lang="en" dir="ltr">JALAL TAILORS</strong><h2>${title}</h2></header>`;
  const measurements = ([, , fields]) => fields.map(([key, , ur, options]) => {
    const value = details.measurements[key] ?? "";
    if (key === "frontPocketSize") {
      const pocket = details.measurements.frontPocket;
      if (pocket === "no" || (!pocket && !value)) return "";
    }
    const choice = Array.isArray(options) ? options.find(([option]) => option === value) : null;
    const label = key === "collarPattaSize" ? collarSizeLabels(details.measurements.collarPattaType)[1] : ur;
    if (Array.isArray(options)) return pair(label, choice?.[2] ?? value);
    const {whole, half} = splitHalf(value);
    return pair(label, joinHalf(whole, half));
  }).join("");
  const legacyPayment = order && details.advance != null
    ? pair("ایڈوانس", money(details.advance)) + pair("باقی رقم", money(details.price == null ? null : details.price - details.advance))
    : "";
  const legacyStitching = order
    ? [
        ["cuffStyle", "kafType", "کف کی قسم"],
        ["buttonType", "buttonColor", "بٹن / کاج کا رنگ"],
      ].filter(([key, oldKey]) => !details.measurements[key] && details.measurements[oldKey])
        .map(([, oldKey, label]) => {
          const value = details.measurements[oldKey];
          const cuffLabel = oldKey === "kafType" ? {pleated: "پلیٹ والا", plain: "بغیر پلیٹ"}[value] : null;
          return pair(label, cuffLabel ?? value);
        }).join("")
    : "";

  receiptDialog.innerHTML = `
    <div class="receipt-actions">
      <form method="dialog"><button class="button secondary">${tr("Close", "بند کریں")}</button></form>
      <button class="button primary" id="print-slip">${icon("print")} ${tr("Print slip", "پرچی پرنٹ کریں")}</button>
    </div>
    <article class="slip" lang="ur" dir="rtl">
      ${order ? `<section>
        <header class="slip-header slip-shop">
          <strong lang="en" dir="ltr">JALAL TAILORS</strong>
          <address class="slip-shop-details" lang="en" dir="ltr">
            <div class="slip-shop-location">Main Bazar Chinglai <span aria-hidden="true">·</span> Proprietor: Raza Ullah</div>
            <div class="slip-shop-contacts">
              <div>Raza Ullah <a href="tel:+923181522697">+92 318 1522697</a></div>
              <div>Jalal-ud-Din <a href="tel:+923139404262">+92 313 9404262</a></div>
            </div>
          </address>
          <h2>کسٹمر رسید</h2>
        </header>
        <div class="slip-name"><div>نام</div><strong><bdi>${safe(details.name)}</bdi></strong></div>
        <div class="slip-grid">
          ${pair("موبائل نمبر", phone)}${pair("آرڈر تاریخ", order.created_at)}
          ${pair("واپسی تاریخ", order.due)}${pair("قیمت", money(details.price))}
          ${pair("سوٹوں کی تعداد", details.quantity)}${pair("سیریل نمبر", serial(customerSerial))}
          ${legacyPayment}
        </div>
        <p class="slip-thanks">شکریہ! دوبارہ تشریف لائیے۔</p>
      </section>
      <div class="slip-cut">✂ یہاں سے کاٹیں ✂</div>` : ""}
      <section>
        ${header("سلائی کا ناپ")}
        <div class="slip-grid slip-order">
          ${pair("نام", details.name)}${pair("موبائل نمبر", phone)}
          ${pair("سیریل نمبر", serial(customerSerial))}
          ${order ? pair("آرڈر نمبر", orderNumber) + pair("سوٹوں کی تعداد", details.quantity) : ""}
        </div>
        <div class="slip-grid slip-measurements">
          <div>${measurements(measureGroups[0])}</div>
          <div>${measurements(measureGroups[1])}${legacyStitching}</div>
        </div>
        ${details.notes ? `<div class="slip-notes">${pair("مزید تفصیل", details.notes)}</div>` : ""}
      </section>
    </article>`;
  if (!receiptDialog.open) receiptDialog.showModal();
}

receiptDialog.addEventListener("click", event => {
  if (event.target.closest("#print-slip")) window.print();
});
receiptDialog.addEventListener("close", () => receiptDialog.replaceChildren());

function showSms(result) {
  if (!["manual", "failed"].includes(result.sms)) {
    notify(result.sms === "queued"
      ? tr("Clothes marked ready. SMS accepted by the provider.", "کپڑے تیار ہیں۔ پیغام بھیجنے کے لیے قبول ہوگیا۔")
      : tr("Clothes marked ready. Check SMS status with your provider.", "کپڑے تیار ہیں۔ پیغام کی حالت اپنی سروس سے دیکھیں۔"));
    return;
  }
  dialog.innerHTML = `<div class="empty-icon">${icon("message")}</div>
    <h2>${tr("Clothes are ready", "کپڑے تیار ہیں")}</h2>
    <p>${result.sms === "failed" ? tr("The SMS provider rejected this message. Send it from your phone.", "پیغام قبول نہیں ہوا۔ اپنے فون سے بھیجیں۔") : tr("Automatic SMS is off for this account. Open SMS on your phone or copy the message to send it yourself.", "اس اکاؤنٹ پر خودکار ایس ایم ایس بند ہے۔ فون پر ایس ایم ایس کھولیں یا پیغام کاپی کر کے خود بھیجیں۔")}</p>
    <p><bdi>${safe(result.phone)}</bdi></p>
    <blockquote><bdi>${safe(result.message)}</bdi></blockquote>
    <div class="dialog-actions"><form method="dialog"><button class="button secondary">${tr("Close", "بند کریں")}</button></form>
      <button class="button secondary" type="button" id="copy-sms">${tr("Copy message", "پیغام کاپی کریں")}</button>
      <a class="button primary" href="${safe(smsLink(result.phone, result.message))}">${icon("message")} ${tr("Open SMS", "پیغام کھولیں")}</a></div>`;
  const copy = dialog.querySelector("#copy-sms");
  copy.hidden = !navigator.clipboard;
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(result.message);
      copy.textContent = tr("Copied", "کاپی ہوگیا");
    } catch {
      copy.textContent = tr("Select the message to copy", "کاپی کرنے کے لیے پیغام منتخب کریں");
    }
  });
  dialog.showModal();
}

app.addEventListener("click", async event => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.id === "auth-toggle") {
    const username = document.querySelector("[name=username]").value;
    signingUp = !signingUp;
    render();
    const usernameField = document.querySelector("[name=username]");
    usernameField.value = username;
    usernameField.focus();
    return;
  }
  if (button.id === "language") {
    lang = tr("ur", "en");
    localStorage.setItem("darzi-language", lang);
    if (signedIn && page === "form") {
      const form = document.querySelector("#measurement-form");
      const current = Object.fromEntries(new FormData(form));
      for (const key of ["due", "price", "quantity"]) current[key] = form.elements[key].value;
      render();
      const updatedForm = document.querySelector("#measurement-form");
      const fields = updatedForm.elements;
      for (const [key, value] of Object.entries(current)) {
        if (key !== "newOrder" && !fields[key].matches?.("[data-half]")) fields[key].value = value;
      }
      for (const size of updatedForm.querySelectorAll("[data-size]")) {
        const half = syncHalfChoice(size);
        half.checked = !half.disabled && Object.hasOwn(current, half.name);
      }
      fields.newOrder.checked = Boolean(current.newOrder);
      toggleOrderDetails(Boolean(current.newOrder));
      updateCollarSize(fields.collarPattaType.value);
      updatePocketSize(fields.frontPocket.value);
    } else {
      const username = document.querySelector("#login-form [name=username]")?.value;
      render();
      if (username !== undefined) document.querySelector("#login-form [name=username]").value = username;
    }
    return;
  }
  if (button.id === "logout") {
    button.disabled = true;
    try {
      await api("/api/logout", {});
      location.reload();
    } catch {
      button.disabled = false;
      notify(tr("Couldn’t log out. Try again.", "لاگ آؤٹ نہیں ہوا۔ دوبارہ کوشش کریں۔"));
    }
    return;
  }
  if (button.dataset.page) {
    filter = button.dataset.filter || "all";
    go(button.dataset.page);
  }
  if ("new" in button.dataset) edit(null, true);
  if ("retry" in button.dataset) await load();
  if (button.dataset.status) {
    filter = button.dataset.status;
    render();
  }
  const customerId = Number(button.dataset.edit || button.dataset.order);
  if (customerId) edit(state.customers.find(customer => customer.id === customerId), Boolean(button.dataset.order));
  if (button.dataset.printCustomer) {
    const customer = state.customers.find(customer => customer.id === Number(button.dataset.printCustomer));
    if (customer) showSlip(customer, customer.serial_no);
  }
  if (button.dataset.receipt) await openOrderSlip(Number(button.dataset.receipt));
  if (button.dataset.sms) {
    const order = state.orders.find(order => order.id === Number(button.dataset.sms));
    if (order) showSms({sms: order.sms, phone: order.recipient, message: order.message});
  }
  if (button.dataset.ready) {
    button.disabled = true;
    try {
      const result = await api(`/api/orders/${button.dataset.ready}/ready`, {});
      await load();
      if (signedIn) showSms(result);
    } catch {
      if (!signedIn) return;
      button.disabled = false;
      notify(tr("Couldn’t update the order. Try again.", "آرڈر محفوظ نہیں ہوا۔ دوبارہ کوشش کریں۔"));
    }
  }
});

function toggleOrderDetails(visible) {
  const details = document.querySelector("[data-order-details]");
  details.hidden = !visible;
  details.disabled = !visible;
}

function updateCollarSize(type) {
  const size = document.querySelector("[data-collar-size]");
  size.hidden = !type;
  const label = tr(...collarSizeLabels(type));
  size.querySelector(".size-label").textContent = label;
  size.querySelector("[data-half]").setAttribute("aria-label", `${tr("Add half an inch", "آدھا انچ شامل کریں")} · ${label}`);
}

function updatePocketSize(choice) {
  document.querySelector("[data-pocket-size]").hidden = choice !== "yes";
}

function syncHalfChoice(size) {
  const half = size.closest(".size-field").querySelector("[data-half]");
  half.disabled = Boolean(size.value.trim()) && !/^[0-9٠-٩۰-۹]+$/.test(size.value.trim());
  if (half.disabled) half.checked = false;
  return half;
}

app.addEventListener("input", event => {
  const searchField = event.target.dataset.search;
  if (searchField) {
    search[searchField] = event.target.value;
    document.querySelector("#results").innerHTML = results();
  }
  if (event.target.name === "newOrder") toggleOrderDetails(event.target.checked);
  if (event.target.name === "collarPattaType") updateCollarSize(event.target.value);
  if (event.target.name === "frontPocket") updatePocketSize(event.target.value);
  if (event.target.hasAttribute("data-size")) syncHalfChoice(event.target);
});

async function submitLogin(event) {
  event.preventDefault();
  const form = event.target;
  const submit = event.submitter;
  const message = form.querySelector("#login-error");
  const {username, password, confirm} = form.elements;
  if (signingUp && password.value !== confirm.value) {
    message.textContent = tr("The passwords do not match.", "دونوں پاس ورڈ ایک جیسے لکھیں۔");
    message.hidden = false;
    return;
  }

  const toggle = form.querySelector("#auth-toggle");
  submit.disabled = toggle.disabled = true;
  message.hidden = true;
  try {
    const route = signingUp ? "/api/signup" : "/api/login";
    await api(route, {username: username.value, password: password.value});
    signingUp = false;
    await load();
    if (!signedIn) notify(tr("Couldn’t load your account. Try again.", "اکاؤنٹ نہیں کھلا۔ دوبارہ کوشش کریں۔"));
  } catch (err) {
    message.textContent = {
      "400": tr("Check your username and password.", "یوزر نیم اور پاس ورڈ چیک کریں۔"),
      "401": tr("Incorrect username or password.", "یوزر نیم یا پاس ورڈ درست نہیں ہے۔"),
      "409": tr("This username is already taken.", "یہ یوزر نیم پہلے سے استعمال میں ہے۔"),
      "429": tr("Try again in 30 seconds.", "۳۰ سیکنڈ بعد دوبارہ کوشش کریں۔"),
    }[err.message] || tr("Couldn’t continue. Try again.", "دوبارہ کوشش کریں۔");
    message.hidden = false;
    submit.disabled = toggle.disabled = false;
  }
}

app.addEventListener("submit", async event => {
  if (event.target.id === "login-form") {
    await submitLogin(event);
    return;
  }
  if (event.target.id !== "measurement-form") return;
  event.preventDefault();
  const values = new FormData(event.target);
  const input = {
    id: editing?.id, name: values.get("name"), phone: values.get("phone"),
    notes: values.get("notes"), due: values.get("due"), newOrder: values.has("newOrder"),
    price: values.get("price"), quantity: values.get("quantity"),
    measurements: Object.fromEntries(measureFields.map(([key, , , options]) => [
      key, Array.isArray(options) ? values.get(key) : joinHalf(values.get(key).trim(), values.has(key + "Half")),
    ])),
  };
  const submit = event.submitter;
  const buttons = event.target.querySelectorAll("[type=submit]");
  buttons.forEach(button => { button.disabled = true; });
  try {
    const {id, orderId} = await api("/api/customers", input);
    await refresh();
    if (!signedIn) return;
    go(input.newOrder ? "orders" : "customers");
    notify(tr("Measurements saved", "ناپ محفوظ ہوگئے"));
    if (orderId) await openOrderSlip(orderId);
    else if (submit.value === "print") {
      const customer = state.customers.find(customer => customer.id === id);
      if (customer) showSlip(customer, customer.serial_no);
    }
  } catch (err) {
    const formError = document.querySelector("#form-error");
    if (!formError || !event.target.isConnected) return;
    formError.textContent = err.message === "400"
      ? tr("Check the name, mobile number, date, quantity, and price.", "نام، موبائل نمبر، تاریخ، سوٹوں کی تعداد اور قیمت چیک کریں۔")
      : tr("Couldn’t save. Check your connection and try again.", "ناپ محفوظ نہیں ہوئے۔ دوبارہ کوشش کریں۔");
    formError.hidden = false;
    buttons.forEach(button => { button.disabled = false; });
  }
});

render();
load();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
