import type { PromptText, TextKind } from "../../../../contracts/ui/components";
import { ContentText } from "../en-marks";

/**
 * Text from the pack that may be in the course language, in English or both, such as the prompt of a typed answer or
 * the cue of a retrieval card. Course-language text is shown with its EN mark, and English alone is shown as it is.
 * Nothing is shown when the pack has neither.
 */
export function PromptLine({ prompt, lang, kind = "sentence" }: { prompt: PromptText; lang: string; kind?: TextKind }) {
  if (prompt.tl !== null) {
    return <ContentText text={{ tl: prompt.tl, ...(prompt.en !== null && { en: prompt.en }) }} kind={kind} lang={lang} role="content" />;
  }
  return prompt.en === null ? null : <span lang="en">{prompt.en}</span>;
}
