/** Timestamps are shown in India Standard Time, whatever timezone the browser or server runs in. */
const formatter = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: true,
});

/** Formats an ISO timestamp as, for example, "11 Dec 2026, 04:13:47 pm IST". Returns "—" for missing or invalid input. */
export function formatIST(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return `${formatter.format(date)} IST`;
}
