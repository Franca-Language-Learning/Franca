// The interface text of the Settings page and the owner's sections for learners and invitations (story E02-008).
// The text follows the writing rules in the language-standard skill, and an independent agent reviews it.

/** The page's name, as the home page's link and the sign-in messages name it. */
export const PAGE_NAME = "Settings";

export const settingsText = {
  title: "Settings",
  noSettingsYet: "There are no settings for your account here yet.",
  backHome: "Back to the home page",
};

export const learnersText = {
  heading: "Learners",
  intro:
    "These are the people who have an account on your Franca. If you switch off someone’s account, they are signed out on all their devices. They cannot sign in again until you switch the account back on.",
  loading: "Loading the learners…",
  notLoaded: "The learners could not be loaded. Reload this page to try again.",
  you: (name: string) => `${name} (you)`,
  noGoogleAccount: "No Google account",
  joined: (day: string) => `Joined on ${day}.`,
  switchedOff: "The account is switched off.",
  /** The name of a learner in a button's accessible name. Two learners can have the same name, so the address is added. */
  who: (name: string, email: string | null) => (email ? `${name} (${email})` : name),
  switchOff: "Switch off…",
  switchOffLabel: (who: string) => `Switch off the account of ${who}`,
  switchOffWarning: (name: string) => `${name} will be signed out on all their devices and will not be able to sign in.`,
  confirmSwitchOff: (name: string) => `Switch off ${name}’s account`,
  keepOn: "Keep it on",
  switchOn: "Switch on",
  switchOnLabel: (who: string) => `Switch on the account of ${who}`,
  switchedOffDone: (name: string) => `${name}’s account is switched off.`,
  switchedOnDone: (name: string) => `${name}’s account is switched on. They need to sign in again on their devices.`,
  switchOffFailed: "The account could not be switched off. Please try again.",
  switchOnFailed: "The account could not be switched on. Please try again.",
  notFound: "This learner could not be found. Reload this page to see the current list.",
  /** The end of the sentence "before you can ...", for the sign-in-again message. */
  signInAgainToSwitchOff: "switch off an account",
  signInAgainToSwitchOn: "switch on an account",
};

export const invitationsText = {
  heading: "Invitations",
  loading: "Loading the invitations…",
  notLoaded: "The invitations could not be loaded. Reload this page to try again.",
  none: "You have not invited anyone yet.",
  invitedOn: (day: string) => `Invited on ${day}.`,
  /** The state of an invitation, from InvitationOut.status, with the day it ends or ended. */
  status: (status: "open" | "accepted" | "withdrawn" | "expired", expires: string) => {
    switch (status) {
      case "open":
        return `Open until ${expires}.`;
      case "accepted":
        return "Accepted.";
      case "withdrawn":
        return "Withdrawn.";
      case "expired":
        return `Expired on ${expires}.`;
    }
  },
  withdraw: "Withdraw",
  withdrawLabel: (email: string) => `Withdraw the invitation for ${email}`,
  withdrawn: (email: string) => `The invitation for ${email} is withdrawn.`,
  withdrawFailed: "The invitation could not be withdrawn. Please try again.",
  notOpen: "This invitation is no longer open, so there is nothing to withdraw.",
  signInAgainToWithdraw: "withdraw an invitation",

  inviteHeading: "Invite someone",
  inviteIntro:
    "Type the address of the person’s Google account. No e-mail is sent, so tell them yourself that they can sign in to Franca with Google. The invitation is open for 14 days.",
  addressLabel: "Address of their Google account",
  addressHint: "For example: name@gmail.com",
  addressMissing: "Type the address of the person’s Google account, such as name@gmail.com.",
  invite: "Invite",
  inviting: "Saving the invitation…",
  invited: (email: string, expires: string) => `${email} is invited. They can sign in with Google until ${expires}.`,
  inviteFailed: "The invitation could not be saved. Check the address and try again.",
  signInAgainToInvite: "invite someone",
};
