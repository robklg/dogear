const REGIONAL_INDICATOR_A = 0x1f1e6;
const LETTER_A = "A".charCodeAt(0);

/**
 * The flag of the region where a language is most spoken, as the emoji of two
 * regional indicators; the code in capitals where the language has no region.
 */
export function flagOf(code: string): string {
  const region = regionOf(code);
  return region === null
    ? code.toUpperCase()
    : String.fromCodePoint(...Array.from(region, (letter) => REGIONAL_INDICATOR_A + letter.charCodeAt(0) - LETTER_A));
}

const LANGUAGE_CODE = /^[a-z]{2,3}$/i;

function regionOf(code: string): string | null {
  // A well-formed code never makes the constructor throw.
  if (!LANGUAGE_CODE.test(code)) {
    return null;
  }
  const region = new Intl.Locale(code).maximize().region;
  return region !== undefined && /^[A-Z]{2}$/.test(region) ? region : null;
}
