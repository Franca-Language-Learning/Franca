import { langTag } from "../lang";

/**
 * The lang attribute of the made-up fixture language fx, for tests and the browser tests' page. It is the tag that
 * langTag gives for "fx", because "fx" on its own fails axe's valid-lang rule.
 */
export const FIXTURE_LANG = langTag("fx");
