import {activityPanel, request, button, link, panel, stats, group, when, label, badge, money, table, field, form, dialog, close, decide, refresh, paged, showInspection, notice} from "./portal-ui.js";

export const adminPages={overview:"Overview",shops:"Shop applications",inspections:"Inspections",reports:"Reports",users:"Accounts",subscriptions:"Subscriptions",packages:"Packages",payments:"Payments",audit:"Audit history",support:"Support",settings:"System settings"};
const choice=(key,title,values)=>field(key,title,{choices:[["","All"],...values.map(s=>[s,label(s)])]});
const providerName=p=>({creem:"Creem Test Mode",creem_live:"Creem Live",development:"Development sandbox",safepay:"Safepay Sandbox"})[p] || label(p);
function shopActions(s) {
  const actions=group();
  const change=(title,status,reason)=>button(title,()=>decide(title,s.name+" · "+s.city,r=>request("admin/shops/"+s.id+"/decision",{status,reason:r}),reason));
  if(s.status!=="APPROVED")actions.append(change("Approve","APPROVED",false));
  if(s.status==="PENDING")actions.append(change("Reject","REJECTED",true));
  if(s.status==="APPROVED")actions.append(change("Suspend","SUSPENDED",true));
  return actions;
}
async function overview(root) {
  const [base,p,shops,audit,activity]=await Promise.all([request("admin/overview"),request("admin/platform"),
    request("admin/shops?status=PENDING"),request("admin/audit"),activityPanel("admin/activity")]);
  root.append(stats([["Registered accounts",base.users],["Signed in · last 30 days",base.recently_signed_in_users],["Active subscriptions",base.active_subscriptions],["Shared & personal inspections",base.inspections],["Signed reports",base.signed_reports],["Shops awaiting review",p.shop_states.PENDING || 0]]),
    panel("Applications awaiting review",table(["Shop","City","Submitted","Review"],shops.slice(0,5).map(s=>[s.name,s.city,when(s.created_at),shopActions(s)]),"All applications have been reviewed.")),
    activity,
    panel("Settlements",table(["Environment","Currency","Gross","Refunds","Net collected"],Object.entries(p.collection_totals_by_currency).sort().flatMap(([currency,totals])=>Object.entries(totals).map(([name,amounts])=>[
      name==="sandbox"?"Sandbox":"Live",currency,money(amounts.gross_minor,currency),money(amounts.refunded_minor,currency),money(amounts.net_collected_minor,currency)
    ])))),
    panel("Payments",table(["Provider","Status","Orders","Total"],p.transactions.map(t=>[providerName(t.provider),badge(t.status),t.orders,money(t.amount_minor,t.currency)]),"No payment activity.")),
    panel("Credit movements",table(["Entry","Quantity"],Object.entries(p.credit_movements).map(([k,v])=>[label(k),v]),"No credit movements.")),
    panel("Recent activity",table(["Action","Time"],audit.slice(0,6).map(a=>[label(a.event),when(a.created_at)]),"No audit events.")));
}
async function packages(root) {
  const [rows, plans] = await Promise.all([request("admin/credit-offers"), request("admin/plans")]);
  root.append(panel("Package versions",table(["Package","Version","Audience","Price","Credits","Availability",""],rows.map(o=>[
    o.name,o.id,label(o.audience),money(o.amount_minor,o.currency),o.quantity,o.active?"Available":"Hidden",
    button(o.active?"Deactivate":"Activate",()=>decide(o.active?"Deactivate package":"Activate package",o.name,()=>request("admin/credit-offers/"+o.id+"/availability",{active:!o.active})))
  ]))));
  root.append(button("Create package version",()=>dialog("New package version",form([
    field("name","Package name",{maxLength:100}),field("id","Version ID",{placeholder:"business-basic-v2",pattern:"[a-z0-9\\-]{3,48}"}),
    field("audience","Audience",{choices:[["SHOP","Shop"],["PERSONAL","Personal"]]}),field("price","PKR price",{type:"number",min:0.01,step:0.01,max:9999999.99}),
    field("quantity","Credits",{type:"number",min:1,max:10000,step:1})],"Create version",async d=>{
      const [whole,fraction=""]=d.price.split(".");
      await request("admin/credit-offers",{id:d.id,name:d.name,audience:d.audience,quantity:Number(d.quantity),amount_minor:Number(whole)*100+Number(fraction.padEnd(2,"0"))});
      close();await refresh();notice("Package version created.");
    }))));
  const standardPlans = plans.filter(p => !p.is_credit_offer);
  root.append(panel("Subscription & single-report plans",
    table(["Plan","ID","Price","Reports","Days","Status"],standardPlans.map(p=>[
      p.name,p.id,`${p.currency} ${p.price}`,p.report_limit,p.period_days || "Single report",p.active?"Active":"Inactive"
    ]),"No subscription or single-report plans configured."),
    button("Configure plan",()=>dialog("Configure plan",form([
      field("id","Plan ID",{placeholder:"dealer-monthly",pattern:"[a-z0-9_\\-]{2,50}"}),
      field("name","Plan name",{maxLength:100}),
      field("price","PKR price",{type:"number",min:0,step:0.01,max:9999999.99}),
      field("report_limit","Report limit",{type:"number",min:1,max:100000,step:1}),
      field("period_days","Duration days (0 = single report)",{type:"number",min:0,max:366,step:1,value:"30"}),
      field("active","Status",{choices:[["true","Active"],["false","Inactive"]]})
    ],"Save plan",async d=>{
      await request("admin/plans",{id:d.id,name:d.name,price:d.price,report_limit:Number(d.report_limit),period_days:Number(d.period_days),active:d.active==="true"});
      close();await refresh();notice("Plan saved.");
    })))));
}
function inspections(root,reports) {
  const fields=[field("q","Model, inspection or report ID",{required:false}),field("shop_id","Shop ID",{required:false}),field("start","From",{type:"date",required:false}),field("end","To",{type:"date",required:false})];
  if(!reports)fields.push(choice("status","State",["DRAFT","DIAGNOSTICS_IN_PROGRESS","PAUSED","FINALIZED","CANCELLED"]));
  return paged(root,{fields,limit:50,headings:["Device","Shop","State","Created",""],fetch:p=>{if(reports)p.set("status","FINALIZED");return request("admin/inspections?"+p);},
    row:r=>[r.model,r.shop || "Personal",badge(r.state),when(r.created_at),button("View evidence",()=>showInspection("admin/inspections/"+r.id,false))]});
}
async function payments(root) {
  const b=await request("admin/billing");
  root.append(panel("Recent orders",table(["Customer","Reference","Provider","Amount","Status","Fulfilment",""],b.transactions.map(t=>[
    t.user_email || t.user_id,t.provider_reference || t.id,providerName(t.provider),t.currency+" "+t.amount,badge(t.status),
    badge(t.fulfillment_status),t.status==="PENDING" ? button("Reconcile",async()=>{
      const result=await request("admin/payments/"+t.id+"/reconcile",{});
      await refresh();
      notice("Order status · "+label(result.status));
    }) : "—"
  ]))),
    panel("Active & historical subscriptions",table(["Customer","Plan","Status","Usage","Expires"],b.subscriptions.map(s=>[
      s.user_email || s.user_id,s.plan_name || s.plan_id,badge(s.status),`${s.reports_used ?? 0} / ${s.report_limit ?? "—"}`,when(s.expires)
    ]),"No subscription records yet.")),
    panel("Refund requests",table(["Transaction","Amount","Reason","Status","Review"],b.refunds.map(r=>{
      const ops=group();
      if(["PENDING","REQUESTED"].includes(r.status))ops.append(button("Approve refund",()=>decide("Approve refund",r.reason,()=>request("admin/refunds/"+r.id+"/approve",{}))),button("Reject refund",()=>decide("Reject refund",r.reason,reason=>request("admin/refunds/"+r.id+"/reject",{reason}),true)));
      return [r.transaction_id,r.amount,r.reason,badge(r.status),ops];
    }),"No refund requests.")),
    panel("Payment verification",table(["Transaction","Provider","Attempts","Last check","Error"],b.payment_attempts.map(a=>[a.transaction_id,a.provider,a.verification_count,when(a.last_checked_at),a.last_error || "—"]),"No verification attempts.")));
}
export async function renderAdmin(page,root) {
  if(page==="overview")return overview(root);
  if(page==="shops")return paged(root,{limit:100,fields:[choice("status","Status",["PENDING","APPROVED","REJECTED","SUSPENDED"])],fetch:p=>request("admin/shops?"+p),headings:["Shop","City","Status","Reason","Review"],row:s=>[s.name,s.city,badge(s.status),s.reason || "—",shopActions(s)]});
  if(page==="inspections" || page==="reports")return inspections(root,page==="reports");
  if(page==="users")return paged(root,{limit:100,fields:[field("q","Name or email",{required:false}),choice("role","Role",["buyer","system_admin"]),field("activity","Activity",{choices:[["","All accounts"],["recent","Signed in during the past 30 days"],["never","No sign-in recorded"],["suspended","Suspended"]]})],fetch:p=>request("admin/users?"+p),headings:["Email","Name","Role","Verified","Active plan","Credits","Inspections","Status","Joined","Last sign-in",""],row:u=>[
    u.email,u.display_name || "—",label(u.role),u.email_verified?"Verified":"Unverified",
    u.active_subscription ? u.active_subscription.plan_name : "None",u.credit_balance ?? 0,u.inspections_count ?? 0,
    u.suspended?"Suspended":"Enabled",when(u.created_at),u.last_sign_in_at?when(u.last_sign_in_at):"No sign-in recorded",
    u.role==="system_admin"?"Operator-managed":button(u.suspended?"Reactivate":"Suspend",()=>decide(u.suspended?"Reactivate account":"Suspend account",u.email,reason=>request("admin/users/"+u.id+"/status",{suspended:!u.suspended,reason}),true))
  ]});
  if(page==="subscriptions")return paged(root,{limit:50,fields:[field("q","User email or plan",{required:false}),choice("status","Status",["ACTIVE","EXPIRED","CANCELLED","SUSPENDED"])],fetch:p=>request("admin/subscriptions?"+p),headings:["User","Plan","Status","Usage","Period","Renewal / Cancel","Provider"],row:s=>[
    s.user_email,s.plan_name || s.plan_id,badge(s.status),`${s.reports_used} / ${s.report_limit}`,
    `${when(s.current_period_start)} – ${when(s.current_period_end)}`,
    s.cancel_at_period_end ? "Cancels at end" : (s.next_plan_id ? "Next: " + s.next_plan_id : "Manual renewal"),
    s.provider === "development" ? "Sandbox" : (s.provider ? label(s.provider) : "Legacy"),
  ],empty:"No subscription records match these filters."});
  if(page==="packages")return packages(root);
  if(page==="payments")return payments(root);
  if(page==="support")return paged(root,{limit:100,fetch:p=>request("admin/tickets?"+p),
    headings:["Request","Received","Account ID","Message","Reply"],row:t=>[badge(t.kind),when(t.created_at),t.account_id,t.message,
      t.resolution || button("Reply",()=>decide("Send reply",t.message,reason=>request("admin/tickets/"+t.id+"/resolve",{reason}),true))]});
  if(page==="audit")return paged(root,{limit:100,fields:[field("q","Action",{required:false})],fetch:p=>request("admin/audit?limit=100&"+p),headings:["Time","Action","Actor","Target"],row:a=>[when(a.created_at),label(a.event),a.actor_id || "System",a.inspection_id || a.data?.shop_id || a.data?.target || a.data?.transaction_id || "—"]});
  const config=await request("admin/platform");
  root.append(panel("Environment",table(["Setting","Value"],[["Deployment",label(config.environment)],["Rubric version",config.rubric_version],["Development payments",config.sandbox_payments?"Enabled":"Disabled"],["Advertising",config.advertising_enabled?"Enabled":"Disabled"]])),
    panel("Operator tools",link("Manage legacy plans and promotions","/admin/tools","button quiet")));
}
