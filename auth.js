(() => {
  const configReady = () =>
    typeof window.AGE_SUPABASE_URL === "string" &&
    typeof window.AGE_SUPABASE_ANON_KEY === "string" &&
    window.AGE_SUPABASE_URL.startsWith("https://") &&
    window.AGE_SUPABASE_ANON_KEY.length > 20;

  const style = document.createElement("style");
  style.textContent = `
    body:not(.age-authenticated) .wrap{visibility:hidden}
    .age-auth-layer{position:fixed;inset:0;z-index:10000;display:grid;place-items:center;padding:20px;background:#0C1B17;color:#E6F0EB;font-family:Vazirmatn,Tahoma,sans-serif}
    .age-auth-card{width:min(420px,100%);padding:26px;border:1px solid #29443a;border-radius:18px;background:#12231e;box-shadow:0 18px 55px #0008}
    .age-auth-card h1{font-size:22px;margin:0 0 8px}.age-auth-card p{color:#9db3a8;font-size:13px;line-height:1.9}
    .age-auth-card label{display:grid;gap:6px;margin:14px 0;color:#9db3a8;font-size:12px}
    .age-auth-card input{width:100%;padding:11px;border:1px solid #29443a;border-radius:9px;background:#0C1B17;color:#E6F0EB;font:16px OpenMono,monospace}
    .age-auth-card button,.age-auth-bar button{border:0;border-radius:9px;background:#4CC39F;color:#0C1B17;padding:10px 14px;font:600 13px Vazirmatn,sans-serif;cursor:pointer}
    .age-auth-card button:disabled{opacity:.6;cursor:wait}.age-auth-error{color:#ffaaa4!important}.age-auth-note{font-size:11px!important}
    .age-auth-bar{position:relative;display:grid;grid-template-columns:36px minmax(0,max-content);grid-template-areas:"toggle email" "menu menu";align-items:center;gap:7px 9px;padding:0;border:0;background:transparent;color:var(--text,#E6F0EB);font:12px Vazirmatn,sans-serif;direction:ltr}
    .age-auth-bar--floating{position:fixed;z-index:1000;inset-block-start:12px;inset-inline-start:12px;padding:7px 10px;border:1px solid var(--line,#29443a);border-radius:12px;background:var(--panel,#12231e);box-shadow:0 8px 20px #0002}
    .age-account-toggle{grid-area:toggle;display:grid;place-items:center;width:36px;height:36px;padding:0!important;border:1px solid var(--line,#29443a)!important;border-radius:50%!important;background:var(--panel2,#172b25)!important;color:var(--muted,#9db3a8)!important}
    .age-account-toggle:hover{color:var(--red,#f07c78)!important}
    .age-account-toggle svg,.age-account-menu svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
    .age-account-email{grid-area:email;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:ltr}
    .age-account-menu{grid-area:menu;width:min(250px,calc(100vw - 32px));padding:6px;border:1px solid var(--line,#29443a);border-radius:12px;background:var(--panel,#12231e);box-shadow:0 12px 28px #0003;direction:rtl}
    .age-account-menu[hidden]{display:none}
    .age-account-menu button{display:flex;width:100%;align-items:center;gap:9px;padding:10px 11px;border:0;border-radius:8px;background:transparent;color:var(--text,#E6F0EB);font:500 13px Vazirmatn,sans-serif;text-align:right}
    .age-account-menu button:hover{background:var(--panel2,#172b25)}
    .age-account-menu button:disabled{opacity:.7;cursor:default}
    .age-auth-qr{display:block;width:190px;height:190px;max-width:100%;margin:12px auto;background:#fff;padding:8px;border-radius:8px}
    .age-auth-secret{direction:ltr;text-align:center;overflow-wrap:anywhere;font-family:OpenMono,monospace}
    @media(max-width:560px){.age-auth-bar{gap:7px}.age-account-email{max-width:min(44vw,180px)}.age-auth-bar--floating{inset-inline-start:8px;inset-block-start:8px}}
  `;
  document.head.append(style);

  const layer = document.createElement("div");
  layer.className = "age-auth-layer";
  layer.innerHTML = '<section class="age-auth-card" id="ageAuthCard" aria-live="polite"></section>';
  document.body.append(layer);
  const card = layer.querySelector("#ageAuthCard");
  let client;

  const renderMessage = (title, message, error = false) => {
    card.innerHTML = `<h1>${title}</h1><p class="${error ? "age-auth-error" : ""}">${message}</p>`;
  };
  const loadClient = () =>
    new Promise((resolve, reject) => {
      if (window.supabase?.createClient) return resolve();
      const script = document.createElement("script");
      script.src = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2";
      script.onload = resolve;
      script.onerror = () => reject(new Error("کتابخانهٔ Supabase بارگیری نشد."));
      document.head.append(script);
    });

  function showSignIn(error = "") {
    card.innerHTML = `
      <h1>ورود به AGE</h1>
      <p>با حسابی که در Supabase برای این سامانه ساخته شده وارد شوید.</p>
      ${error ? `<p class="age-auth-error">${error}</p>` : ""}
      <form id="ageSignIn">
        <label>ایمیل<input name="email" type="email" autocomplete="username" required></label>
        <label>گذرواژه<input name="password" type="password" autocomplete="current-password" required></label>
        <button type="submit">ورود</button>
      </form>
      <p class="age-auth-note">Google Authenticator از بخش «فعال‌سازی TOTP» پس از ورود به حساب متصل می‌شود.</p>`;
    card.querySelector("form").addEventListener("submit", async event => {
      event.preventDefault();
      const button = event.currentTarget.querySelector("button");
      button.disabled = true;
      const form = new FormData(event.currentTarget);
      const { data, error: signInError } = await client.auth.signInWithPassword({
        email: String(form.get("email")).trim(),
        password: String(form.get("password")),
      });
      if (signInError) {
        button.disabled = false;
        return showSignIn("ورود انجام نشد: " + signInError.message);
      }
      const result = await completeLogin(data.session);
      if (!result) button.disabled = false;
    });
  }

  async function completeLogin(session) {
    const { data: factors, error } = await client.auth.mfa.listFactors();
    if (error) {
      renderMessage("خطای احراز هویت", "بررسی عوامل دومرحله‌ای ممکن نشد: " + error.message, true);
      return false;
    }
    const verified = factors.totp?.find(factor => factor.status === "verified");
    if (verified) {
      const { data: assurance, error: assuranceError } = await client.auth.mfa.getAuthenticatorAssuranceLevel();
      if (assuranceError) {
        renderMessage("خطای احراز هویت", "بررسی سطح ورود دومرحله‌ای ممکن نشد: " + assuranceError.message, true);
        return false;
      }
      if (assurance.currentLevel === "aal2") {
        showApp(session, true);
        return true;
      }
      const { data: challenge, error: challengeError } = await client.auth.mfa.challenge({ factorId: verified.id });
      if (challengeError) {
        renderMessage("خطای احراز هویت", "درخواست کد دومرحله‌ای ناموفق بود: " + challengeError.message, true);
        return false;
      }
      return new Promise(resolve => {
        card.innerHTML = `
          <h1>تأیید دومرحله‌ای</h1>
          <p>کد جاری Google Authenticator را وارد کنید.</p>
          <form id="ageTotpVerify">
            <label>کد ۶ رقمی<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></label>
            <button type="submit">تأیید و ورود</button>
          </form>`;
        card.querySelector("form").addEventListener("submit", async event => {
          event.preventDefault();
          const button = event.currentTarget.querySelector("button");
          button.disabled = true;
          const code = String(new FormData(event.currentTarget).get("code")).trim();
          const { error: verifyError } = await client.auth.mfa.verify({
            factorId: verified.id,
            challengeId: challenge.id,
            code,
          });
          if (verifyError) {
            button.disabled = false;
            card.querySelector("p").textContent = "کد تأیید نشد؛ کد تازه را وارد کنید.";
            const input = card.querySelector("input");
            input.value = "";
            input.focus();
            return;
          }
          resolve(showApp(session, true));
        });
      });
    }
    showApp(session);
    return true;
  }

  function showApp(session, mfaEnabled = false) {
    layer.remove();
    document.body.classList.add("age-authenticated");
    const bar = document.createElement("aside");
    bar.className = "age-auth-bar";
    bar.innerHTML = `
      <button class="age-account-toggle" type="button" aria-label="باز کردن منوی حساب" aria-haspopup="menu" aria-expanded="false">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5m5 5H3"/><path d="M12 3h6a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3h-6"/></svg>
      </button>
      <span class="age-account-email"></span>
      <div class="age-account-menu" role="menu" hidden>
        <button type="button" data-account-action="totp" role="menuitem"><span>فعال‌سازی TOTP</span></button>
        <button type="button" data-account-action="logout" role="menuitem"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5m5 5H3"/><path d="M12 3h6a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3h-6"/></svg><span>خروج</span></button>
      </div>`;
    bar.querySelector(".age-account-email").textContent = session.user.email;
    const menuToggle = bar.querySelector(".age-account-toggle");
    const menu = bar.querySelector(".age-account-menu");
    menuToggle.addEventListener("click", () => {
      menu.hidden = !menu.hidden;
      menuToggle.setAttribute("aria-expanded", String(!menu.hidden));
      bar.classList.toggle("age-account-open", !menu.hidden);
    });
    const mfaButton = bar.querySelector('[data-account-action="totp"]');
    if (mfaEnabled) {
      mfaButton.querySelector("span").textContent = "Google Authenticator فعال";
      mfaButton.disabled = true;
    }
    mfaButton.addEventListener("click", () => {
      menu.hidden = true;
      menuToggle.setAttribute("aria-expanded", "false");
      bar.classList.remove("age-account-open");
      enrollTotp();
    });
    bar.querySelector('[data-account-action="logout"]').addEventListener("click", async () => {
      await client.auth.signOut();
      location.reload();
    });
    document.addEventListener("click", event => {
      if (!bar.contains(event.target)) {
        menu.hidden = true;
        menuToggle.setAttribute("aria-expanded", "false");
        bar.classList.remove("age-account-open");
      }
    });
    bar.addEventListener("keydown", event => {
      if (event.key === "Escape") {
        menu.hidden = true;
        menuToggle.setAttribute("aria-expanded", "false");
        bar.classList.remove("age-account-open");
        menuToggle.focus();
      }
    });
    const accountRow = document.getElementById("accountRow");
    const actions = document.querySelector(".head-actions");
    if (accountRow) accountRow.append(bar);
    else if (actions) actions.append(bar);
    else {
      bar.classList.add("age-auth-bar--floating");
      document.body.append(bar);
    }
    window.dispatchEvent(new CustomEvent("age:authenticated", { detail: { user: session.user } }));
    return true;
  }

  async function enrollTotp() {
    const { data, error } = await client.auth.mfa.enroll({ factorType: "totp", friendlyName: "AGE Google Authenticator" });
    if (error) return alert("فعال‌سازی TOTP ناموفق بود: " + error.message);
    const layer = document.createElement("div");
    layer.className = "age-auth-layer";
    layer.innerHTML = `
      <section class="age-auth-card">
        <h1>اتصال Google Authenticator</h1>
        <p>کد QR را اسکن کنید؛ سپس کد ۶ رقمی برنامه را برای تأیید وارد کنید.</p>
        <img class="age-auth-qr" alt="QR ورود دومرحله‌ای">
        <p class="age-auth-secret"></p>
        <form>
          <label>کد تأیید<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></label>
          <button type="submit">فعال‌سازی</button> <button type="button" class="secondary">انصراف</button>
        </form>
      </section>`;
    layer.querySelector("img").src = data.totp.qr_code;
    layer.querySelector(".age-auth-secret").textContent = data.totp.secret;
    document.body.append(layer);
    layer.querySelector('[type="button"]').addEventListener("click", () => layer.remove());
    layer.querySelector("form").addEventListener("submit", async event => {
      event.preventDefault();
      const code = String(new FormData(event.currentTarget).get("code")).trim();
      const { data: challenge, error: challengeError } = await client.auth.mfa.challenge({ factorId: data.id });
      if (challengeError) return alert("ساخت challenge ناموفق بود: " + challengeError.message);
      const { error: verifyError } = await client.auth.mfa.verify({ factorId: data.id, challengeId: challenge.id, code });
      if (verifyError) return alert("کد تأیید نشد: " + verifyError.message);
      location.reload();
    });
  }

  window.AGE_AUTH_READY = (async () => {
    if (!configReady()) {
      renderMessage("پیکربندی ورود لازم است", "URL پروژه و کلید عمومی anon را در auth-config.js قرار دهید. تا زمان پیکربندی Supabase، داشبورد قفل می‌ماند.");
      return false;
    }
    renderMessage("در حال آماده‌سازی ورود", "اتصال امن به Supabase…");
    try {
      await loadClient();
      client = window.supabase.createClient(window.AGE_SUPABASE_URL, window.AGE_SUPABASE_ANON_KEY);
      const { data, error } = await client.auth.getSession();
      if (error) throw error;
      if (data.session) return completeLogin(data.session);
      showSignIn();
      return new Promise(resolve => {
        window.addEventListener("age:authenticated", () => resolve(true), { once: true });
      });
    } catch (error) {
      renderMessage("اتصال ورود ناموفق", "Supabase در دسترس نیست: " + error.message, true);
      return false;
    }
  })();
})();
