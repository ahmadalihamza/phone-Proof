function openGuide() {
  if (location.hash === "#install") {
    const guide = document.getElementById("install");
    guide.open = true;
    guide.querySelector("summary").focus();
  }
}
window.addEventListener("hashchange", openGuide);
openGuide();

const download = document.getElementById("get-apk");
const progress = document.getElementById("download-progress");
const statusLine = document.getElementById("download-status");
const version = download.href.split("/direct-")[1].split("/")[0];
const expected = document.querySelector("#install code").textContent.trim().toLowerCase();
async function digest(bytes) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,"0")).join("");
}
async function readFile(url, hash) {
  for (let attempt=0; attempt<3; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 90000);
    try {
      const response = await fetch(url, {signal:controller.signal, cache:attempt?"reload":"default"});
      if (!response.ok) continue;
      const bytes = await response.arrayBuffer();
      if (!hash || await digest(bytes) === hash) return bytes;
    } catch { /* Retry only the interrupted part. */ }
    finally { clearTimeout(timer); }
  }
  throw Error("Download could not be verified");
}
download.addEventListener("click", async event => {
  if (download.download) return;
  event.preventDefault();
  if (download.ariaBusy === "true") return;
  download.ariaBusy = "true";
  progress.hidden = false;
  progress.removeAttribute("value");
  statusLine.textContent = "Preparing download…";
  try {
    if (!window.crypto?.subtle) throw Error("Use a secure browser");
    const root = "/apk/"+version+"/";
    const parts = JSON.parse(new TextDecoder().decode(await readFile(root+"parts.json")));
    if (!Array.isArray(parts) || !parts.length || parts.length>40) throw Error();
    const buffers = [];
    progress.max = parts.length;
    for (let i=0; i<parts.length; i++) {
      progress.value = i;
      statusLine.textContent = "Downloading part "+(i+1)+" of "+parts.length;
      buffers.push(await readFile(root+i+".bin", parts[i]));
    }
    progress.value = parts.length;
    statusLine.textContent = "Verifying APK…";
    const apk = new Blob(buffers,{type:"application/vnd.android.package-archive"});
    buffers.length = 0;
    if (await digest(await apk.arrayBuffer()) !== expected) throw Error();
    download.href = URL.createObjectURL(apk);
    download.download = "PhoneProof-Direct-"+version+".apk";
    download.textContent = "Save APK";
    statusLine.textContent = "Verified · Tap Save APK to finish.";
  } catch {
    download.textContent = "Retry download";
    statusLine.textContent = "Couldn’t verify the file. Check your connection and retry in Chrome.";
  } finally {
    progress.hidden = true;
    download.removeAttribute("aria-busy");
  }
});
