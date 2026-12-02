import { Button, Dialog } from "../../components/controls";
import { RuleCardActivity } from "./RuleCardActivity";
import { pageText } from "./text";

/**
 * The rule card that the answer on the last rung of the help ladder links to, in a dialog (story E15-004). grammarKey
 * is the grammar point whose card is open, or null when the dialog is closed.
 */
export function RuleCardDialog({ language, lang, grammarKey, onClose }: { language: string; lang: string; grammarKey: string | null; onClose: () => void }) {
  return (
    <Dialog title={pageText("activity.rule_card")} isOpen={grammarKey !== null} onClose={onClose}>
      {grammarKey !== null && <RuleCardActivity language={language} grammarKey={grammarKey} lang={lang} heading={null} inDialog />}
      <Button label={pageText("lesson.close_rule_card")} variant="secondary" onPress={onClose} />
    </Dialog>
  );
}
