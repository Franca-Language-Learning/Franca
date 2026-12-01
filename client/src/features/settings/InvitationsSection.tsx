import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { Button, FieldError, Form, Input, Label, Text, TextField } from "react-aria-components";
import { SignInAgain } from "../../account/messages";
import { ApiError, createInvitation, type Invitation, listInvitations, needsRecentSignIn, withdrawInvitation } from "../../api/client";
import { formatDay } from "../../format";
import { invitationsText as text, PAGE_NAME } from "./text";

// The pattern of InvitationRequest.email in contracts/openapi.yaml, so that the server does not refuse the address.
const ADDRESS = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function withdrawFailure(error: unknown) {
  if (needsRecentSignIn(error)) return <SignInAgain action={text.signInAgainToWithdraw} pageName={PAGE_NAME} />;
  if (error instanceof ApiError && error.status === 404) return <p role="alert">{text.notOpen}</p>;
  return <p role="alert">{text.withdrawFailed}</p>;
}

function InvitationItem({ invitation, onWithdrawn }: { invitation: Invitation; onWithdrawn: (email: string) => void }) {
  const queryClient = useQueryClient();
  const withdraw = useMutation({
    mutationFn: () => withdrawInvitation(invitation.id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["invitations"] });
      onWithdrawn(invitation.email);
    },
  });
  const expires = formatDay(invitation.expiresAt);
  return (
    <li>
      <h3>{invitation.email}</h3>
      <p>
        {text.invitedOn(formatDay(invitation.createdAt))} {text.status(invitation.status, expires)}
      </p>
      {withdraw.isError && withdrawFailure(withdraw.error)}
      {invitation.status === "open" && (
        // Not disabled while the request is open, because a disabled button loses the focus. A second press is ignored.
        <Button onPress={() => withdraw.isPending || withdraw.mutate()} aria-label={text.withdrawLabel(invitation.email)}>
          {text.withdraw}
        </Button>
      )}
    </li>
  );
}

function InviteForm() {
  const queryClient = useQueryClient();
  const [address, setAddress] = useState("");
  const invite = useMutation({
    mutationFn: () => createInvitation(address.trim()),
    onSuccess: async () => {
      setAddress("");
      await queryClient.invalidateQueries({ queryKey: ["invitations"] });
    },
  });
  return (
    <Form
      onSubmit={(event) => {
        event.preventDefault();
        // The Invite button is not disabled while the request is open, because a disabled button loses the focus.
        if (!invite.isPending) invite.mutate();
      }}
    >
      <TextField
        type="email"
        value={address}
        onChange={setAddress}
        isRequired
        maxLength={320}
        validate={(value) => (ADDRESS.test(value.trim()) ? null : text.addressMissing)}
      >
        <Label>{text.addressLabel}</Label>
        <Input spellCheck={false} autoCapitalize="none" />
        <Text slot="description">{text.addressHint}</Text>
        <FieldError>{text.addressMissing}</FieldError>
      </TextField>
      <Button type="submit">
        {text.invite}
      </Button>
      <p role="status">
        {invite.isPending && text.inviting}
        {invite.isSuccess && text.invited(invite.data.email, formatDay(invite.data.expiresAt))}
      </p>
      {invite.isError &&
        (needsRecentSignIn(invite.error) ? <SignInAgain action={text.signInAgainToInvite} pageName={PAGE_NAME} /> : <p role="alert">{text.inviteFailed}</p>)}
    </Form>
  );
}

/** The owner's invitations, newest first, with a way to withdraw an open one and to invite someone (story E02-008).
 * After a withdrawal, the focus is moved to the section's heading, because the button is gone. */
export function InvitationsSection() {
  const headingId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const invitations = useQuery({ queryKey: ["invitations"], queryFn: ({ signal }) => listInvitations(signal) });
  const [announcement, setAnnouncement] = useState("");
  return (
    <section aria-labelledby={headingId}>
      <h2 id={headingId} ref={heading} tabIndex={-1}>
        {text.heading}
      </h2>
      {invitations.isPending && <p role="status">{text.loading}</p>}
      {invitations.isError && <p role="alert">{text.notLoaded}</p>}
      {invitations.data?.length === 0 && <p>{text.none}</p>}
      {invitations.data && invitations.data.length > 0 && (
        <ul>
          {invitations.data.map((invitation) => (
            <InvitationItem
              key={invitation.id}
              invitation={invitation}
              onWithdrawn={(email) => {
                setAnnouncement(text.withdrawn(email));
                heading.current?.focus();
              }}
            />
          ))}
        </ul>
      )}
      <p role="status">{announcement}</p>

      <h3>{text.inviteHeading}</h3>
      <p>{text.inviteIntro}</p>
      <InviteForm />
    </section>
  );
}
