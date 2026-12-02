import type { EnglishFirstText } from "../../../../contracts/ui/components";
import { ContentText, useEnglishLayer } from "../en-marks";
import { useCatalogue } from "../messages";

/**
 * Text that the pack gives in English, with the course language where it has it, such as a hint, a remark or the
 * question of a rule step. The course-language text is shown with its EN mark, and English alone is shown as it is.
 */
export function EnglishFirst({ text }: { text: EnglishFirstText }) {
  const { lang } = useCatalogue();
  if (text.tl) return <ContentText text={{ tl: text.tl, en: text.en }} kind="sentence" lang={lang} role="content" />;
  return <span lang="en">{text.en}</span>;
}

/** The text of an EnglishFirst as it is shown, with its lang, for a place that cannot hold an EN mark, such as a button. */
export function useShownEnglishFirst(text: EnglishFirstText): { text: string; lang: string } {
  const { lang } = useCatalogue();
  const { showAllEnglish } = useEnglishLayer();
  return text.tl && !showAllEnglish ? { text: text.tl, lang } : { text: text.en, lang: "en" };
}
