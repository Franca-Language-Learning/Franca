// Checks of the component contract in contracts/ui/components.ts. The type checks run in  pnpm typecheck;
// the type check fails if a line marked @ts-expect-error has no type error, which happens if the contract starts
// to allow a value it should reject.
import { describe, expectTypeOf, it } from "vitest";
import type { components as api } from "./api/schema";
import type {
  ButtonProps,
  ChoiceActivityProps,
  Components,
  ContentTextProps,
  EndOfLessonProps,
  EnMarkSetting,
  HelpLadderProps,
  AnswerRemark,
  HelpRung,
  MediaSource,
  PromptText,
  ReviewResultProps,
  ReviewSummaryProps,
  TranscriptWord,
  WatchAndListenProps,
  WordGlossCardProps,
  LessonPlayerProps,
  LessonStatus,
  LessonStep,
  MessageKey,
  RuleCardProps,
  RuleCardSection,
  TextFieldProps,
  TextProps,
  RetrievalCardProps,
  TypedAnswerProps,
  UnitLessonRow,
  UpNextCardProps,
} from "../../contracts/ui/components";

const key = "home.title" as MessageKey;

describe("component contract", () => {
  it("lists the shared components", () => {
    expectTypeOf<keyof Components>().toEqualTypeOf<
      | "Text"
      | "Button"
      | "Link"
      | "TextField"
      | "RadioGroup"
      | "Select"
      | "Checkbox"
      | "Switch"
      | "Tabs"
      | "Dialog"
      | "Popover"
      | "Stack"
      | "Cluster"
      | "Grid"
      | "Panel"
      | "EnMark"
      | "ContentText"
      | "LessonPlayer"
      | "StepNav"
      | "TypedAnswer"
      | "HelpLadder"
      | "ChoiceActivity"
      | "RetrievalCard"
      | "RuleCard"
      | "WordGlossCard"
      | "WatchAndListen"
      | "ReviewResult"
      | "ReviewSummary"
      | "UpNextCard"
      | "UnitRoadmap"
      | "ReviewDue"
      | "UnitOverview"
      | "EndOfLesson"
    >();
  });

  it("a plain string in place of a message key is a type error", () => {
    expectTypeOf<{ messageKey: MessageKey; kind: "label" }>().toMatchTypeOf<TextProps>();
    // @ts-expect-error A plain string is not a message key, so text has to come from the catalogues unless it is cast on purpose.
    const plain: TextProps = { messageKey: "Franca", kind: "label" };
    void plain;
  });

  it("a button has a catalogue label and one of the agreed variants", () => {
    const button: ButtonProps = { label: { messageKey: key }, variant: "primary" };
    void button;
    // @ts-expect-error There is no danger variant: red is not used.
    const red: ButtonProps = { label: { messageKey: key }, variant: "danger" };
    void red;
  });

  it("a text field has to be marked as an answer field or a form field", () => {
    expectTypeOf<TextFieldProps["purpose"]>().toEqualTypeOf<"answer" | "form">();
  });

  it("content text from the pack has its English beside it, not a message key", () => {
    const sentence: ContentTextProps = { text: { tl: "Fixture text.", en: "Fixture text in English." }, kind: "sentence", lang: "fx" };
    void sentence;
    // @ts-expect-error Content text is not looked up in the catalogues, so it has no message key.
    const keyed: ContentTextProps = { messageKey: key, kind: "label", lang: "fx" };
    void keyed;
  });

  it("the help ladder has three rungs and opens them in order", () => {
    expectTypeOf<HelpLadderProps["rung"]>().toEqualTypeOf<0 | 1 | 2 | 3>();
    expectTypeOf<Parameters<HelpLadderProps["onOpen"]>[0]>().toEqualTypeOf<1 | 2 | 3>();
    // @ts-expect-error There is no fourth rung (story E07-008).
    const four: HelpLadderProps["rung"] = 4;
    void four;
  });

  it("a typed answer is checked with Enter and has a verdict but no error state", () => {
    expectTypeOf<NonNullable<TypedAnswerProps["verdict"]>>().toEqualTypeOf<"correct" | "almost" | "wrong">();
    expectTypeOf<ChoiceActivityProps["verdict"]>().toEqualTypeOf<"correct" | "wrong" | null>();
  });

  it("the rule card offers the three depths", () => {
    expectTypeOf<RuleCardProps["depth"]>().toEqualTypeOf<"short" | "full" | "technical">();
  });

  it("the lesson player steps are the six lesson steps", () => {
    expectTypeOf<LessonPlayerProps["steps"][number]["step"]>().toEqualTypeOf<"warm-up" | "input" | "notice" | "practise" | "your-turn" | "wrap-up">();
  });

  // The component contract uses the API's values, so the client passes them on without mapping. A value that changes
  // on one side and not the other is a type error here.
  it("uses the same values as the API contract", () => {
    type Schemas = api["schemas"];
    expectTypeOf<EnMarkSetting>().toEqualTypeOf<Schemas["Preferences"]["enMarks"]>();
    expectTypeOf<LessonStatus>().toEqualTypeOf<Schemas["UnitLesson"]["status"]>();
    expectTypeOf<LessonStep>().toEqualTypeOf<Schemas["Step"]["step"]>();
    expectTypeOf<UnitLessonRow["role"]>().toEqualTypeOf<Schemas["UnitLesson"]["role"]>();
    expectTypeOf<RuleCardProps["depth"]>().toEqualTypeOf<Schemas["RuleCard"]["defaultDepth"]>();
    expectTypeOf<UpNextCardProps["reason"]>().toEqualTypeOf<Schemas["UpNext"]["reason"]>();
    expectTypeOf<LessonPlayerProps["mode"]>().toEqualTypeOf<Schemas["LessonRun"]["mode"]>();
    expectTypeOf<NonNullable<EndOfLessonProps["difficulty"]>>().toEqualTypeOf<NonNullable<Schemas["LessonSummary"]["difficulty"]>>();
    expectTypeOf<NonNullable<TypedAnswerProps["verdict"]>>().toEqualTypeOf<Exclude<Schemas["AttemptResult"]["verdict"], "not_checked">>();
    expectTypeOf<RetrievalCardProps["direction"]>().toEqualTypeOf<Schemas["RetrievalContent"]["direction"]>();
    expectTypeOf<HelpRung>().toEqualTypeOf<Schemas["AnswerSlot"]["rungs"][number]>();
  });

  it("takes the API's text, words and spans unchanged", () => {
    type Schemas = api["schemas"];
    expectTypeOf<PromptText>().toEqualTypeOf<Schemas["Prompt"]>();
    // A picture's description has a course-language text and an English text, either of which may be null, as in the API (story E13-014).
    expectTypeOf<NonNullable<MediaSource["alt"]>>().toEqualTypeOf<NonNullable<Schemas["MediaRef"]["alt"]>>();
    expectTypeOf<TranscriptWord>().toEqualTypeOf<Omit<Schemas["Token"], "no" | "surface">>();
    expectTypeOf<Pick<NonNullable<ContentTextProps["tappableWords"]>[number], "start" | "end">>().toEqualTypeOf<Pick<Schemas["Token"], "start" | "end">>();
    expectTypeOf<NonNullable<ContentTextProps["tappableWords"]>[number]["itemKey"]>().toEqualTypeOf<NonNullable<Schemas["Token"]["itemKey"]>>();
    expectTypeOf<WatchAndListenProps["variant"]>().toEqualTypeOf<Schemas["MediaContent"]["variant"]>();
    expectTypeOf<WatchAndListenProps["speakers"][number]["voice"]>().toEqualTypeOf<Schemas["Speaker"]["voice"]>();
    expectTypeOf<NonNullable<AnswerRemark["span"]>>().toEqualTypeOf<NonNullable<Schemas["Feedback"]["span"]>>();
    expectTypeOf<NonNullable<RuleCardProps["examples"][number]["focus"]>>().toEqualTypeOf<NonNullable<Schemas["RuleExample"]["focus"]>>();
    // Rule-card text is the HTML that the pack builder sanitised, not Markdown (decision record 0009).
    expectTypeOf<RuleCardSection["bodyEnHtml"]>().toEqualTypeOf<Schemas["Explanation"]["bodyEnHtml"]>();
    expectTypeOf<NonNullable<RuleCardSection["bodyTlHtml"]>>().toEqualTypeOf<NonNullable<Schemas["Explanation"]["bodyTlHtml"]>>();
    expectTypeOf<RuleCardSection["section"]>().toEqualTypeOf<Schemas["Explanation"]["section"]>();
    expectTypeOf<RuleCardSection>().not.toHaveProperty("bodyEnMd");
    expectTypeOf<NonNullable<WordGlossCardProps["varietyNote"]>>().toMatchTypeOf<{ en: string }>();
  });

  it("has the help ladder on a choice and the API's review result", () => {
    type Schemas = api["schemas"];
    expectTypeOf<ChoiceActivityProps["ladder"]["available"][number]>().toEqualTypeOf<Schemas["ChoiceContent"]["rungs"][number]>();
    expectTypeOf<ReviewResultProps["gradeName"]>().toEqualTypeOf<Schemas["ReviewResult"]["gradeName"]>();
    expectTypeOf<ReviewResultProps["scheduleUpdated"]>().toEqualTypeOf<Schemas["ReviewResult"]["scheduleUpdated"]>();
    expectTypeOf<ReviewSummaryProps["byKind"][number]["answered"]>().toEqualTypeOf<Schemas["KindCount"]["answered"]>();
  });
});
