(() => {
  const style = document.createElement("style");
  style.textContent = `
    :root[data-theme="light"]{--bg:#F3F6F4;--panel:#fff;--panel2:#edf2ef;--line:#d7e1dc;--text:#10251F;--muted:#60736a;--gold:#9A6D0A;--green:#0F6B53;--red:#b53939;--shadow:0 12px 30px #10251f12}
    :root[data-theme="dark"]{--bg:#0C1B17;--panel:#12231e;--panel2:#172b25;--line:#29443a;--text:#E6F0EB;--muted:#9db3a8;--gold:#E3B54A;--green:#4CC39F;--red:#f07c78}
    :root[data-theme="light"] body{background:var(--bg);color:var(--text)}
    :root[data-theme="light"] .btn.primary{background:#0F6B53;color:#fff;border-color:#0F6B53}
    :root[data-theme="dark"] .btn.primary{background:#4CC39F;color:#0C1B17;border-color:#4CC39F}
    :root[data-theme="light"] .age-auth-bar{background:#fff;color:#10251F;border-color:#d7e1dc}
    :root[data-theme="light"] .age-auth-bar button.secondary{color:#0F6B53;border-color:#0F6B53}
    :root[data-theme="light"] .card,:root[data-theme="light"] .asset-card{background:var(--panel);color:var(--text)}
    :root[data-theme="light"] .market-status,:root[data-theme="light"] .report,:root[data-theme="light"] dialog{background:var(--panel);color:var(--text)}
    :root[data-theme="light"] .tab.active{background:#dcebe4;color:#0F6B53;border-color:#a9cbb9}
    :root[data-theme="light"] .field,:root[data-theme="light"] .formgrid input,:root[data-theme="light"] .formgrid select,:root[data-theme="light"] .formgrid textarea,:root[data-theme="light"] .settings-table input{background:#fff;color:var(--text)}
    :root[data-theme="light"] th{background:#e5eee9;color:#10251F}
    :root[data-theme="light"] td{border-color:#e1e9e5}
    :root[data-theme="light"] tbody tr:hover{background:#edf5f0}
    :root[data-theme="light"] .ayarbox,:root[data-theme="light"] .asset-convert>div{background:#edf4f0;border-color:#cddbd3}
    :root[data-theme="light"] .bartrack{background:#dce7e1}
    :root[data-theme="light"] .tag{background:#e8eee9;color:#52655b}
    :root[data-theme="light"] .tag.warn{background:#fff0ce;color:#7a5908}
    :root[data-theme="light"] .tag.good{background:#dcefe5;color:#0F6B53}
    .age-theme-toggle{display:inline-flex;gap:4px;padding:4px;border:1px solid var(--line);border-radius:11px;background:var(--panel)}
    .age-theme-toggle button{width:36px;height:34px;border:0;border-radius:8px;background:transparent;color:var(--muted);font-size:18px;line-height:1}
    .age-theme-toggle button[aria-pressed="true"]{background:var(--panel2);color:var(--gold)}
    @media(max-width:560px){.age-theme-toggle{margin-inline-start:auto}}
  `;
  document.head.append(style);
  const apply = mode => {
    document.documentElement.dataset.theme = mode;
    localStorage.setItem("ageTheme", mode);
    document.querySelectorAll(".age-theme-toggle button").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.theme === mode));
    });
  };
  const group = document.createElement("div");
  group.className = "age-theme-toggle";
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "انتخاب تم");
  group.innerHTML = '<button type="button" data-theme="light" aria-label="تم روشن" title="روشن">☀</button><button type="button" data-theme="dark" aria-label="تم تاریک" title="تاریک">☾</button>';
  group.addEventListener("click", event => {
    const button = event.target.closest("button[data-theme]");
    if (button) apply(button.dataset.theme);
  });
  const actions = document.querySelector(".head-actions");
  const reportButton = document.getElementById("addReport");
  if (actions && reportButton) actions.insertBefore(group, reportButton);
  else document.querySelector(".top")?.insertBefore(group, document.querySelector(".top a"));
  apply(localStorage.getItem("ageTheme") || "dark");
})();
