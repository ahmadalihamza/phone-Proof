import {activityPanel, el, request, button, link, panel, stats, group, when, badge, money, table, field, form, decide, refresh, paged, showInspection, notice} from "./portal-ui.js";

export const shopPages = {overview:"Overview", invite:"New inspection", sessions:"Inspection sessions", reports:"Reports", customers:"Customers", credits:"Credits & packages", transactions:"Transactions", profile:"Profile", support:"Support"};
const detail = row => button("Open",()=>showInspection("shop/sessions/"+row.id,true));
const sessionRow = row => [row.model || "Invitation",badge(row.state),when(row.created_at),detail(row)];

export async function application(root, shop) {
  if (shop) {
    const status=shop.reason || (shop.status==="PENDING"?"Your application is awaiting review.":"Contact support for help with this decision.");
    root.append(panel(shop.name,badge(shop.status),el("p",shop.city),el("p",status),button("Check status",()=>location.reload())));
    return;
  }
  root.append(panel("Apply for a shop",form([field("name","Shop name",{minLength:2,maxLength:100}),field("city","City",{minLength:2,maxLength:80})],"Send application",async data=>{
    await request("shop/application",data);await window.portalStart();notice("Application submitted.");
  })));
}
async function overview(root) {
  const [v,w,recent,bills,activity]=await Promise.all([request("shop/overview"),request("credits/wallet?audience=SHOP"),request("shop/sessions"),request("shop/transactions"),activityPanel("shop/activity")]);
  root.append(stats([["Shared inspections",v.inspections],["Active",v.active],["Reports",v.completed],["Report credits",w.balance]]));
  root.append(link("Inspect another phone","#invite","button"),activity);
  root.append(panel("Recent sessions",table(["Device","Status","Created",""],recent.slice(0,5).map(sessionRow),"Create an invitation to start your first inspection.")));
  root.append(panel("Report scores",el("p",v.score_samples ? String(v.mean_score)+" / 100 average across "+v.score_samples+" scored reports" : "No scored reports yet.")));
  root.append(panel("Recent purchases",table(["Package","Amount","Status"],bills.slice(0,5).map(t=>[t.plan_snapshot.name,money(t.plan_snapshot.amount_minor),badge(t.status)]),"No package orders yet.")));
}
function guestInvitations(root) {
  const wallet=el("div"), sessions=el("div"), completed=el("div"), status=el("p");
  status.setAttribute("role","status");
  const make=button("Create guest QR",()=>issue(null),"");
  make.disabled=true;
  const box=panel("Inspect another phone",wallet,status,
    group(make,link("Download Android app","https://phoneoof.site/download","button quiet")),sessions,completed);
  root.append(box);
  const secrets=new Map(), tracking=new Set();
  let timer, generation=0, previous="", failures=0;

  async function issue(replace) {
    const value=await request("shop/guests",replace?{replace}:{});
    secrets.set(value.id,value);
    await update();
  }
  function countdown() {
    for(const time of sessions.querySelectorAll("time")) {
      const left=Math.max(0,Math.ceil((Date.parse(time.dateTime)-Date.now())/1000));
      time.textContent=left ? "Expires in "+Math.floor(left/60)+":"+String(left%60).padStart(2,"0") : "Expired";
    }
  }
  function card(row) {
    const item=panel(row.model || "Waiting for guest");
    const time=el("time");
    time.dateTime=row.expires_at;
    item.append(time);
    const controls=group();
    if(row.state==="INVITED") {
      const value=secrets.get(row.id);
      if(value) {
        const img=el("img");
        img.className="qr";
        img.alt="One-use guest inspection QR";
        img.src="data:image/png;base64,"+value.qr_png;
        item.append(img,el("p",value.code.match(/.{1,4}/g).join(" "),"code"));
        controls.append(button("Copy code",async()=>{
          await navigator.clipboard.writeText(value.code);
          notice("Code copied.");
        }));
      } else item.append(el("p","Regenerate to display a new code."));
      controls.append(button("Regenerate",()=>issue(row.id)));
    } else {
      secrets.delete(row.id);
      item.append(el("p",row.total ? row.progress+" recorded / "+(row.total-row.progress)+" pending" : "Connected"));
    }
    controls.append(button("Cancel guest",()=>decide("Cancel guest inspection","Release this reservation?",async()=>{
      await request("shop/guests/"+row.id+"/cancel",{});
      await update();
    })));
    item.append(controls);
    return item;
  }
  async function update() {
    clearInterval(timer);
    const revision=++generation;
    try {
      const v=await request("shop/guests");
      if(revision!==generation)return;
      failures=0;
      wallet.replaceChildren(el("p",v.plan ? v.plan+" / ends "+when(v.expires) : "Owner plan"),
        stats([["Used",v.used],["Reserved",v.reserved],["Available",v.available]]));
      status.textContent=v.reason || "One plan inspection reserved on consent. Used only when the report is signed.";
      make.disabled=!v.available || v.open.length>=5;
      make.dataset.locked=String(make.disabled);
      const snapshot=JSON.stringify(v.open);
      if(snapshot!==previous) {
        sessions.replaceChildren(...v.open.map(card));
        previous=snapshot;
      }
      countdown();
      for(const row of v.open) tracking.add(row.id);
      for(const id of tracking) {
        if(v.open.some(r=>r.id===id))continue;
        secrets.delete(id);
        const result=await request("shop/sessions/"+id);
        if(revision!==generation)return;
        tracking.delete(id);
        if(result.report) {
          completed.replaceChildren(panel(result.model+" / Report ready",group(detail(result),
            link("Download PDF","/api/v1/shop/sessions/"+id+"/pdf","button quiet"))));
          make.textContent="Inspect next phone";
        } else status.textContent="Guest session closed.";
      }
    } catch {
      if(revision!==generation)return;
      failures++;
      status.textContent="Could not refresh guest sessions. Reopen New inspection to retry.";
      make.disabled=true;
      make.dataset.locked="true";
    }
    if(revision!==generation || failures>=4 || (!tracking.size && !failures))return;
    let seconds=0;
    timer=setInterval(()=>{
      if(!box.isConnected){clearInterval(timer);secrets.clear();return;}
      if(document.hidden)return;
      countdown();
      if(++seconds>=6*(1+failures))void update();
    },1000);
  }
  void update();
}

