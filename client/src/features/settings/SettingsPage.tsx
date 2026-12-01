import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { NotSignedIn } from "../../account/messages";
import { getMe } from "../../api/client";
import { InvitationsSection } from "./InvitationsSection";
import { LearnersSection } from "./LearnersSection";
import { PAGE_NAME, settingsText as text } from "./text";

/** The Settings page. The owner has the sections for learners and invitations here (story E02-008). Other learners
 * have no settings on this page yet: their settings come with story E16-005. */
export function SettingsPage() {
  const me = useQuery({ queryKey: ["me"], queryFn: ({ signal }) => getMe(signal) });
  if (me.data === null) return <NotSignedIn title={text.title} pageName={PAGE_NAME} />;
  return (
    <main>
      <h1>{text.title}</h1>
      {me.data?.role === "owner" && (
        <>
          <LearnersSection />
          <InvitationsSection />
        </>
      )}
      {me.data && me.data.role !== "owner" && <p>{text.noSettingsYet}</p>}
      <p>
        <Link to="/">{text.backHome}</Link>
      </p>
    </main>
  );
}
