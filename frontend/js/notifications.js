export function notify(message, type = "success") {
  const region = document.getElementById("notifications");
  if (!region) {
    throw new Error("The notification region is not available.");
  }

  const notification = document.createElement("div");
  notification.className = `notification notification-${type}`;
  notification.setAttribute("role", type === "error" ? "alert" : "status");
  notification.textContent = message;
  region.append(notification);
  window.setTimeout(() => notification.remove(), 6000);
}
