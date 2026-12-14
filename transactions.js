(() => {
  const STORAGE = {
    holdings: "ageDigitalHoldings",
    trades: "ageGlobalTrades",
    opening: "ageGlobalTradeOpening",
    assets: "ageCustomAssets",
  };
  const read = key => {
    try { return JSON.parse(localStorage.getItem(key) || "{}"); }
    catch { return {}; }
  };
  const number = (value, digits = 2) =>
    Number(value || 0).toLocaleString("en-US", { maximumFractionDigits: digits });
  const trades = () => {
    const value = read(STORAGE.trades);
    return Array.isArray(value) ? value : [];
  };
  const metadata = () => window.ageDigitalData?.assets || {};
  const customAssets = () => read(STORAGE.assets);
  const toJalali = value => {
    if (!value) return "—";
    const date = new Date(value + "T12:00:00Z");
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
      year: "numeric", month: "2-digit", day: "2-digit",
    }).format(date);
  };

  function prepareDialog() {
    const formSection = document.querySelector(".trade-section");
    if (document.getElementById("ageTradeDialog")) return;
    const dialog = document.createElement("dialog");
    dialog.id = "ageTradeDialog";
    dialog.className = "settings-dialog age-trade-dialog";
    dialog.innerHTML = '<div class="modalhead"><div><h3>افزودن تراکنش</h3><div class="muted">معامله با نرخ و قیمت واقعی ثبت می‌شود.</div></div><button class="close" type="button" aria-label="بستن">×</button></div>';
    if (!formSection) {
      dialog.insertAdjacentHTML("beforeend", `
        <div class="settings-section trade-section">
          <div class="age-trade-tabs"><button type="button" data-side="buy" class="active">خرید</button><button type="button" data-side="sell">فروش</button></div>
          <input id="tradeSide" type="hidden" value="buy">
          <div class="formgrid">
            <label>انتخاب دارایی<select id="tradeSymbol"></select></label>
            <label>تاریخ تراکنش<input id="tradeDate" type="date" lang="fa-IR" required><small id="ageJalaliDate" class="age-jalali-date"></small></label>
            <label>ساعت<input id="tradeTime" type="time" required></label>
            <label>مقدار<input id="tradeQty" type="number" min="0" step="any"></label>
            <label>مبنای نمایش مبلغ<select id="ageTradeAmountUnit"><option value="IRT">تومان</option><option value="USD">دلار</option></select></label>
            <label>قیمت دلاری هر واحد<input id="tradePrice" type="number" min="0" step="any"></label>
            <label>نرخ دلار به تومان<input id="tradeFx" type="number" min="1" step="any"></label>
            <label>ارزش معامله<input id="tradeTotal" type="text" readonly></label>
            <label>کارمزد (دلار)<input id="ageTradeFee" type="number" min="0" step="any" value="0"></label>
            <label style="grid-column:1/-1">توضیحات<textarea id="ageTradeNote" rows="2"></textarea></label>
            <div class="age-trade-total"><span>جمع به دلار: <b id="ageTradeUsd">—</b></span><span>جمع به تومان: <b id="ageTradeToman">—</b></span></div>
          </div>
          <div class="settings-actions"><button class="btn primary" id="saveTrade" type="button">افزودن تراکنش</button></div>
        </div>`);
      document.body.append(dialog);
      dialog.querySelector(".close").addEventListener("click", () => dialog.close());
      dialog.querySelectorAll(".age-trade-tabs button").forEach(button => button.addEventListener("click", () => {
        dialog.querySelector("#tradeSide").value = button.dataset.side;
        dialog.querySelectorAll(".age-trade-tabs button").forEach(tab => tab.classList.toggle("active", tab === button));
      }));
      dialog.querySelector("#tradeDate").value = new Date().toISOString().slice(0, 10);
      dialog.querySelector("#tradeDate").addEventListener("change", event => {
        dialog.querySelector("#ageJalaliDate").textContent = "تاریخ شمسی: " + toJalali(event.target.value);
      });
      dialog.querySelector("#tradeDate").dispatchEvent(new Event("change"));
      dialog.querySelector("#tradeTime").value = new Date().toTimeString().slice(0, 5);
      dialog.querySelectorAll("#tradeQty,#tradePrice,#tradeFx,#ageTradeFee,#ageTradeAmountUnit").forEach(input =>
        input.addEventListener("input", updateTotals));
      dialog.querySelector("#tradeSymbol").addEventListener("change", updateSuggestedPrice);
      dialog.querySelector("#saveTrade").onclick = saveTrade;
      refreshTradeSelect(new URLSearchParams(location.search).get("asset") || "");
      addDetailActions();
      return;
    }
    formSection.parentNode.insertBefore(dialog, formSection);
    dialog.append(formSection);
    document.body.append(dialog);
    dialog.querySelector(".close").addEventListener("click", () => dialog.close());
    formSection.querySelector("h3").textContent = "مشخصات تراکنش";
    const side = formSection.querySelector("#tradeSide");
    const sideLabel = side?.closest("label");
    if (side && sideLabel) {
      const tabs = document.createElement("div");
      tabs.className = "age-trade-tabs";
      tabs.innerHTML = '<button type="button" data-side="buy" class="active">خرید</button><button type="button" data-side="sell">فروش</button>';
      sideLabel.before(tabs);
      sideLabel.classList.add("hidden");
      tabs.addEventListener("click", event => {
        const button = event.target.closest("[data-side]");
        if (!button) return;
        side.value = button.dataset.side;
        tabs.querySelectorAll("button").forEach(tab => tab.classList.toggle("active", tab === button));
      });
    }
    const dateLabel = formSection.querySelector("#tradeDate")?.closest("label");
    if (dateLabel) {
      dateLabel.querySelector("span")?.remove();
      dateLabel.append(Object.assign(document.createElement("small"), { id: "ageJalaliDate", className: "age-jalali-date" }));
      const dateInput = dateLabel.querySelector("input");
      dateInput.lang = "fa-IR";
      dateInput.addEventListener("change", () => {
        document.getElementById("ageJalaliDate").textContent = "تاریخ شمسی: " + toJalali(dateInput.value);
      });
      if (!dateInput.value) dateInput.value = new Date().toISOString().slice(0, 10);
      dateInput.dispatchEvent(new Event("change"));
    }
    const fxLabel = formSection.querySelector("#tradeFx")?.closest("label");
    if (fxLabel) fxLabel.firstChild.textContent = "نرخ دلار به تومان";
    const priceLabel = formSection.querySelector("#tradePrice")?.closest("label");
    if (priceLabel) priceLabel.firstChild.textContent = "قیمت دلاری هر واحد";
    const amountLabel = formSection.querySelector("#tradeQty")?.closest("label");
    if (amountLabel) amountLabel.firstChild.textContent = "مقدار دارایی";
    const totalLabel = formSection.querySelector("#tradeTotal")?.closest("label");
    if (totalLabel) {
      totalLabel.firstChild.textContent = "مبنای نمایش مبلغ";
      const unit = document.createElement("select");
      unit.id = "ageTradeAmountUnit";
      unit.innerHTML = '<option value="IRT">تومان</option><option value="USD">دلار</option>';
      totalLabel.append(unit);
    }
    const fee = document.createElement("label");
    fee.innerHTML = 'کارمزد (دلار)<input id="ageTradeFee" type="number" min="0" step="any" value="0">';
    const note = document.createElement("label");
    note.style.gridColumn = "1/-1";
    note.innerHTML = 'توضیحات<textarea id="ageTradeNote" rows="2"></textarea>';
    formSection.querySelector(".formgrid").append(fee, note);
    const calc = document.createElement("div");
    calc.className = "age-trade-total";
    calc.innerHTML = '<span>جمع به دلار: <b id="ageTradeUsd">—</b></span><span>جمع به تومان: <b id="ageTradeToman">—</b></span>';
    formSection.querySelector(".formgrid").append(calc);
    const hint = document.createElement("p");
    hint.className = "section-note";
    hint.textContent = "قیمت لحظه‌ای و نرخ تتر پیشنهاد می‌شود؛ پیش از ثبت می‌توانید آن‌ها را ویرایش کنید.";
    formSection.querySelector(".settings-actions").prepend(hint);

    document.querySelectorAll("#openTradeDigital").forEach(button =>
      button.addEventListener("click", () => window.openAgeTransaction()));
    formSection.querySelectorAll("#tradeQty,#tradePrice,#tradeFx,#ageTradeFee,#ageTradeAmountUnit").forEach(input => {
      input.addEventListener("input", updateTotals);
      input.addEventListener("change", updateTotals);
    });
    formSection.querySelector("#tradeSymbol")?.addEventListener("change", updateSuggestedPrice);
    formSection.querySelector("#saveTrade").onclick = saveTrade;
    updateSuggestedPrice();
    addCustomAssetForm();
    renderHistory();
    addDetailActions();
  }

  function rateToman() {
    const rate = Number(document.getElementById("tradeFx")?.value || 0);
    return rate > 0 ? rate : (Number(window.ageDigitalData?.fx?.usdToIrr || 0) / 10);
  }
  function updateSuggestedPrice() {
    const symbol = document.getElementById("tradeSymbol")?.value;
    const asset = metadata()[symbol] || customAssets()[symbol];
    const price = document.getElementById("tradePrice");
    if (asset?.price != null && price && !price.dataset.edited) price.value = asset.price;
    const fx = document.getElementById("tradeFx");
    const marketRateToman = Number(window.ageDigitalData?.fx?.usdToIrr || 0) / 10;
    if (fx && !fx.dataset.edited && marketRateToman > 0) fx.value = String(marketRateToman);
    updateTotals();
  }
  function updateTotals() {
    const quantity = Number(document.getElementById("tradeQty")?.value || 0);
    const price = Number(document.getElementById("tradePrice")?.value || 0);
    const fee = Number(document.getElementById("ageTradeFee")?.value || 0);
    const fx = rateToman();
    const amountUsd = quantity * price + fee;
    const amountToman = fx > 0 ? amountUsd * fx : null;
    const usd = document.getElementById("ageTradeUsd");
    const toman = document.getElementById("ageTradeToman");
    if (usd) usd.textContent = "$" + number(amountUsd, 2);
    if (toman) toman.textContent = amountToman == null ? "— تومان" : number(amountToman, 0) + " تومان";
    const oldTotal = document.getElementById("tradeTotal");
    if (oldTotal) {
      const unit = document.getElementById("ageTradeAmountUnit")?.value;
      oldTotal.value = unit === "USD" ? number(amountUsd, 2) + " USD" :
        amountToman == null ? "—" : number(amountToman, 0) + " تومان";
    }
  }
  function ensureOpeningSnapshot() {
    let opening = read(STORAGE.opening);
    if (opening && typeof opening === "object" && opening.holdings) return opening;
    opening = {
      createdAt: new Date().toISOString(),
      legacyCount: trades().length,
      holdings: read(STORAGE.holdings),
    };
    localStorage.setItem(STORAGE.opening, JSON.stringify(opening));
    return opening;
  }
  function replay(ledger, opening) {
    const balances = { ...opening.holdings };
    const newTrades = ledger.slice(opening.legacyCount).sort((left, right) =>
      (left.date + " " + left.time).localeCompare(right.date + " " + right.time) ||
      String(left.createdAt || "").localeCompare(String(right.createdAt || "")));
    for (const trade of newTrades) {
      const quantity = Number(trade.qty);
      const previous = Number(balances[trade.symbol] || 0);
      const cost = Number(balances[trade.symbol + "_avgCost"] || 0);
      const fee = Number(trade.feeUsd || 0);
      if (!(quantity > 0) || !(Number(trade.price) > 0) || !(Number(trade.fxToman || Number(trade.fx) / 10) > 0)) {
        throw new Error("یکی از معاملات جدید مقادیر معتبر ندارد.");
      }
      if (trade.side === "sell" && quantity > previous + 1e-10) {
        throw new Error(`فروش ${trade.symbol} از موجودی واقعی بیشتر است (${number(previous, 8)}).`);
      }
      const buyCostUsd = quantity * Number(trade.price) + fee;
      if (trade.side === "buy") {
        balances[trade.symbol + "_avgCost"] = previous === 0 ? buyCostUsd / quantity :
          ((previous * cost + buyCostUsd) / (previous + quantity));
        balances[trade.symbol] = previous + quantity;
      } else {
        balances[trade.symbol] = Math.max(0, previous - quantity);
        trade.realizedToman = cost > 0 ?
          (quantity * (Number(trade.price) - cost) - fee) * Number(trade.fxToman || Number(trade.fx) / 10) : null;
      }
      trade.totalUsd = quantity * Number(trade.price) + fee;
      trade.totalToman = trade.totalUsd * Number(trade.fxToman || Number(trade.fx) / 10);
      trade.realizedToman ??= null;
    }
    return balances;
  }
  function saveTrade() {
    const symbol = document.getElementById("tradeSymbol").value;
    const side = document.getElementById("tradeSide").value;
    const qty = Number(document.getElementById("tradeQty").value);
    const price = Number(document.getElementById("tradePrice").value);
    const fxToman = rateToman();
    const feeUsd = Number(document.getElementById("ageTradeFee").value || 0);
    const date = document.getElementById("tradeDate").value;
    const time = document.getElementById("tradeTime").value;
    if (!symbol || !date || !time || !(qty > 0) || !(price > 0) || !(fxToman > 0) || feeUsd < 0) {
      return alert("دارایی، تاریخ، ساعت، مقدار، قیمت و نرخ تبدیل را با مقدار معتبر وارد کنید.");
    }
    const opening = ensureOpeningSnapshot();
    const ledger = trades();
    const editingId = document.getElementById("ageTradeDialog").dataset.editingId;
    const oldLedger = [...ledger];
    const previousTrade = editingId ? ledger.find(item => item.id === editingId) : null;
    if (editingId && !previousTrade) return alert("معامله برای ویرایش یافت نشد.");
    const trade = {
      ...(previousTrade || {}),
      id: editingId || "age2_" + crypto.randomUUID(),
      side, symbol, qty, price, fxToman, fx: fxToman * 10, date, time, feeUsd,
      note: document.getElementById("ageTradeNote").value.trim(),
      createdAt: previousTrade?.createdAt || new Date().toISOString(),
      modifiedAt: new Date().toISOString(),
    };
    if (editingId) {
      const index = ledger.findIndex(item => item.id === editingId);
      if (index < opening.legacyCount) return alert("سوابق نسخه‌های قبل برای ویرایش ایمن به اطلاعات مبنا مجهز نیستند.");
      ledger[index] = trade;
    } else {
      ledger.push(trade);
    }
    try {
      const balances = replay(ledger, opening);
      localStorage.setItem(STORAGE.trades, JSON.stringify(ledger));
      localStorage.setItem(STORAGE.holdings, JSON.stringify(balances));
    } catch (error) {
      localStorage.setItem(STORAGE.trades, JSON.stringify(oldLedger));
      return alert(error.message);
    }
    document.getElementById("ageTradeDialog").close();
    location.reload();
  }
  function editTrade(id) {
    const opening = read(STORAGE.opening);
    const ledger = trades();
    const index = ledger.findIndex(item => item.id === id);
    if (!opening?.holdings || index < opening.legacyCount) return alert("معاملات ثبت‌شده در نسخه‌های قبل فقط برای مشاهده هستند.");
    const trade = ledger[index];
    document.getElementById("ageTradeDialog").dataset.editingId = id;
    document.getElementById("tradeSide").value = trade.side;
    document.querySelectorAll(".age-trade-tabs button").forEach(button =>
      button.classList.toggle("active", button.dataset.side === trade.side));
    document.getElementById("tradeSymbol").value = trade.symbol;
    document.getElementById("tradeQty").value = trade.qty;
    document.getElementById("tradePrice").value = trade.price;
    document.getElementById("tradeFx").value = trade.fxToman || Number(trade.fx) / 10;
    document.getElementById("ageTradeFee").value = trade.feeUsd || 0;
    document.getElementById("tradeDate").value = trade.date;
    document.getElementById("ageJalaliDate").textContent = "تاریخ شمسی: " + toJalali(trade.date);
    document.getElementById("tradeTime").value = trade.time;
    document.getElementById("ageTradeNote").value = trade.note || "";
    document.querySelector("#ageTradeDialog h3").textContent = "ویرایش تراکنش";
    document.getElementById("ageTradeDialog").showModal();
    updateTotals();
  }
  function deleteTrade(id) {
    const opening = read(STORAGE.opening);
    const ledger = trades();
    const index = ledger.findIndex(item => item.id === id);
    if (!opening?.holdings || index < opening.legacyCount) return alert("معاملات ثبت‌شده در نسخه‌های قبل فقط برای مشاهده هستند.");
    if (!confirm("این تراکنش حذف شود و موجودی/بهای تمام‌شده از نو محاسبه شود؟")) return;
    const next = ledger.filter(item => item.id !== id);
    try {
      const balances = replay(next, opening);
      localStorage.setItem(STORAGE.trades, JSON.stringify(next));
      localStorage.setItem(STORAGE.holdings, JSON.stringify(balances));
      location.reload();
    } catch (error) {
      alert("حذف انجام نشد: " + error.message);
    }
  }
  window.editAgeTrade = editTrade;
  window.deleteAgeTrade = deleteTrade;
  window.openAgeTransaction = (symbol = "") => {
    const dialog = document.getElementById("ageTradeDialog");
    if (!dialog) return;
    delete dialog.dataset.editingId;
    document.querySelector("#ageTradeDialog h3").textContent = "افزودن تراکنش";
    if (symbol && document.querySelector(`#tradeSymbol option[value="${CSS.escape(symbol)}"]`)) {
      document.getElementById("tradeSymbol").value = symbol;
    }
    document.getElementById("tradeQty").value = "";
    document.getElementById("ageTradeFee").value = "0";
    document.getElementById("ageTradeNote").value = "";
    document.getElementById("tradeDate").value = new Date().toISOString().slice(0, 10);
    document.getElementById("tradeTime").value = new Date().toTimeString().slice(0, 5);
    updateSuggestedPrice();
    dialog.showModal();
  };

  function renderHistory() {
    const rows = trades().slice().reverse();
    const rowMarkup = trade => `<tr><td class="mono">${toJalali(trade.date)} ${trade.time || ""}</td><td>${trade.side === "buy" ? "خرید" : "فروش"}</td><td class="sym">${trade.symbol}</td><td class="mono">${number(trade.qty, 8)}</td><td class="mono">$${number(trade.price, 6)}</td><td class="mono">${number(trade.totalToman, 0)} تومان</td><td class="mono">${trade.realizedToman == null ? "—" : number(trade.realizedToman, 0) + " تومان"}</td><td>${trade.id?.startsWith("age2_") ? `<button class="btn" onclick="editAgeTrade('${trade.id}')">ویرایش</button> <button class="btn" onclick="deleteAgeTrade('${trade.id}')">حذف</button>` : "—"}</td></tr>`;
    const body = document.getElementById("tradeRows");
    if (body) body.innerHTML = rows.map(rowMarkup).join("") || '<tr><td colspan="8" class="muted">هنوز معامله‌ای ثبت نشده است.</td></tr>';
    document.querySelectorAll("[data-age-trade-history]").forEach(target => {
      const symbol = target.dataset.symbol;
      const filtered = symbol ? rows.filter(trade => trade.symbol === symbol) : rows;
      target.innerHTML = `<h3>تاریخچه تراکنش‌ها</h3><div class="tablewrap"><table class="settings-table"><thead><tr><th>تاریخ و ساعت</th><th>عملیات</th><th>نماد</th><th>مقدار</th><th>قیمت دلاری</th><th>ارزش تومان</th><th>سود/زیان تحقق‌یافته</th><th>مدیریت</th></tr></thead><tbody>${filtered.map(rowMarkup).join("") || '<tr><td colspan="8" class="muted">تراکنشی ثبت نشده است.</td></tr>'}</tbody></table></div>`;
    });
  }
  function addDetailActions() {
    const detail = document.getElementById("detail");
    if (!detail) return;
    const observer = new MutationObserver(() => {
      const asset = new URLSearchParams(location.search).get("asset");
      const primary = detail.querySelector(".panel");
      refreshTradeSelect(asset || "");
      if (!asset || !primary || primary.querySelector("[data-age-add-transaction]")) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn primary";
      button.dataset.ageAddTransaction = "";
      button.textContent = "افزودن تراکنش";
      button.addEventListener("click", () => window.openAgeTransaction(asset));
      primary.append(button);
      const history = document.createElement("section");
      history.className = "panel";
      history.dataset.ageTradeHistory = "";
      history.dataset.symbol = asset;
      detail.append(history);
      renderHistory();
    });
    observer.observe(detail, { childList: true, subtree: true });
  }

  function addCustomAssetForm() {
    const page = document.getElementById("digital");
    if (!page || document.getElementById("ageCustomAssetForm")) return;
    const section = document.createElement("section");
    section.className = "settings-section";
    section.innerHTML = `
      <h3>افزودن رمزارز یا سهام جدید</h3>
      <p class="section-note">نماد جدید بدون منبع معتبر قیمت، بدون قیمت نمایش داده می‌شود. برای قیمت لحظه‌ای باید منبع آن در به‌روزرسانی داده‌ها تعریف شود.</p>
      <form class="formgrid" id="ageCustomAssetForm">
        <label>نام دارایی<input name="name" required placeholder="مثلاً Anchor Protocol"></label>
        <label>نماد<input name="symbol" required maxlength="15" placeholder="مثلاً ANC"></label>
        <label>نوع دارایی<select name="kind"><option value="crypto">رمزارز</option><option value="us-stock">سهام خارجی</option></select></label>
        <label>عملیات<button class="btn primary" type="submit">افزودن به فهرست</button></label>
      </form>
      <div class="section-note" id="ageCustomAssetsList"></div>`;
    page.append(section);
    const form = section.querySelector("#ageCustomAssetForm");
    form.addEventListener("submit", event => {
      event.preventDefault();
      const name = form.elements.name.value.trim();
      const symbol = form.elements.symbol.value.trim().toUpperCase();
      const kind = form.elements.kind.value;
      if (!name || !/^[A-Z0-9._-]{2,15}$/.test(symbol)) return alert("نام و نماد معتبر وارد کنید.");
      const assets = customAssets();
      if (metadata()[symbol] || assets[symbol]) return alert("این نماد قبلاً در فهرست وجود دارد.");
      assets[symbol] = { symbol, name, kind, price: null, currency: "USD", source: null, status: "منبع قیمت تعریف نشده" };
      localStorage.setItem(STORAGE.assets, JSON.stringify(assets));
      const active = read("ageDigitalAssets");
      const activeList = Array.isArray(active) ? active : [];
      if (!activeList.includes(symbol)) activeList.push(symbol);
      localStorage.setItem("ageDigitalAssets", JSON.stringify(activeList));
      const balances = read(STORAGE.holdings);
      balances[symbol] = 0;
      localStorage.setItem(STORAGE.holdings, JSON.stringify(balances));
      form.reset();
      renderCustomAssets();
    });
    renderCustomAssets();
  }
  function renderCustomAssets() {
    const list = document.getElementById("ageCustomAssetsList");
    const grid = document.getElementById("digitalAssetsGrid");
    if (!list) return;
    const assets = customAssets();
    list.textContent = Object.keys(assets).length ? "دارایی‌های افزوده‌شده: " + Object.values(assets).map(item => item.symbol + " — بدون قیمت تا اتصال منبع معتبر").join(" · ") : "دارایی سفارشی افزوده نشده است.";
    if (grid) {
      grid.querySelectorAll("[data-custom-symbol]").forEach(card => card.remove());
      for (const asset of Object.values(assets)) {
        const card = document.createElement("article");
        card.className = "asset-card";
        card.dataset.customSymbol = asset.symbol;
        card.tabIndex = 0;
        card.innerHTML = `<div class="asset-head"><div class="asset-coinhead"><span class="asset-fallback">${asset.symbol.slice(0,4)}</span><div><b class="sym"></b><div class="asset-meta"></div></div></div><span class="tag">${asset.kind === "us-stock" ? "سهام خارجی" : "رمزارز"}</span></div><div class="asset-price">اطلاعات قیمت در دسترس نیست</div><div class="asset-qty"></div>`;
        card.querySelector(".sym").textContent = asset.symbol;
        card.querySelector(".asset-meta").textContent = asset.name;
        card.querySelector(".asset-qty").textContent = number(read(STORAGE.holdings)[asset.symbol], 8) + " " + asset.symbol;
        card.addEventListener("click", () => { location.href = "detail.html?asset=" + encodeURIComponent(asset.symbol); });
        grid.append(card);
      }
    }
    refreshTradeSelect();
  }

  function refreshTradeSelect(preferred = "") {
    const select = document.getElementById("tradeSymbol");
    if (!select) return;
    const enabled = read("ageDigitalAssets");
    const symbols = Array.isArray(enabled) ? enabled : Object.keys(metadata());
    const options = { ...metadata(), ...customAssets() };
    const selected = preferred || select.value;
    select.innerHTML = symbols.map(symbol => options[symbol] ?
      `<option value="${symbol}">${symbol} · ${options[symbol].name || symbol}</option>` : "").join("");
    if (selected && [...select.options].some(option => option.value === selected)) select.value = selected;
  }

  function renderDashboardMarkets() {
    const overview = document.getElementById("globalMarketOverview");
    const benchmarks = document.getElementById("localBenchmarks");
    if (!overview || !benchmarks) return;
    const data = window.ageDigitalData;
    if (!data) return;
    updateSuggestedPrice();
    const assets = data.assets || {};
    const active = read("ageDigitalAssets");
    const symbols = (Array.isArray(active) ? active : Object.keys(assets)).filter(symbol => assets[symbol]?.price != null).slice(0, 6);
    const fx = Number(data.fx?.usdToIrr || 0);
    const tomanPerUsd = fx ? fx / 10 : 0;
    overview.innerHTML = `<h3 class="section-title">دارایی‌های جهانی <small>آخرین داده دریافت‌شده</small></h3><div class="asset-grid">${symbols.map(symbol => {
      const asset = assets[symbol], quantity = Number(read(STORAGE.holdings)[symbol] || 0);
      const price = Number(asset.price), value = price * quantity;
      return `<article class="asset-card"><div class="asset-head"><div class="asset-coinhead"><span class="asset-fallback">${symbol.slice(0,4)}</span><div><b class="sym">${symbol}</b><div class="asset-meta">${asset.name}</div></div></div><span class="tag ${Number(asset.change24h)>0?"good":Number(asset.change24h)<0?"warn":""}">${asset.change24h==null?"—":number(asset.change24h,2)+"%"}</span></div><div class="asset-price">$${number(price,6)}</div><div class="asset-convert"><div><small>قیمت به تومان</small><b>${tomanPerUsd?number(price*tomanPerUsd,0)+" تومان":"—"}</b></div><div><small>ارزش موجودی به تومان</small><b>${tomanPerUsd?number(value*tomanPerUsd,0)+" تومان":"—"}</b></div></div></article>`;
    }).join("") || '<p class="muted">قیمت جهانی در دسترس نیست.</p>'}</div><div class="section-note">${data.updatedAt ? "آخرین دریافت: "+new Date(data.updatedAt).toLocaleString("en-US") : "زمان دریافت در دسترس نیست"} · ${data.fx?.source || "منبع نرخ ارز ثبت نشده"}</div>`;
    const cryptoGrid = document.getElementById("digitalAssetsGrid");
    if (cryptoGrid && tomanPerUsd) {
      cryptoGrid.querySelectorAll(".asset-card:not([data-custom-symbol])").forEach(card => {
        const symbol = card.querySelector(".sym")?.textContent;
        const asset = assets[symbol];
        if (!asset || card.querySelector(".age-toman-value")) return;
        const value = asset.price == null ? null :
          Number(asset.price) * Number(read(STORAGE.holdings)[symbol] || 0) * tomanPerUsd;
        const amount = document.createElement("div");
        amount.className = "age-toman-value";
        amount.innerHTML = "<small>ارزش موجودی به تومان</small><b></b>";
        amount.querySelector("b").textContent = value == null ? "— تومان" : number(value, 0) + " تومان";
        card.append(amount);
      });
    }
    const benchmarkCards = benchmarks.querySelectorAll(".metric");
    const benchmarkIcons = [
      '<span class="age-benchmark-dollar">$</span>',
      '<svg viewBox="0 0 32 32"><path d="M5 11h22l-3 15H8L5 11Z"/><path d="M5 11l4-6h14l4 6M10 15v7m6-7v7m6-7v7"/></svg>',
      '<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="12"/><circle cx="16" cy="16" r="8"/><path d="M19 11.5c-.7-.7-1.6-1-2.8-1-1.6 0-2.7.8-2.7 2s1 1.8 2.8 2.3 2.8 1.1 2.8 2.6-1.2 2.5-3 2.5c-1.2 0-2.3-.4-3.1-1.3M16 9v14"/></svg>',
    ];
    benchmarkCards.forEach((card, index) => {
      if (card.querySelector(".age-benchmark-icon")) return;
      const icon = document.createElement("span");
      icon.className = "age-benchmark-icon" + (index === 0 ? " age-benchmark-icon--currency" : "");
      icon.setAttribute("aria-hidden", "true");
      icon.innerHTML = benchmarkIcons[index] || "•";
      card.prepend(icon);
    });
    renderCustomAssets();
  }

  function addLaunchers() {
    const digital = document.getElementById("digital");
    if (digital && !document.getElementById("openTradeDigital")) {
      const card = document.createElement("button");
      card.id = "openTradeDigital";
      card.className = "card age-trade-launcher";
      card.type = "button";
      card.innerHTML = '<span class="age-launch-icon">＋</span><span><b>افزودن تراکنش</b><small>فرم خرید و فروش و تاریخچه معاملات</small></span><span aria-hidden="true">←</span>';
      digital.prepend(card);
    }
  }

  const style = document.createElement("style");
  style.textContent = `
    .age-trade-dialog{width:min(820px,96vw);max-height:92vh;overflow:auto}
    .age-trade-tabs{display:flex;gap:8px;margin:12px 0}
    .age-trade-tabs button{padding:9px 22px;border:1px solid var(--line);border-radius:9px;background:var(--panel2);color:var(--text)}
    .age-trade-tabs button.active{background:var(--green);color:#082218}
    .age-jalali-date,.age-trade-total{color:var(--muted);font-size:12px}
    .age-trade-total{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:18px;padding:12px;background:var(--panel2);border-radius:10px}
    .age-trade-total b{font-family:OpenMono,monospace;color:var(--gold)}
    .age-toman-value{margin-top:8px;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--panel2)}
    .age-toman-value small{display:block;color:var(--muted);font-size:10px}
    .age-toman-value b{font:600 12px OpenMono,monospace}
    .age-trade-launcher{width:100%;margin:14px 0;display:flex;align-items:center;gap:14px;text-align:right;cursor:pointer}
    .age-trade-launcher:hover{border-color:var(--gold)}
    .age-trade-launcher small{display:block;color:var(--muted);margin-top:4px;font-size:11px}
    .age-launch-icon,.age-benchmark-icon{display:inline-grid;place-items:center;flex:0 0 42px;width:42px;height:42px;border-radius:50%;background:#0F6B53;color:#fff;font:700 17px OpenMono,monospace}
    .age-benchmark-icon{display:inline-grid;place-items:center;flex:0 0 48px;width:48px;height:48px;margin-inline-end:12px;border-radius:50%;background:var(--gold);color:#10251F;font-size:22px}
    .age-benchmark-icon svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
    .age-benchmark-icon--currency{flex-basis:64px;width:64px;height:64px;font-size:32px}
    .age-benchmark-dollar{font:700 33px OpenMono,monospace}
    .age-benchmarks .asset-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
    .age-benchmarks .metric{display:flex;align-items:center;min-height:94px;padding:14px;border:1px solid var(--line);border-radius:14px;background:var(--panel)}
    .age-benchmarks .metric label{display:block;color:var(--muted);font-size:12px}
    .age-benchmarks .metric b{display:block;margin-top:5px;font:600 16px OpenMono,monospace;color:var(--text)}
    @media(max-width:520px){.age-benchmarks .asset-grid{grid-template-columns:1fr}}
    #globalMarketOverview{margin-top:14px}
    #globalMarketOverview .asset-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
    #globalMarketOverview .asset-card{cursor:default}
    @media(max-width:700px){#globalMarketOverview .asset-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @media(max-width:520px){#globalMarketOverview .asset-grid{grid-template-columns:1fr}}
  `;
  document.head.append(style);
  addLaunchers();
  prepareDialog();
  const benchmarks = document.getElementById("localBenchmarks");
  const overview = document.getElementById("overview");
  if (benchmarks && overview && !overview.contains(benchmarks)) {
    benchmarks.classList.add("age-benchmarks");
    let marketOverview = document.getElementById("globalMarketOverview");
    if (!marketOverview) {
      marketOverview = document.createElement("section");
      marketOverview.id = "globalMarketOverview";
      marketOverview.className = "card";
      marketOverview.style.marginTop = "14px";
    }
    overview.prepend(benchmarks, marketOverview);
  }
  const originalLoad = window.loadDigitalAssets;
  if (typeof originalLoad === "function") {
    window.loadDigitalAssets = async (...args) => {
      const result = await originalLoad(...args);
      renderDashboardMarkets();
      return result;
    };
  }
  const marketObserver = new MutationObserver(renderDashboardMarkets);
  if (benchmarks) marketObserver.observe(benchmarks, { childList: true, subtree: true });
  window.addEventListener("age:authenticated", renderDashboardMarkets);
  window.renderTrades = renderHistory;
  renderDashboardMarkets();
  document.querySelectorAll("#tradePrice,#tradeFx").forEach(input =>
    input.addEventListener("input", () => { input.dataset.edited = "true"; }));
  window.AGE_TRANSACTION_READY = true;
})();
