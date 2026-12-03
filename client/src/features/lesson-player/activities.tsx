// The views of the activities in the lesson player (story E15-001). Each kind of activity content in the API has a
// view. In that story, the views were placeholders, and the entries are replaced one by one in the stories of the
// activities: media with watch and listen (E15-002, E15-016), rule_card with the rule card (E15-004), typed with the
// typed answer (E15-005, TypedActivity.tsx), choice with the choice activity (E15-006, ChoiceView.tsx) and retrieval
// with the retrieval card (E15-007, RetrievalActivity.tsx).
// later is an activity type that the player does not show in M1. The contract has the player say that it comes later,
// and the learner can go on, so that entry stays a placeholder.
import type { ComponentType } from "react";
import type { PromptText } from "../../../../contracts/ui/components";
import type { LessonActivity } from "../../api/client";
import { ContentText } from "../../components/en-marks";
import { Text } from "../../components/messages";
import { ActivityHeading, type ActivityKind } from "./ActivityHeading";
import { ChoiceView } from "./ChoiceView";
import { RetrievalActivity } from "./RetrievalActivity";
import { RuleCardActivity } from "./RuleCardActivity";
import { pageText } from "./text";
import { TypedActivity } from "./TypedActivity";

export type { ActivityKind } from "./ActivityHeading";

export interface ActivityViewProps {
  activity: LessonActivity;
  /** The course language from the address, such as fx, for the API. */
  language: string;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run that answers are saved in, or null when the run could not be started. */
  runUuid: string | null;
  /** Called when the activity is done in the run: the answer is right, or it came after the answer rung. */
  onDone?: () => void;
}

/** The activity's instruction: in the course language with its EN mark, or in English when the pack has no other. */
function Instruction({ prompt, lang }: { prompt: PromptText; lang: string }) {
  if (prompt.tl !== null) {
    return <ContentText text={{ tl: prompt.tl, ...(prompt.en !== null && { en: prompt.en }) }} kind="sentence" lang={lang} role="content" />;
  }
  return <span lang="en">{prompt.en}</span>;
}

/** The activity's instruction in its paragraph, when the activity has one. */
function ActivityInstruction({ prompt, lang }: { prompt: LessonActivity["prompt"]; lang: string }) {
  if (!prompt || (prompt.tl === null && prompt.en === null)) return null;
  return (
    <p className="activity__instruction">
      <Instruction prompt={prompt} lang={lang} />
    </p>
  );
}

/** The placeholder of an activity that is not built yet: its name, its instruction, and a line that says so. No item
 * of the activity is shown, so the opaque keys of recall cards and gaps stay out of the page. */
function Placeholder({ activity, lang }: ActivityViewProps) {
  const { prompt, content } = activity;
  return (
    <div className="activity">
      <ActivityHeading kind={content.kind} />
      <ActivityInstruction prompt={prompt} lang={lang} />
      <p className="activity__note">
        <Text {...pageText("lesson.activity_not_built")} kind="sentence" />
      </p>
    </div>
  );
}

/** A rule card (story E15-004): the instruction, when there is one, and the card of the activity's grammar point. */
function RuleCardView({ activity, language, lang }: ActivityViewProps) {
  if (activity.content.kind !== "rule_card") return null;
  return (
    <div className="activity">
      <RuleCardActivity
        language={language}
        grammarKey={activity.content.grammarKey}
        lang={lang}
        heading={<ActivityHeading kind="rule_card" />}
        instruction={<ActivityInstruction prompt={activity.prompt} lang={lang} />}
      />
    </div>
  );
}

/** A retrieval card (story E15-007, RetrievalActivity.tsx), with the instruction under its heading. */
function RetrievalView(props: ActivityViewProps) {
  return <RetrievalActivity {...props} instruction={<ActivityInstruction prompt={props.activity.prompt} lang={props.lang} />} />;
}

/** The view of each kind of activity content. */
export const ACTIVITY_VIEWS: Readonly<Record<ActivityKind, ComponentType<ActivityViewProps>>> = {
  media: Placeholder,
  rule_card: RuleCardView,
  typed: TypedActivity,
  choice: ChoiceView,
  retrieval: RetrievalView,
  later: Placeholder,
};

/**
 * The kinds of activity that need an answer before the learner goes on, as LessonPlayerProps.canContinue has it. Their
 * views call onDone. The placeholders and the rule card need no answer. A retrieval card is done after a right answer,
 * or after an answer sent with the answer rung open.
 */
export const NEEDS_ANSWER: ReadonlySet<ActivityKind> = new Set<ActivityKind>(["typed", "choice", "retrieval"]);

/** The view of the activity, by the kind of its content. */
export function ActivityView({ activity, language, lang, runUuid, onDone }: ActivityViewProps) {
  const View = ACTIVITY_VIEWS[activity.content.kind];
  return <View activity={activity} language={language} lang={lang} runUuid={runUuid} {...(onDone && { onDone })} />;
}
