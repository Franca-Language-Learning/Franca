// The views of the activities in the lesson player (story E15-001). Each kind of activity content in the API has a
// view. In this story, the views are placeholders, and the entries are replaced one by one in the stories of the
// activities: media with watch and listen (E15-002, E15-016), rule_card with the rule card (E15-004), typed with the
// typed answer (E15-005), choice with the choice activity (E15-006) and retrieval with the retrieval card (E15-007).
// later is an activity type that the player does not show in M1. The contract has the player say that it comes later,
// and the learner can go on, so that entry stays a placeholder.
import type { ComponentType } from "react";
import type { PromptText } from "../../../../contracts/ui/components";
import type { LessonActivity } from "../../api/client";
import { useControlLabel } from "../../components/controls";
import { ContentText } from "../../components/en-marks";
import { Text } from "../../components/messages";
import { ChoiceView } from "./ChoiceView";
import { pageText } from "./text";

export type ActivityKind = LessonActivity["content"]["kind"];

export interface ActivityViewProps {
  activity: LessonActivity;
  /** The lang attribute of the course language. */
  lang: string;
  /** The UUID of the lesson run, or null when the run could not be started. */
  runUuid: string | null;
}

/** The activity's name as its heading, with its EN mark beside it. */
function ActivityHeading({ kind }: { kind: ActivityKind }) {
  const { label, mark } = useControlLabel(pageText(`activity.${kind}`));
  return (
    <span className="activity__heading-row">
      <h3 className="activity__heading">{label}</h3>
      {mark}
    </span>
  );
}

/** The activity's instruction: in the course language with its EN mark, or in English when the pack has no other. */
function Instruction({ prompt, lang }: { prompt: PromptText; lang: string }) {
  if (prompt.tl !== null) {
    return <ContentText text={{ tl: prompt.tl, ...(prompt.en !== null && { en: prompt.en }) }} kind="sentence" lang={lang} role="content" />;
  }
  return <span lang="en">{prompt.en}</span>;
}

/** The placeholder of an activity that is not built yet: its name, its instruction, and a line that says so. No item
 * of the activity is shown, so the opaque keys of recall cards and gaps stay out of the page. */
function Placeholder({ activity, lang }: ActivityViewProps) {
  const { prompt, content } = activity;
  return (
    <div className="activity">
      <ActivityHeading kind={content.kind} />
      {prompt && (prompt.tl !== null || prompt.en !== null) && (
        <p className="activity__instruction">
          <Instruction prompt={prompt} lang={lang} />
        </p>
      )}
      <p className="activity__note">
        <Text {...pageText("lesson.activity_not_built")} kind="sentence" />
      </p>
    </div>
  );
}

/** The choice activity (story E15-006) under the activity's name. */
function Choice(props: ActivityViewProps) {
  return (
    <div className="activity">
      <ActivityHeading kind="choice" />
      <ChoiceView {...props} />
    </div>
  );
}

/** The view of each kind of activity content. */
export const ACTIVITY_VIEWS: Readonly<Record<ActivityKind, ComponentType<ActivityViewProps>>> = {
  media: Placeholder,
  rule_card: Placeholder,
  typed: Placeholder,
  choice: Choice,
  retrieval: Placeholder,
  later: Placeholder,
};

/** The view of the activity, by the kind of its content. */
export function ActivityView(props: ActivityViewProps) {
  const View = ACTIVITY_VIEWS[props.activity.content.kind];
  return <View {...props} />;
}
