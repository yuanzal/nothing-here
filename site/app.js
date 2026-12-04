const KEY = "nothing-here-token";

function apiRoot() {
  return (window.NOTHING_HERE && window.NOTHING_HERE.api) || "";
}

function token() {
  return window.localStorage.getItem(KEY) || "";
}

function setToken(value) {
  if (value) {
    window.localStorage.setItem(KEY, value);
  } else {
    window.localStorage.removeItem(KEY);
  }
}

async function api(path, options) {
  const headers = Object.assign({ Accept: "application/json" }, (options && options.headers) || {});
  const current = token();
  if (current) {
    headers.Authorization = "Bearer " + current;
  }
  if (options && options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(apiRoot() + path, Object.assign({}, options, { headers }));
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch (err) {
    data = { detail: text };
  }
  if (!response.ok) {
    const detail = data && data.detail;
    throw new Error(typeof detail === "string" ? detail : "请求失败");
  }
  return data;
}

function mark() {
  return `<svg class="mark" viewBox="0 0 64 64" aria-hidden="true">
    <rect x="4" y="4" width="56" height="56" rx="12" fill="#1C1C1C"/>
    <text x="32" y="43" text-anchor="middle" fill="#F5F5F5" font-family="Helvetica, Arial, sans-serif" font-size="28" font-weight="600">N</text>
  </svg>`;
}

function header(active) {
  const logged = Boolean(token());
  const account = logged ? "账号" : "登录";
  const accountHref = logged ? "account.html" : "login.html";
  return `<header class="top">
    <a class="brand" href="index.html">${mark()}<span>Nothing Here</span></a>
    <nav>
      <a href="index.html"${active === "home" ? ' aria-current="page"' : ""}>首页</a>
      <a href="${accountHref}"${active === "account" || active === "login" ? ' aria-current="page"' : ""}>${account}</a>
      ${logged ? "" : `<a href="register.html"${active === "register" ? ' aria-current="page"' : ""}>注册</a>`}
      <a class="download" href="${window.NOTHING_HERE.download}">下载</a>
    </nav>
  </header>`;
}

function footer() {
  return `<footer class="foot">
    <span>MIT</span>
    <a href="${window.NOTHING_HERE.repo}">源码</a>
  </footer>`;
}

function mountChrome(active) {
  document.body.insertAdjacentHTML("afterbegin", header(active));
  document.body.insertAdjacentHTML("beforeend", footer());
}
