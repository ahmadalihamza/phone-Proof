import {el, request, button, link, panel, stats, group, when, label, badge, money, table, field, form, decide, refresh, paged, showInspection, notice} from "./portal-ui.js";

export const userPages = {
  overview: "Activity overview",
  inspections: "My inspections",
  reports: "My reports",
  billing: "Plans & credits",
  payments: "Payments & receipts",
  profile: "Profile & security",
  support: "Support",
};

const openInspection = id => button("Open", () => showInspection("account/inspections/" + id, false, true));
const inspectionRow = row => [row.model || "Android phone", row.shared_shop || "Personal", badge(row.status), when(row.created_at), openInspection(row.id)];

async function startSafepayCheckout(planId, idempotencyKey, inspectionId = null) {
  const payload = {provider: "safepay", plan_id: planId, idempotency_key: idempotencyKey};
  if (inspectionId) payload.inspection_id = inspectionId;
  const tx = await request("payments/create", payload);
  if (tx.checkout_url) {
    window.open(tx.checkout_url, "_blank", "noopener,noreferrer");
    notice("Safepay checkout opened. Complete payment in the checkout tab, then click Check payment.");
  } else {
    notice("Checkout created. Open Payments & receipts to launch Safepay.");
  }
  return tx;
}

async function overview(root) {
  const data = await request("account/activity");
  if(data.shop_status==="APPROVED") root.append(link("Inspect another phone","/shop#invite","button"));
  const sub = data.active_subscription;
  const ent = data.entitlement;
  const accessSummary = sub
    ? `${sub.reports_remaining} / ${sub.report_limit}`
    : `${ent.remaining} (${label(ent.source)})`;
  const latest = data.recent_inspections[0];
  if (latest) {
    const recent = el("section",null,"latest-phone");
    const info = el("div");
    info.append(el("small","Latest synced inspection"),el("h2",latest.model || "Android phone"),
      el("span",when(latest.created_at)+" · "+label(latest.status)));
    recent.append(info,button("View results",()=>showInspection("account/inspections/"+latest.id,false,true)));
    root.append(recent);
  }
  root.append(stats([
    ["Inspections", data.stats.inspections],
    ["Signed reports", data.stats.finalized_reports],
    ["Report credits", data.stats.credit_balance],
    ["Report access", accessSummary],
  ]));
  if (sub) {
    root.append(panel("Active subscription",
      el("p", `${sub.plan_name} · ${sub.reports_used} of ${sub.report_limit} reports used`),
      el("p", `Period: ${when(sub.current_period_start)} – ${when(sub.current_period_end)}`, "muted"),
      sub.cancel_at_period_end ? el("p", "Scheduled to cancel at period end.", "muted") : el("span"),
      group(link("Manage subscription", "#billing", "button quiet")),
    ));
  } else {
    root.append(panel("Report access",
      el("p", ent.source === "monthly_free"
        ? `${ent.remaining} of ${ent.monthly_limit} free reports left · Resets ${when(ent.resets_at)}`
        : ent.verification_required ? "Verify your email for monthly free reports."
        : ent.can_generate_verified_report
        ? `Ready via ${label(ent.source)} (${ent.remaining} remaining).`
        : "No report credits or active subscription. Choose a plan or credit package to issue verified reports."),
      group(link("Plans & credits", "#billing", "button")),
    ));
  }
  root.append(panel("Recent inspections",
    table(["Device", "Scope", "Status", "Started", ""], data.recent_inspections.map(inspectionRow), "No inspections synced from your phone yet.")));
  if (data.stats.pending_transactions > 0 || data.stats.unread_notices > 0) {
    root.append(panel("Action items",
      el("p", [data.stats.pending_transactions && `Pending payments · ${data.stats.pending_transactions}`,
        data.stats.unread_notices && `Unread notifications · ${data.stats.unread_notices}`].filter(Boolean).join("   ")),
      group(link("Check payments", "#payments", "button quiet"), link("Notifications", "#profile", "button quiet"))));
  }
}

function inspections(root) {
  const fields = [
    field("q", "Model, inspection or report ID", {required: false}),
    field("status", "Status", {choices: [["", "All"], ["CREATED", "Created"], ["DIAGNOSTICS_IN_PROGRESS", "In progress"], ["PAUSED", "Paused"], ["FINALIZED", "Finalized"], ["CANCELLED", "Cancelled"]]}),
  ];
  return paged(root, {
    fields, limit: 50,
    headings: ["Device", "Scope", "Status", "Started", ""],
    fetch: params => request("account/inspections?" + params),
    row: inspectionRow,
    empty: "No matching inspections.",
  });
}

