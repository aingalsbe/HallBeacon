(function () {
  const slugRe = /^[a-z0-9][a-z0-9-]{1,47}$/;

  function show(el, message) {
    if (!el) return;
    el.hidden = false;
    el.textContent = message;
  }

  const orgForm = document.getElementById("orgForm");
  if (orgForm) {
    orgForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const input = document.getElementById("orgSlug");
      const error = document.getElementById("orgError");
      const slug = String(input && input.value || "").trim().toLowerCase();
      if (error) error.hidden = true;
      if (!slugRe.test(slug)) {
        show(error, "Enter the organization slug using letters, numbers, and hyphens. Example: grace");
        return;
      }
      window.location.assign("/a/" + encodeURIComponent(slug));
    });
  }

  const pairForm = document.getElementById("pairForm");
  if (!pairForm) return;

  pairForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = document.getElementById("pairCode");
    const error = document.getElementById("pairError");
    const result = document.getElementById("pairResult");
    const submit = pairForm.querySelector('button[type="submit"]');
    const digits = String(input && input.value || "").replace(/\D/g, "");
    if (error) error.hidden = true;
    if (result) {
      result.hidden = true;
      result.replaceChildren();
    }
    if (digits.length !== 6) {
      show(error, "Enter the 6-digit pairing code from your organization admin.");
      return;
    }
    if (submit) submit.disabled = true;
    try {
      const res = await fetch("/api/pair", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ code: digits }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(error, data.error || "That pairing code is invalid or expired.");
        return;
      }
      const org = data.orgName || data.orgSlug || "your organization";
      const room = data.roomId || "";
      const url = data.displayUrl || ("/d/" + encodeURIComponent(data.orgSlug || "") + "/" + encodeURIComponent(room));
      if (result) {
        const title = document.createElement("p");
        title.textContent = "Paired with " + org + ".";
        const detail = document.createElement("p");
        detail.textContent = "Room " + room + " is ready.";
        const link = document.createElement("a");
        link.href = url;
        link.textContent = "Open door display";
        result.append(title, detail, link);
        result.hidden = false;
      }
    } catch (err) {
      show(error, "Could not reach HallBeacon. Check the connection and try again.");
    } finally {
      if (submit) submit.disabled = false;
    }
  });
})();
