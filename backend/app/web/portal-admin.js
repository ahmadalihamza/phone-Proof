import {activityPanel, request, button, link, panel, stats, group, when, label, badge, money, table, field, form, dialog, close, decide, refresh, paged, showInspection, notice} from "./portal-ui.js";

export const adminPages={overview:"Overview",shops:"Shop applications",inspections:"Inspections",reports:"Reports",users:"Accounts",packages:"Packages",payments:"Payments",audit:"Audit history",support:"Support",settings:"System settings"};
const choice=(key,title,values)=>field(key,title,{choices:[["","All"],...values.map(s=>[s,label(s)])]});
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
  root.append(stats([["Accounts",base.users],["Shared & personal inspections",base.inspections],["Signed reports",base.signed_reports],["Shops awaiting review",p.shop_states.PENDING || 0]]),
    panel("Applications awaiting review",table(["Shop","City","Submitted","Review"],shops.slice(0,5).map(s=>[s.name,s.city,when(s.created_at),shopActions(s)]),"All applications have been reviewed.")),
    activity,
    panel("Settlements",table(["Environment","Gross","Refunds","Net collected"],Object.entries(p.collection_totals).map(([name,amounts])=>[
      name==="sandbox"?"Development sandbox":"Verified providers",money(amounts.gross_minor),money(amounts.refunded_minor),money(amounts.net_collected_minor)
    ]))),
    panel("Payments",table(["Provider","Status","Orders","PKR total"],p.transactions.map(t=>[t.provider==="development"?"Development sandbox":t.provider,badge(t.status),t.orders,money(t.amount_minor)]),"No payment activity.")),
    panel("Credit movements",table(["Entry","Quantity"],Object.entries(p.credit_movements).map(([k,v])=>[label(k),v]),"No credit movements.")),
    panel("Recent activity",table(["Action","Time"],audit.slice(0,6).map(a=>[label(a.event),when(a.created_at)]),"No audit events.")));
}
async function packages(root) {
  const rows=await request("admin/credit-offers");
  root.append(panel("Package versions",table(["Package","Version","Audience","Price","Credits","Availability",""],rows.map(o=>[
    o.name,o.id,label(o.audience),money(o.amount_minor),o.quantity,o.active?"Available":"Hidden",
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
}
function inspections(root,reports) {
  const fields=[field("q","Model, inspection or report ID",{required:false}),field("shop_id","Shop ID",{required:false}),field("start","From",{type:"date",required:false}),field("end","To",{type:"date",required:false})];
  if(!reports)fields.push(choice("status","State",["DRAFT","DIAGNOSTICS_IN_PROGRESS","PAUSED","FINALIZED","CANCELLED"]));
  return paged(root,{fields,limit:50,headings:["Device","Shop","State","Created",""],fetch:p=>{if(reports)p.set("status","FINALIZED");return request("admin/inspections?"+p);},
    row:r=>[r.model,r.shop || "Personal",badge(r.state),when(r.created_at),button("View evidence",()=>showInspection("admin/inspections/"+r.id,false))]});
}
async function payments(root) {
  const b=await request("admin/billing");
  root.append(panel("Recent orders",table(["Reference","Provider","Amount","Status","Fulfilment",""],b.transactions.map(t=>[
    t.provider_reference || t.id,t.provider==="development"?"Development sandbox":t.provider,t.currency+" "+t.amount,badge(t.status),
    badge(t.fulfillment_status),t.status==="PENDING" ? button("Reconcile",async()=>{
      const result=await request("admin/payments/"+t.id+"/reconcile",{});
      await refresh();
      notice("Order status · "+label(result.status));
    }) : "—"
  ]))),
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
  if(page==="users")return paged(root,{limit:100,fields:[field("q","Email",{required:false})],fetch:p=>request("admin/users?"+p),headings:["Email","Role","Status",""],row:u=>[u.email,label(u.role),u.suspended?"Suspended":"Active",u.role==="system_admin"?"Operator-managed":button(u.suspended?"Reactivate":"Suspend",()=>decide(u.suspended?"Reactivate account":"Suspend account",u.email,reason=>request("admin/users/"+u.id+"/status",{suspended:!u.suspended,reason}),true))]});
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