async function reports(root) {
  // Old servers return only the first 100 reports even when given an offset.
  let firstId;
  return paged(root, {
    title: "Signed inspection reports", limit: 100,
    headings: ["Device", "Score", "Status", "Finalized", "Actions"],
    empty: "No signed reports yet.",
    fetch: async params => {
      const rows = await request("reports?limit=100&" + params);
      if (params.get("offset") === "0") firstId = rows[0]?.id;
      else if (firstId && firstId === rows[0]?.id) throw Error("This server only shows the latest 100 reports.");
      return rows;
    },
    row: reportRow,
  });
}

function reportRow(r) {
  const p = r.payload || {};
  const scoreBox = (p.overall && p.overall.score !== null && p.overall.score !== undefined) ? p.overall : (p.score || {});
  const val = scoreBox.score ?? scoreBox.functional_score;
  const grade = p.score?.coverage_percent < (r.condition_min_coverage ?? 70)
    ? "Insufficient evidence" : scoreBox.grade ? `Grade ${scoreBox.grade}` : "—";
  const actions = group(link("Download PDF", "/api/v1/reports/" + r.id + "/pdf", "button"));
  if (r.verification_url) {
    actions.append(link("Verify online", r.verification_url, "button quiet"));
    if (navigator.clipboard) {
      const status = el("span", "", "muted");
      status.setAttribute("role", "status");
      actions.append(button("Copy link", async () => {
        await navigator.clipboard.writeText(r.verification_url);
        status.textContent = "Copied.";
      }), status);
    }
  }
  return [
    `${p.device?.manufacturer || ""} ${p.device?.model || "Phone"}`.trim(),
    val == null ? "No score" : `${val}/100 · ${grade}`,
    badge(r.status),
    when(p.finalized_at),
    actions,
  ];
}

function openCreem(raw, provider) {
  const url = new URL(raw);
  const live = provider === "creem_live";
  const valid = ["www.creem.io","creem.io"].includes(url.host)
    ? url.pathname.startsWith(live ? "/checkout/" : "/test/checkout/")
    : live ? url.host === "checkout.creem.io" && !url.pathname.startsWith("/test")
           : ["checkout.creem.io","test-checkout.creem.io"].includes(url.host);
  if (!valid || url.protocol !== "https:" || url.username || url.password || url.pathname.includes("%"))
    throw Error("Checkout link unavailable. Contact support with your order reference.");
  location.assign(url.href);
}

