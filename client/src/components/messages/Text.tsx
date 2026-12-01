import type { Components } from "../../../../contracts/ui/components";
import { ContentText } from "../en-marks";
import { useMessage } from "./MessagesProvider";

/**
 * Interface text from a message key, in the course language with its EN mark (story E13-004). It is ContentText with
 * the text from the catalogue. When the catalogue has the message in English only, the English is shown with no mark.
 */
export function Text({ messageKey, values, kind, role = "interface", enMark }: Components["Text"]) {
  const { tl, en, lang } = useMessage({ messageKey, values });
  if (tl === null) return <span lang="en">{en}</span>;
  return <ContentText text={{ tl, en }} kind={kind} lang={lang} role={role} enMark={enMark} />;
}
