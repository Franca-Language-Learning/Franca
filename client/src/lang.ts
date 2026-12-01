/** The language code of the made-up fixture pack. It is not a registered language. */
const FIXTURE_CODE = "fx";

/**
 * The lang attribute for a pack's language code or variety code from the API, such as "nl" or "nl-be". Other codes
 * are written in the canonical BCP 47 form, so "nl-be" becomes "nl-BE". The fixture language fx is not registered and
 * fails axe's valid-lang rule. It is written as a private-use tag after qaa, which is reserved for local use in ISO 639,
 * so "fx-north" becomes "qaa-x-fx-north". Throws a RangeError for a code that is not well formed.
 */
export function langTag(code: string): string {
  const [language] = code.toLowerCase().split("-");
  const tag = language === FIXTURE_CODE ? `qaa-x-${code.toLowerCase()}` : code;
  const [canonical] = Intl.getCanonicalLocales(tag);
  if (canonical === undefined) throw new RangeError(`${code} is not a language code`);
  return canonical;
}
