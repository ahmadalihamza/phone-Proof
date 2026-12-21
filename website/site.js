function openGuide() {
  if (location.hash === "#install") {
    const guide = document.getElementById("install");
    guide.open = true;
    guide.querySelector("summary").focus();
  }
}
window.addEventListener("hashchange", openGuide);
openGuide();