async function billing(root, user) {
  const [ent, plansResp, offersResp, wallet, sub, history, orders] = await Promise.all([
    request("billing/entitlements"),
    request("plans"),
    request("credits/offers?audience=PERSONAL"),
    request("credits/wallet?audience=PERSONAL"),
    request("subscriptions/current"),
    request("subscriptions/history"),
    request("transactions"),
  ]);
  const providers = plansResp.providers || [];
  const hasSafepay = providers.includes("safepay");
  const hasDev = providers.includes("development");
  const safepayLabel = plansResp.safepay_environment === "production" ? "Pay with Safepay" : "Pay with Safepay (Sandbox)";

  root.append(stats([
    ["Personal credits", wallet.balance],
    ["Current source", label(ent.source)],
    ["Reports remaining", ent.remaining],
    ["Subscription", sub ? label(sub.status) : "None"],
  ]));

  if (sub) {
    const subActions = group();
    if (sub.plan_id.startsWith("creem-")) subActions.append(el("p","One-time payment. No automatic renewal."));
    else if (!sub.cancel_at_period_end) {
      subActions.append(button("Cancel at period end", () => decide(
        "Cancel subscription",
        "Your remaining quota stays active until " + when(sub.current_period_end) + ".",
        () => request("subscriptions/" + sub.id + "/cancel", {})
      ), "danger"));
    }
    root.append(panel("Current subscription",
      el("p", `Plan: ${sub.plan_id} · Limit: ${sub.report_limit} reports`),
      el("p", `Period: ${when(sub.current_period_start)} – ${when(sub.current_period_end)}`, "muted"),
      sub.next_plan_id ? el("p", `Next renewal plan: ${sub.next_plan_id}`, "muted") : el("span"),
      subActions));
  } else if (history.length > 0 && ["EXPIRED", "CANCELLED"].includes(history[0].status)) {
    const prev = history[0];
    const renewActions = group();
    if (hasSafepay) {
      renewActions.append(button(safepayLabel, () => {
        const key = crypto.randomUUID();
        decide("Renew subscription via Safepay", `Renew plan ${prev.next_plan_id || prev.plan_id} via Safepay checkout.`, async () => {
          const tx = await request("subscriptions/" + prev.id + "/renew", {provider: "safepay", idempotency_key: key});
          if (tx.checkout_url) window.open(tx.checkout_url, "_blank", "noopener,noreferrer");
          notice("Safepay checkout opened. Complete payment, then click Check payment in Payments & receipts.");
        });
      }));
    }
    if (hasDev) {
      renewActions.append(button("Renew in sandbox", () => {
        const key = crypto.randomUUID();
        decide("Sandbox renewal", `Simulate renewing ${prev.next_plan_id || prev.plan_id} (no real money).`, async () => {
          const tx = await request("subscriptions/" + prev.id + "/renew", {provider: "development", idempotency_key: key});
          await request("payments/" + tx.id + "/development-settle", {outcome: "PAID"});
          notice("Sandbox subscription renewed.");
        });
      }, "quiet"));
    }
    root.append(panel("Previous subscription", el("p", `Previous plan ${prev.plan_id} is ${label(prev.status)}.`), renewActions));
  }

  const offersGrid = el("div", null, "grid");
  for (const o of offersResp.offers || []) {
    if (["creem", "creem_live"].includes(o.provider)) {
      const test = o.provider === "creem";
      const price = money(o.amount_minor, o.currency);
      offersGrid.append(panel(o.name, el("h3",price), button(test ? "Pay with Creem in test mode" : "Pay with Creem",()=>{
        const idempotency_key = crypto.randomUUID();
        decide(test ? "Start Creem test checkout" : "Buy a report credit", "1 report credit · "+price+(test ? " · test funds" : ""), async()=>{
          const tx=await request("payments/create",{provider:o.provider,plan_id:o.id,idempotency_key});
          if (tx.checkout_url) openCreem(tx.checkout_url,o.provider);
          else notice("Order pending. Open Payments & receipts to continue.");
        });
      })));
      continue;
    }
    const box = panel(o.name, el("h3", money(o.amount_minor)), el("p", `${o.quantity} report credit(s)`));
    const btns = group();
    if (hasSafepay) {
      btns.append(button(safepayLabel, () => {
        const key = crypto.randomUUID();
        decide("Buy report credits via Safepay", `${o.name} · ${money(o.amount_minor)}`, async () => {
          await startSafepayCheckout(o.id, key);
        });
      }));
    }
    if (hasDev) {
      btns.append(button("Order in sandbox", () => {
        const key = crypto.randomUUID();
        decide("Place sandbox order", `${o.name} · ${money(o.amount_minor)} · test funds only`, async () => {
          const tx = await request("payments/create", {provider: "development", plan_id: o.id, idempotency_key: key});
          await request("payments/" + tx.id + "/development-settle", {outcome: "PAID"});
          notice("Sandbox credit order settled.");
        });
      }, hasSafepay ? "quiet" : ""));
    }
    if (!hasSafepay && !hasDev) btns.append(el("small", "Credit purchases unavailable."));
    box.append(btns);
    offersGrid.append(box);
  }


  const pending = orders.find(t => t.provider==="creem_live" && t.status==="PENDING" && t.kind==="SUBSCRIPTION_PURCHASE");
  if (pending) root.append(panel(pending.fulfillment_status==="REVIEW_REQUIRED" ? "Contact support with this reference" : "Payment pending",el("p",pending.id),link("Check payment","#payments","button")));
  const subPlans = (plansResp.plans || []).filter(p => p.period_days > 0);
  if (subPlans.length) {
    const planGrid = el("div", null, "grid");
    for (const p of subPlans) {
      const box = panel(p.name, el("h3", `${p.currency} ${p.price}`), el("p", `${p.report_limit} inspection reports / ${p.period_days} days`));
      const btns = group();
      if (!p.provider && sub && !sub.plan_id.startsWith("creem-") && sub.plan_id !== p.id && !sub.cancel_at_period_end) {
        btns.append(button("Schedule for next cycle", async () => {
          await request("subscriptions/" + sub.id + "/change-plan", {plan_id: p.id});
          await refresh();
          notice("Plan change scheduled for next renewal.");
        }, "quiet"));
      }
      if (!sub) {
        if (["creem_live","creem"].includes(p.provider) && providers.includes(p.provider) && p.checkout_available && !pending) {
          const live = p.provider === "creem_live";
          const terms = "One-time payment. No automatic renewal.";
          box.append(el("p", terms, "muted"));
          const intent = ["phoneproof",user.id,p.provider,p.id].join(":");
          btns.append(button(live ? "Pay with Creem" : "Pay with Creem in test mode", () =>
            decide(live ? "Confirm purchase" : "Start test checkout",
              `${p.name} · ${p.currency} ${p.price} · ${p.report_limit} reports · ${p.period_days} days. ${terms}`, async () => {
                const key = sessionStorage.getItem(intent) || crypto.randomUUID();
                sessionStorage.setItem(intent,key);
                const tx = await request("payments/create",{provider:p.provider,plan_id:p.id,idempotency_key:key});
                sessionStorage.removeItem(intent);
                if (tx.status==="PENDING" && tx.checkout_url) openCreem(tx.checkout_url,p.provider);
                else location.hash="payments";
              })));
        }
        if (hasSafepay && !p.provider) {
          btns.append(button(safepayLabel, () => {
            const key = crypto.randomUUID();
            decide("Subscribe via Safepay", `${p.name} · PKR ${p.price}`, async () => {
              await startSafepayCheckout(p.id, key);
            });
          }));
        }
        if (hasDev && !p.provider) {
          btns.append(button("Order in sandbox", () => {
            const key = crypto.randomUUID();
            decide("Place sandbox subscription", `${p.name} · PKR ${p.price} · test funds only`, async () => {
              const tx = await request("payments/create", {provider: "development", plan_id: p.id, idempotency_key: key});
              await request("payments/" + tx.id + "/development-settle", {outcome: "PAID"});
              notice("Sandbox subscription activated.");
            });
          }, hasSafepay ? "quiet" : ""));
        }
      }
      box.append(btns);
      planGrid.append(box);
    }
    root.append(panel("Subscription plans", el("p", plansResp.payment_notice || "", "muted"), planGrid));
  }

  if (offersGrid.childElementCount) root.append(panel("Personal credit packages", offersGrid));
  root.append(panel("Promotion code", form([field("code", "Promo code", {pattern: "[A-Z0-9_-]{3,40}", placeholder: "PROMOCODE"})], "Redeem code", async d => {
    await request("promo/redeem", {code: d.code.trim().toUpperCase()});
    await refresh();
    notice("Promotion redeemed. One report added.");
  })));

  root.append(panel("Personal credit ledger",
    table(["Entry", "Credits", "Recorded"], (wallet.entries || []).map(e => [badge(e.kind), e.quantity, when(e.created_at)]), "No credit entries yet.")));
}

