import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { Button } from "react-aria-components";
import { SignInAgain } from "../../account/messages";
import { ApiError, disableLearner, enableLearner, type Learner, listLearners, needsRecentSignIn } from "../../api/client";
import { formatDay } from "../../format";
import { learnersText as text, PAGE_NAME } from "./text";

type Status = Learner["status"];

function changeFailure(error: unknown, to: Status) {
  if (needsRecentSignIn(error)) return <SignInAgain action={to === "disabled" ? text.signInAgainToSwitchOff : text.signInAgainToSwitchOn} pageName={PAGE_NAME} />;
  if (error instanceof ApiError && error.status === 404) return <p role="alert">{text.notFound}</p>;
  return <p role="alert">{to === "disabled" ? text.switchOffFailed : text.switchOnFailed}</p>;
}

/** One learner with their address and state. A learner other than the owner has a button to switch their account off,
 * after a confirmation, or on again. After a change or a cancel, the focus is moved to the learner's button. */
function LearnerItem({ learner, announce }: { learner: Learner; announce: (message: string) => void }) {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const [refocus, setRefocus] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const warningId = useId();
  const name = learner.displayName;
  const who = text.who(name, learner.email);
  const change = useMutation({
    mutationFn: (to: Status) => (to === "disabled" ? disableLearner(learner.uuid) : enableLearner(learner.uuid)),
    onSuccess: async (_nothing, to) => {
      await queryClient.invalidateQueries({ queryKey: ["learners"] });
      setConfirming(false);
      setRefocus(true);
      announce(to === "disabled" ? text.switchedOffDone(name) : text.switchedOnDone(name));
    },
  });

  // The buttons are not disabled while the request is open, because a disabled button loses the focus. A second press
  // is ignored instead.
  const press = (to: Status) => {
    if (!change.isPending) change.mutate(to);
  };

  useEffect(() => {
    if (!refocus) return;
    toggle.current?.focus();
    setRefocus(false);
  }, [refocus]);

  const isOwner = learner.role === "owner";
  const isDisabled = learner.status === "disabled";
  return (
    <li>
      <h3>{isOwner ? text.you(name) : name}</h3>
      <p>{learner.email ?? text.noGoogleAccount}</p>
      <p>{text.joined(formatDay(learner.createdAt))}</p>
      {isDisabled && <p>{text.switchedOff}</p>}
      {change.isError && changeFailure(change.error, change.variables)}
      {!isOwner &&
        (isDisabled ? (
          <Button ref={toggle} onPress={() => press("active")} aria-label={text.switchOnLabel(who)}>
            {text.switchOn}
          </Button>
        ) : confirming ? (
          <p>
            <span id={warningId}>{text.switchOffWarning(name)}</span>{" "}
            {/* The focus is moved past the warning to this button, so the button is described by the warning. */}
            <Button autoFocus onPress={() => press("disabled")} aria-describedby={warningId}>
              {text.confirmSwitchOff(name)}
            </Button>{" "}
            <Button
              onPress={() => {
                change.reset();
                setConfirming(false);
                setRefocus(true);
              }}
            >
              {text.keepOn}
            </Button>
          </p>
        ) : (
          <Button ref={toggle} onPress={() => setConfirming(true)} aria-label={text.switchOffLabel(who)}>
            {text.switchOff}
          </Button>
        ))}
    </li>
  );
}

/** The owner's list of learners, with a way to switch an account off or on (story E02-008). */
export function LearnersSection() {
  const headingId = useId();
  const learners = useQuery({ queryKey: ["learners"], queryFn: ({ signal }) => listLearners(signal) });
  const [announcement, setAnnouncement] = useState("");
  return (
    <section aria-labelledby={headingId}>
      <h2 id={headingId}>{text.heading}</h2>
      <p>{text.intro}</p>
      {learners.isPending && <p role="status">{text.loading}</p>}
      {learners.isError && <p role="alert">{text.notLoaded}</p>}
      {learners.data && (
        <ul>
          {learners.data.map((learner) => (
            <LearnerItem key={learner.uuid} learner={learner} announce={setAnnouncement} />
          ))}
        </ul>
      )}
      <p role="status">{announcement}</p>
    </section>
  );
}
