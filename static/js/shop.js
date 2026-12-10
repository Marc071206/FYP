(() => {
  const compareKey = "techstore-compare";
  const readIds = (key) => {
    try {
      const value = JSON.parse(window.localStorage.getItem(key) || "[]");
      return Array.isArray(value) ? value : [];
    } catch (_) {
      return [];
    }
  };
  const writeIds = (key, value) => window.localStorage.setItem(key, JSON.stringify(value));
  const compareButtons = document.querySelectorAll("[data-compare-id]");
  const compareTray = document.querySelector("[data-compare-tray]");
  const compareItems = document.querySelector("[data-compare-items]");
  const compareCount = document.querySelector("[data-compare-count]");
  const compareLink = document.querySelector("[data-compare-link]");
  const compareBase = compareLink ? compareLink.dataset.compareBase : null;

  const renderCompare = () => {
    const stored = readIds(compareKey);
    const categoryById = new Map(
      [...compareButtons].map((button) => [
        Number(button.dataset.compareId),
        button.dataset.compareCategory || "",
      ]),
    );
    const normalized = stored.map((item) => ({
      ...item,
      category: item.category || categoryById.get(item.id) || "",
    }));
    const selectedCategory = normalized[0]?.category || "";
    const selected = normalized
      .filter((item) => !selectedCategory || item.category === selectedCategory)
      .slice(0, 4);
    writeIds(compareKey, selected);

    compareButtons.forEach((button) => {
      const category = button.dataset.compareCategory || "";
      button.hidden = Boolean(selectedCategory && category !== selectedCategory);
    });

    if (!compareTray || !compareItems) return;
    compareTray.classList.toggle("has-items", selected.length > 0);
    compareItems.replaceChildren();
    selected.forEach((item) => {
      const chip = document.createElement("span");
      chip.className = "compare-chip";
      chip.append(document.createTextNode(item.name));
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.setAttribute("aria-label", `Remove ${item.name} from comparison`);
      remove.addEventListener("click", () => {
        writeIds(compareKey, readIds(compareKey).filter((entry) => entry.id !== item.id));
        renderCompare();
      });
      chip.append(remove);
      compareItems.append(chip);
    });
    if (compareCount) compareCount.textContent = `${selected.length}/4`;
    if (compareLink && compareBase) {
      const url = new URL(compareBase, window.location.origin);
      url.search = "";
      selected.forEach((item) => url.searchParams.append("ids", item.id));
      compareLink.href = url.toString();
      compareLink.setAttribute("aria-disabled", selected.length < 2 ? "true" : "false");
      compareLink.classList.toggle("is-disabled", selected.length < 2);
      compareLink.tabIndex = selected.length < 2 ? -1 : 0;
    }
  };

  compareButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const id = Number(button.dataset.compareId);
      const name = button.dataset.compareName || "Product";
      const category = button.dataset.compareCategory || "";
      const selected = readIds(compareKey);
      if (selected.some((item) => item.id === id)) return;
      if (selected.length && selected[0].category !== category) return;
      if (selected.length >= 4) {
        window.alert("You can compare up to four products at a time.");
        return;
      }
      selected.push({ id, name, category });
      writeIds(compareKey, selected);
      renderCompare();
    });
  });

  document.querySelectorAll("[data-compare-clear]").forEach((button) => {
    button.addEventListener("click", () => {
      writeIds(compareKey, []);
      renderCompare();
    });
  });

  document.querySelectorAll("[data-gallery-image]").forEach((button) => {
    button.addEventListener("click", () => {
      const mainImage = document.querySelector("[data-gallery-main]");
      if (!mainImage) return;
      mainImage.src = button.dataset.galleryImage;
      mainImage.alt = button.dataset.galleryAlt || "";
      document.querySelectorAll("[data-gallery-image]").forEach((thumbnail) => {
        thumbnail.setAttribute("aria-current", String(thumbnail === button));
      });
    });
  });

  const quantity = document.querySelector("#cart-quantity");
  const buyNowLink = document.querySelector("[data-buy-now-link]");
  if (quantity && buyNowLink) {
    quantity.addEventListener("input", () => {
      const url = new URL(buyNowLink.href, window.location.origin);
      url.searchParams.set("quantity", quantity.value || "1");
      buyNowLink.href = url.toString();
    });
  }

  const cartSelects = [...document.querySelectorAll("[data-cart-select]")];
  const selectAll = document.querySelector("[data-cart-select-all]");
  const selectedTotal = document.querySelector("[data-selected-total]");
  const checkoutButton = document.querySelector("[data-cart-checkout]");
  const updateCartSelection = () => {
    const selected = cartSelects.filter((item) => item.checked);
    if (selectedTotal) {
      const total = selected.reduce(
        (sum, item) => sum + Number(item.dataset.unitPrice) * Number(item.dataset.quantity),
        0,
      );
      selectedTotal.textContent = `RM ${total.toFixed(2)}`;
    }
    if (checkoutButton) checkoutButton.disabled = selected.length === 0;
    if (selectAll) {
      selectAll.checked = selected.length > 0 && selected.length === cartSelects.length;
      selectAll.indeterminate = selected.length > 0 && selected.length < cartSelects.length;
    }
  };
  cartSelects.forEach((item) => item.addEventListener("change", updateCartSelection));
  if (selectAll) {
    selectAll.addEventListener("change", () => {
      cartSelects.forEach((item) => { item.checked = selectAll.checked; });
      updateCartSelection();
    });
  }
  updateCartSelection();

  document.querySelectorAll(".voucher-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const input = form.querySelector('[name="voucher_code"]');
      if (input && input.value.trim() === "") {
        window.showGlobalToast("No voucher applied.", "info");
        return;
      }
      const scrollPosition = { x: window.scrollX, y: window.scrollY };
      const overflowAnchor = document.documentElement.style.overflowAnchor;
      document.documentElement.style.overflowAnchor = "none";
      fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "XMLHttpRequest" },
      })
        .then(async (response) => {
          const data = await response.json();
          if (!response.ok || !data.ok) throw new Error(data.message || "Could not apply this voucher.");
          const voucherCode = form.querySelector('[name="voucher_code"]');
          const voucherSummary = document.querySelector(".summary-row strong[data-voucher-code]");
          const voucherDiscount = document.querySelector("[data-voucher-discount]");
          const estimatedTotal = document.querySelector("[data-estimated-total]");
          if (voucherCode) voucherCode.value = data.voucher_code;
          if (voucherSummary) voucherSummary.textContent = data.applied ? data.voucher_code : "Not applied";
          if (voucherDiscount) {
            voucherDiscount.textContent = `− RM ${data.voucher_discount}`;
            voucherDiscount.closest("[data-voucher-discount-row]").hidden = !data.applied;
          }
          if (estimatedTotal) estimatedTotal.textContent = `RM ${data.estimated_total}`;
          window.showGlobalToast(data.message, "success");
          requestAnimationFrame(() => {
            window.scrollTo(scrollPosition.x, scrollPosition.y);
          });
          setTimeout(() => {
            window.scrollTo(scrollPosition.x, scrollPosition.y);
            document.documentElement.style.overflowAnchor = overflowAnchor;
          }, 50);
        })
        .catch((error) => {
          window.showGlobalToast(error.message || "Could not apply this voucher.", "error");
        });
    });
  });

  document.querySelectorAll("[data-submit-loading]").forEach((form) => {
    form.addEventListener("submit", () => {
      const button = form.querySelector('button[type="submit"]');
      if (!button || button.disabled) return;
      if (form.hasAttribute("data-slide-confirm")) {
        const slideText = form.querySelector(".slide-confirm-control span");
        if (slideText) slideText.textContent = "Creating pending order…";
        form.setAttribute("aria-busy", "true");
        return;
      }
      button.disabled = true;
      button.dataset.originalText = button.textContent;
      button.textContent = "Please wait…";
    });
  });

  renderCompare();
})();