async function payments(root) {
  const rows = await request("transactions");
  const txRows = rows.map(t => {
    const actions = group();
    if (t.status === "PENDING" && (t.provider!=="creem" || t.checkout_available!==false)) {
      if (["safepay", "creem", "creem_live"].includes(t.provider) && t.checkout_available!==false) {
        actions.append(button(t.provider === "creem_live" ? "Open Creem checkout" : t.provider === "safepay" ? "Open Safepay" : "Open test checkout", async () => {
          const res = await request("payments/" + t.id + "/checkout-url", {});
          if (res.checkout_url) {
            if (t.provider==="safepay") location.assign(res.checkout_url);
            else openCreem(res.checkout_url,t.provider);
          }
        }));
      }
      actions.append(button("Check payment", async () => {
        const res = await request("payments/" + t.id + "/reconcile", {});
        await refresh();
        notice("Payment status: " + label(res.status));
      }, t.provider === "safepay" ? "quiet" : ""));
      if (t.provider === "development") {
        actions.append(button("Settle sandbox", () => decide("Settle sandbox order", "Apply simulated payment.", () => request("payments/" + t.id + "/development-settle", {outcome: "PAID"}))));
        actions.append(button("Cancel sandbox", () => decide("Cancel sandbox order", "Close order without granting access.", () => request("payments/" + t.id + "/development-settle", {outcome: "CANCELLED"})), "quiet"));
      }
    }
    if (t.status === "PAID" && !["creem","safepay"].includes(t.provider)) {
      actions.append(button("Request refund", () => decide("Request refund", "An administrator will review your request.", reason => request("transactions/" + t.id + "/refund", {reason}), true), "quiet"));
    }
    if (["PAID", "REFUNDED"].includes(t.status)) {
      actions.append(link("Receipt PDF", "/api/v1/transactions/" + t.id + "/receipt/pdf", "button quiet"));
    }
    return [
      t.plan_snapshot?.name || label(t.kind),
      t.id,
      badge(t.fulfillment_status),
      `${t.currency} ${t.amount}`,
      t.provider === "development" ? "Sandbox" : t.provider === "creem" ? "Creem Test Mode" : t.provider==="safepay" ? "Safepay sandbox" : label(t.provider),
      badge(t.status),
      when(t.created_at),
      actions,
    ];
  });
  root.append(panel("Transactions & receipts",
    table(["Item", "Reference", "Access", "Amount", "Provider", "Status", "Created", "Actions"], txRows, "No payment transactions yet.")));
}