function invitation(root) {
  guestInvitations(root);
  const body=panel("Pair a customer’s phone");
  const make=button("Create invitation",async()=>{
    const v=await request("shop/sessions",{}),img=el("img");
    img.className="qr";img.alt="Shop pairing QR code";img.src="data:image/png;base64,"+v.qr_png;
    body.replaceChildren(el("h2","Scan or enter the code"),img,el("p",v.code,"code"),el("p","Expires "+when(v.expires_at),"muted"),
      el("p","On the phone, open the inspection menu and choose Share with a shop."),
      group(button("Check connection",()=>showInspection("shop/sessions/"+v.id,true)),link("View sessions","#sessions","button quiet")));
  },"");
  body.append(el("p","Signed-in customers only. This option uses the separate shop wallet for report issuance."),make);root.append(body);
}
function listSessions(root,reports) {
  const fields=[field("q","Device or session ID",{required:false}),field("start","From",{type:"date",required:false}),field("end","To",{type:"date",required:false})];
  if(!reports) fields.push(field("status","Status",{choices:[["","Any"],["INVITED","Waiting for customer"],["DIAGNOSTICS_IN_PROGRESS","In progress"],["FINALIZED","Finalized"],["EXPIRED","Expired"],["WITHDRAWN","Withdrawn"],["CANCELLED","Cancelled"]]}));
  return paged(root,{fields,headings:["Device","Status","Created",""],row:sessionRow,empty:reports ? "No reports issued yet." : "No matching sessions.",limit:50,
    fetch:params=>{if(reports)params.set("status","FINALIZED");return request("shop/sessions?"+params);}});
}
async function credits(root) {
  const [v,w]=await Promise.all([request("credits/offers?audience=SHOP"),request("credits/wallet?audience=SHOP")]);
  root.append(stats([["Available report credits",w.balance]]));
  const providers=v.providers || [];
  const hasSafepay=providers.includes("safepay");
  const safepayLabel=v.safepay_environment==="production" ? "Pay with Safepay" : "Pay with Safepay (Sandbox)";
  const grid=el("div",null,"grid");
  for(const o of v.offers) {
    const box=panel(o.name,el("h3",money(o.amount_minor)),el("p",o.quantity+" report credits"));
    const btns=group();
    if(hasSafepay) btns.append(button(safepayLabel,()=>{
      const key=crypto.randomUUID();
      decide("Pay via Safepay",o.name+" · "+money(o.amount_minor),async()=>{
        const tx=await request("payments/create",{provider:"safepay",plan_id:o.id,idempotency_key:key});
        if(tx.checkout_url) window.open(tx.checkout_url,"_blank","noopener,noreferrer");
        notice("Safepay checkout opened. Complete payment, then click Reconcile in Transactions.");
      });
    }));
    if(v.sandbox) btns.append(button("Order in sandbox",()=>{
      // The same order key survives retries while the confirmation is open.
      const key=crypto.randomUUID();
      decide("Place sandbox order",o.name+" · "+money(o.amount_minor)+" · test funds only",async()=>{
        const tx=await request("payments/create",{provider:"development",plan_id:o.id,idempotency_key:key});
        await request("payments/"+tx.id+"/development-settle",{outcome:"PAID"});notice("Sandbox payment settled.");
      });
    },hasSafepay ? "quiet" : ""));
    if(!hasSafepay && !v.sandbox) btns.append(el("small","Purchases unavailable on this server."));
    box.append(btns);
    grid.append(box);
  }
  root.append(panel("Packages",grid));
  await paged(root,{title:"Credit history",headings:["Entry","Credits","Recorded"],row:r=>[badge(r.kind),r.quantity,when(r.created_at)],limit:50,
    fetch:params=>request("credits/wallet?audience=SHOP&"+params).then(x=>x.entries)});
}
function transactions(root) {
  return paged(root,{limit:50,headings:["Package","Amount","Provider","Status","Actions"],fetch:p=>request("shop/transactions?"+p),row:t=>{
    const actions=group(); const path="payments/"+t.id;
    if(t.status==="PENDING") {
      if(t.provider==="safepay") {
        actions.append(button("Open Safepay",async()=>{
          const res=await request(path+"/checkout-url",{});
          if(res.checkout_url) window.open(res.checkout_url,"_blank","noopener,noreferrer");
          notice("Safepay checkout opened. Complete payment and click Reconcile.");
        }));
      }
      actions.append(button("Reconcile",async()=>{await request(path+"/reconcile",{});await refresh();}));
      if(t.provider==="development") {
        actions.append(button("Settle sandbox order",()=>decide("Settle sandbox order","Apply the simulated payment to this order.",()=>request(path+"/development-settle",{outcome:"PAID"}))));
        actions.append(button("Cancel sandbox order",()=>decide("Cancel sandbox order","The order will be closed without granting credits.",()=>request(path+"/development-settle",{outcome:"CANCELLED"}))));
      }
    }
    if(t.status==="PAID")actions.append(button("Request refund",()=>decide("Request refund","An administrator will review your request.",reason=>request("transactions/"+t.id+"/refund",{reason}),true)));
    if(["PAID","REFUNDED"].includes(t.status))
      actions.append(link("Receipt PDF","/api/v1/transactions/"+t.id+"/receipt/pdf","button quiet"));
    return [t.plan_snapshot.name,money(t.plan_snapshot.amount_minor),t.provider==="development"?"Sandbox":t.provider,badge(t.status),actions];
  }});
}
async function profile(root,user,shop) {
  root.append(panel("Account",el("p",user.email),form([field("display_name","Display name",{maxLength:80,value:user.display_name || "",required:false})],"Save name",async d=>{
    await request("account/profile",d);await window.portalStart();notice("Profile saved.");
  })));
  if(shop)root.append(panel(shop.name,badge(shop.status),el("p",shop.city)));
  const notes=await request("account/notices");
  root.append(panel("Notifications",table(["Message","Received",""],notes.map(n=>[n.message,when(n.created_at),n.seen?"Read":button("Mark read",async()=>{await request("account/notices/"+n.id+"/read",{});await refresh();})]),"No notifications.")));
}
export async function renderShop(page,root,user,shop) {
  if(page==="profile")return profile(root,user,shop);
  if(page==="support") {
    const tickets=await request("account/tickets");
    root.append(panel("Contact PhoneProof",el("p","Include the step and error message. Leave out customer details, passwords and payment data.","muted"),form([field("kind","Request",{choices:[["SUPPORT","Support"],["ACCOUNT_REMOVAL","Account removal"]]}),field("message","Message",{type:"textarea",minLength:2,maxLength:500})],"Send request",async d=>{await request("account/tickets",d);await refresh();notice("Request sent.");})),
      panel("My requests",table(["Request","Message","Reply"],tickets.map(t=>[badge(t.kind),t.message,t.resolution || "Awaiting reply"]),"No support requests.")));return;
  }
  if(!shop || shop.status!=="APPROVED")return application(root,shop);
  if(page==="overview")return overview(root);
  if(page==="invite")return invitation(root);
  if(page==="credits")return credits(root);
  if(page==="transactions")return transactions(root);
  if(page==="customers")return paged(root,{headings:["Customer reference","Shared inspections","Last shared"],fetch:p=>request("shop/customers?"+p),row:r=>[r.reference,r.inspections,when(r.last_shared_at)],limit:50,empty:"No customers have shared inspections."});
  return listSessions(root,page==="reports");
}
