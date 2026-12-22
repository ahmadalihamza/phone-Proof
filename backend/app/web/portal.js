import {byId, el, request, button, link, panel, group, field, form, dialog, close, handle, notice} from "./portal-ui.js";
import {shopPages, renderShop} from "./portal-shop.js";
import {adminPages, renderAdmin} from "./portal-admin.js";
import {userPages, renderUser} from "./portal-user.js";

const admin=location.pathname==="/admin", userPortal=location.pathname==="/user" || location.pathname==="/account", area=admin?"Administrator":userPortal?"User":"Shopkeeper";
let identity=null, shop=null, generation=0, googleLibrary;
byId("workspace").textContent=area+" dashboard";
byId("close-dialog").onclick=close;
byId("logout").onclick=handle(async()=>{
  await request("/web/auth/logout",{});
  identity=null;shop=null;history.replaceState(null,"",location.pathname);await start();
  if(!identity)notice("Signed out.");
});
function title(value) {
  byId("title").textContent=value;document.title=value+" · PhoneProof "+area;
}
function showSignedOut() {
  byId("session").hidden=true;byId("identity").textContent="";
  byId("nav").replaceChildren();byId("actions").replaceChildren();
}
function loadGoogle() {
  if(!googleLibrary)googleLibrary=new Promise((resolve,reject)=>{
    const script=document.createElement("script");script.src="https://accounts.google.com/gsi/client";script.async=true;
    script.onload=resolve;script.onerror=()=>{googleLibrary=null;script.remove();reject(Error("Google sign-in could not load."));};
    document.head.append(script);
  });
  return googleLibrary;
}
window.deletionGoogle = (host, remove) => googleButton(host, generation, remove);
async function googleButton(host, turn, remove) {
  const [challenge]=await Promise.all([request("auth/google/challenge",{}),loadGoogle()]);
  if(turn!==generation || !host.isConnected)return;
  const receive=handle(async ({credential})=>{
    if(turn!==generation || !host.isConnected)return;
    if(remove) return remove({id_token:credential});
    const authPortal=userPortal?"user":"shop";
    try {await request("/web/auth/"+authPortal+"/google",{id_token:credential});await start();}
    catch(error) {
      if(error.detail?.reason!=="google_link_password_required")throw error;
      dialog("Link Google to your account",form([field("password","PhoneProof password",{type:"password",minLength:12,autocomplete:"current-password"})],"Link and sign in",async d=>{
        await request("/web/auth/"+authPortal+"/google",{id_token:credential,password:d.password});close();await start();
      }));
    }
  });
  google.accounts.id.initialize({client_id:challenge.client_id,nonce:challenge.nonce,callback:res=>receive({credential:res.credential,preventDefault:()=>{}})});
  google.accounts.id.renderButton(host,{theme:"outline",size:"large",text:"continue_with"});
}
async function login(register=false) {
  const turn=++generation;showSignedOut();notice();
  const portalKey=userPortal?"user":"shop";
  byId("context").textContent=area+" workspace";title(register?(userPortal?"Create user account":"Create shop account"):admin?"Administrator sign-in":"Sign in");
  const fields=[field("email","Email",{type:"email",autocomplete:"username"}),field("password","Password",{type:"password",minLength:12,maxLength:128,autocomplete:register?"new-password":"current-password"})];
  if(admin)fields.push(field("otp","Authenticator code",{required:false,inputMode:"numeric",pattern:"[0-9]{6}",autocomplete:"one-time-code"}));
  const f=form(fields,register?"Create account":"Sign in",async data=>{
    if(!data.otp) delete data.otp;
    await request("/web/auth/"+(admin?"admin/password":register?portalKey+"/register":portalKey+"/password"),data);await start();
  },"signin");
  if(!admin)f.append(button(register?"Use existing account":(userPortal?"Create user account":"Create shop account"),()=>login(!register)));
  const root=byId("content");root.replaceChildren(f);root.setAttribute("aria-busy","false");
  const cap=await request("auth/capabilities");
  if(turn!==generation)return;
  if(!register && cap.email_recovery_available)f.append(button("Reset password",()=>dialog("Reset password",form([field("email","Account email",{type:"email"})],"Send reset code",async d=>{
    await request("auth/recovery/request",d);
    const fields=[field("token","Reset code"),field("password","New password",{type:"password",minLength:12,maxLength:128})];
    if(admin)fields.push(field("otp","Authenticator code",{pattern:"[0-9]{6}"}));
    dialog("Choose a new password",form(fields,"Save password",async body=>{await request("auth/recovery/complete",body);close();notice("Password changed. Sign in again.");}));
  }))));
  if(!admin && cap.google_sign_in_available && (await request("/web/auth/options")).google_enabled) {
    const host=el("div");host.id="login-google";f.append(host);
    await googleButton(host,turn);
  }
}
function pages() {
  if(admin)return adminPages;
  if(userPortal)return userPages;
  if(shop?.status==="APPROVED")return shopPages;
  return {overview:"Shop application",profile:"Profile",support:"Support"};
}
async function render() {
  if(!identity)return;
  const turn=++generation, all=pages(), key=location.hash.slice(1);
  const page=Object.hasOwn(all,key)?key:"overview";
  const nav=byId("nav");
  const navItems=Object.entries(all).map(([k,v])=>{
    const a=link(v,"#"+k);if(k===page)a.setAttribute("aria-current","page");return a;
  });
  if(!admin)navItems.push(link(userPortal?"Shopkeeper portal →":"User activity portal →",userPortal?"/shop":"/user"));
  if(admin) {
    const groups={overview:"Workspace",shops:"Operations",subscriptions:"Commerce",audit:"Administration"};
    nav.replaceChildren(...navItems.flatMap(a=>{
      const section=groups[a.hash.slice(1)];
      return section?[el("span",section,"nav-section"),a]:[a];
    }));
  } else nav.replaceChildren(...navItems);
  const active=nav.querySelector("[aria-current]");
  if(active && nav.scrollWidth>nav.clientWidth) {
    const dx=active.getBoundingClientRect().left-nav.getBoundingClientRect().left;
    if(dx<0 || dx+active.offsetWidth>nav.clientWidth)nav.scrollLeft+=dx-12;
  }
  const root=byId("content"), view=el("div");
  title(all[page]);byId("context").textContent=admin?"Platform administration":userPortal?"Personal account":(shop?.name || "Shop workspace");
  byId("actions").replaceChildren();
  if(!admin && !userPortal && page==="overview" && shop?.status==="APPROVED")byId("actions").append(link("New inspection","#invite","button"));
  root.replaceChildren(el("span","Loading…","muted"));root.setAttribute("aria-busy","true");
  try {
    if(admin)await renderAdmin(page,view);else if(userPortal)await renderUser(page,view,identity);else await renderShop(page,view,identity,shop);
    if(turn===generation)root.replaceChildren(view);
  } catch(error) {
    if(turn!==generation)return;
    if(error.status===401){identity=null;await login();notice("Your session expired. Sign in again.",true);return;}
    if(admin && error.status===403 && error.message==="Administrator role required"){
      identity=null;showSignedOut();await start();return;
    }
    root.replaceChildren(panel("Couldn’t load this view",el("p",error.message),button("Try again",start)));
  } finally {if(turn===generation)root.setAttribute("aria-busy","false");}
}
async function start() {
  const turn=++generation;
  let current, profile;
  try {
    current=await request("auth/me");
    if(!admin && !userPortal)profile=(await request("shop/profile")).shop;
  }
  catch(error) {
    if(turn!==generation)return;
    if(error.status===401){identity=null;return login();}
    throw error;
  }
  if(turn!==generation)return;
  identity=current;shop=profile;notice();
  byId("session").hidden=false;byId("identity").textContent=identity.display_name || identity.email;
  if(admin && identity.role!=="system_admin") {
    identity=null;
    byId("nav").replaceChildren();byId("actions").replaceChildren();title("Administrator access required");
    byId("content").replaceChildren(panel("Personal session active",
      el("p","Open Admin in a private window to keep both accounts signed in."),
      group(button("Administrator sign-in",()=>login()),link("Open my account","/user","button quiet"))));
    byId("content").setAttribute("aria-busy","false");return;
  }

  await render();
}
window.portalRefresh=render;window.portalStart=start;
// Keep the current route and unsaved form state when skipping navigation.
document.querySelector(".skip").addEventListener("click",event=>{
  event.preventDefault();
  byId("work").focus();
});
window.addEventListener("hashchange",handle(async()=>{
  close();notice();
  if(identity) {
    byId("work").focus();
    await render();
  }
}));
start().catch(error=>{
  const root=byId("content");
  root.setAttribute("aria-busy","false");
  if(root.querySelector("form")) {
    notice(error.message,true);
    byId("actions").replaceChildren(button("Try again",start));
  } else {
    title("Connection problem");
    root.replaceChildren(panel("Couldn’t open your workspace",el("p",error.message),button("Try again",start)));
  }
});
