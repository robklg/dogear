const SECOND = 1_000;

function twoDigits(value: number): string {
  return String(value).padStart(2, "0");
}

/** Reading time as minutes and seconds, with the hours in front once there are any: 20:05, 1:02:05. */
export function formatElapsed(milliseconds: number): string {
  const seconds = Math.floor(milliseconds / SECOND);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const tail = twoDigits(seconds % 60);
  return hours === 0
    ? `${String(minutes)}:${tail}`
    : `${String(hours)}:${twoDigits(minutes % 60)}:${tail}`;
}
