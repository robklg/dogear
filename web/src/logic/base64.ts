// Base64 of bytes, for a body of JSON that carries a photo.

const CHUNK = 0x8000;

/** The bytes in base64, with padding. */
export function base64Of(bytes: Uint8Array): string {
  let binary = "";
  for (let at = 0; at < bytes.length; at += CHUNK) {
    binary += String.fromCharCode(...bytes.subarray(at, at + CHUNK));
  }
  return btoa(binary);
}