async function profile(root, user) {
  const [cap, notes] = await Promise.all([request("auth/capabilities"), request("account/notices")]);
  root.append(panel("Account",
    el("p", user.email),
    badge(user.email_verified ? "Email verified" : "Email unverified"),
    form([field("display_name", "Display name", {maxLength: 80, value: user.display_name || "", required: false})], "Save name", async d => {
      await request("account/profile", d);
      await window.portalStart();
      notice("Profile saved.");
    })));
  if (!user.email_verified) {
    const verifyBox = panel("Verify email address",
      el("p", cap.email_verification_available
        ? "Request a one-time code to verify your email address."
        : "Email verification delivery requires SMTP configuration on the server; an existing code can still be submitted."));
    if (cap.email_verification_available) {
      verifyBox.append(button("Send verification email", async () => {
        const res = await request("auth/email/request-verification", {});
        notice(res.message || "Verification email queued.");
      }));
    }
    verifyBox.append(form([field("token", "Verification code", {minLength: 40, maxLength: 100})], "Verify email", async d => {
      await request("auth/email/verify", {token: d.token.trim()});
      await window.portalStart();
      notice("Email verified.");
    }));
    root.append(verifyBox);
  }
  const remove = async proof => {
    if (!window.confirm("Permanently delete this PhoneProof account and queue private photos for removal? This cannot be undone.")) return;
    const result = await request("auth/delete-account", {...proof, confirm:"DELETE"});
    window.alert(result.evidence === "queued" ? "Account deleted. Photo removal queued." : "Account deleted.");
    location.replace("/");
  };
  const danger = panel("Delete account",
    el("p","Ends all sessions and removes your profile. Signed reports and financial records may remain."),
    link("What gets deleted?", "/delete-account"),
    form([field("password","Current password",{type:"password",minLength:12,autocomplete:"current-password"})],"Delete account",remove));
  root.append(danger);
  if (cap.google_sign_in_available && (await request("/web/auth/options")).google_enabled) {
    danger.append(button("Verify with Google for deletion",async () => {
      const host=el("div");
      danger.append(host);
      await window.deletionGoogle(host, remove);
    }));
  }
  root.append(panel("Notifications",
    table(["Message", "Received", ""], notes.map(n => [
      n.message,
      when(n.created_at),
      n.seen ? "Read" : button("Mark read", async () => {
        await request("account/notices/" + n.id + "/read", {});
        await refresh();
      }),
    ]), "No notifications.")));
}

export async function renderUser(page, root, user) {
  if (page === "overview") return overview(root);
  if (page === "inspections") return inspections(root);
  if (page === "reports") return reports(root);
  if (page === "billing") return billing(root, user);
  if (page === "payments") return payments(root);
  if (page === "profile") return profile(root, user);
  const tickets = await request("account/tickets");
  root.append(
    panel("Contact PhoneProof", el("p", "Include the step and error message. Keep passwords and payment details private.", "muted"), form([
      field("kind", "Request", {choices: [["SUPPORT", "Support"], ["ACCOUNT_REMOVAL", "Account removal"]]}),
      field("message", "Message", {type: "textarea", minLength: 2, maxLength: 500}),
    ], "Send request", async d => {
      await request("account/tickets", d);
      await refresh();
      notice("Request sent.");
    })),
    panel("My requests", table(["Request", "Message", "Reply"], tickets.map(t => [badge(t.kind), t.message, t.resolution || "Awaiting reply"]), "No support requests.")),
  );
}
