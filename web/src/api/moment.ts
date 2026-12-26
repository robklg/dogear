/** A moment as the local time of a place this many minutes from UTC, with its offset, as RFC 3339 writes it. */
export function withOffset(moment: string, offsetMinutes: number): string {
  const local = new Date(Date.parse(moment) + offsetMinutes * 60_000).toISOString().slice(0, -1);
  const distance = Math.abs(offsetMinutes);
  const hours = String(Math.floor(distance / 60)).padStart(2, "0");
  const minutes = String(distance % 60).padStart(2, "0");
  return `${local}${offsetMinutes < 0 ? "-" : "+"}${hours}:${minutes}`;
}
