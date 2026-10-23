# Admin request: three months of Gemini and Fireflies meeting records

## What I am asking for

Please give the following user read and download access to company meeting records stored in
Google Workspace and Fireflies:

- **Name:** `[YOUR NAME]`
- **Work email:** `[YOUR WORK EMAIL]`
- **Meeting-date window:** `[START DATE]` through `[END DATE]`, inclusive

Set `[START DATE]` to exactly three months before `[END DATE]`. Use the date on which the meeting
happened to decide whether a record is in scope. For example, if the window ends on September 18,
2026, include meetings from June 18, 2026 through September 18, 2026.

For meetings in that window, “meeting records” means:

- Gemini “Take notes for me” documents;
- Google Meet transcripts, when a separate transcript was created; and
- Fireflies transcripts, summaries, notes, action items, and recordings.

Include every record in the date window, including recurring meetings and meetings owned by
different employees. Do not include meetings outside the window. Please list any in-scope records
that company policy requires you to exclude, rather than silently leaving gaps.

I do not need anyone's password or personal API key. Please grant access to my own work account.
Viewer access is sufficient in Google Drive. In Fireflies, I need permission to search, open, and
download the shared records. I do not need permission to edit or delete meeting content.

## Part 1: Google Meet notes created by Gemini

Gemini meeting notes are Google Docs. Google normally saves each document in the meeting
organizer's Google Drive under the **Google Meet** folder and attaches it to the Calendar event.
Older material may be under **Meet Recordings** or **Legacy Meet Recordings**.

### A. Create a location containing only the three-month collection

1. In Google Drive, create a dedicated Shared drive named
   **Meeting Records — `[START DATE]` to `[END DATE]`**.
2. Inside it, create these folders:
   - **Gemini Meeting Notes**
   - **Google Meet Transcripts**
3. Add `[YOUR WORK EMAIL]` to this Shared drive as a **Viewer**.
4. Add the employees responsible for collecting the records as **Content managers**.
5. Do not place documents from outside the stated date window in this Shared drive.

If the company's Google Workspace edition or policy does not allow Shared drives, create a regular
Drive folder owned by a durable company operations account, use the same name and subfolders, and
share it with `[YOUR WORK EMAIL]` as a Viewer.

### B. Collect all in-scope Gemini notes and Meet transcripts

This must cover every employee account that organized a meeting during the date window. A Google
Workspace administrator role by itself does not make all users' Drive documents visible to my
account.

1. Make a list of employees who organized meetings or started Gemini note-taking between
   `[START DATE]` and `[END DATE]`.
2. For each organizer, inspect these Drive locations:
   - **Google Meet**;
   - **Meet Recordings**; and
   - **Legacy Meet Recordings**.
3. Select every Gemini notes Doc and separate Google Meet transcript whose meeting date falls in
   the window.
4. Move each selected document into the matching folder in the dedicated Shared drive.
   - Moving is preferred because the existing document URL remains the durable record.
   - If policy prevents moving a document, share it directly with `[YOUR WORK EMAIL]` as a
     **Viewer**.
5. Include in-scope instances of recurring meetings.
6. Include in-scope records organized by departed or suspended users through the organization's
   normal Drive ownership-transfer or former-user recovery process.
7. Do not include unrelated Drive files or meeting records outside the window.
8. Record any in-scope document that could not be moved or shared, including its meeting title,
   date, owner, and reason.

The administrator can ask each organizer to perform steps 2–4 if central Drive administration does
not provide a safe way to do this in bulk.

### C. Test Google access

1. Choose one Gemini notes Doc near the beginning of the date window.
2. Choose one Gemini notes Doc near the end of the date window.
3. Choose one separate Google Meet transcript, if the organization uses Meet transcription.
4. While signed in as `[YOUR WORK EMAIL]`, confirm that each selected record can be:
   - found in the dedicated Shared drive or folder;
   - opened without requesting access; and
   - downloaded or copied.
5. Confirm that a meeting record dated before `[START DATE]` is not present in the collection.

No organization-wide Gemini sharing change is required for this request because it concerns a
fixed historical window. Seeing a notes attachment on a Calendar event is not a substitute for
Drive permission to open the document.

## Part 2: Fireflies meeting records

Fireflies access depends on both workspace membership and each meeting's privacy setting. Adding me
to the workspace is necessary, but it does not expose meetings left as **Only Owner** or otherwise
private.

### A. Add me to each Fireflies workspace that contains in-scope records

Repeat these steps for every company Fireflies workspace containing meetings in the date window.

1. Sign in to [Fireflies](https://app.fireflies.ai/).
2. Go to **Settings → Team → Teammates and groups**. The profile menu's **My Team** option reaches
   the same page in some versions of the interface.
3. Select **Invite Teammate**.
4. Enter `[YOUR WORK EMAIL]` and send the invitation.
5. Ask me to open the invitation and select **Join Team → Accept Invitation**.
6. Confirm that my account appears as an active teammate.
7. Keep me as a regular teammate if that role can open and download the shared meeting records. If
   the workspace plan restricts those actions to administrators, assign the minimum role that
   provides them.

Fireflies may count the user as a paid seat. Please approve the seat rather than sharing another
person's login.

### B. Create a private three-month collection

Do not change the workspace-wide meeting privacy default. That could expose meetings outside the
requested window.

1. In the Fireflies Notebook, create a **Private channel** named
   **Meeting Records — `[START DATE]` to `[END DATE]`**.
2. Add `[YOUR WORK EMAIL]` as a member of that private channel.
3. Search for meetings whose meeting date falls between `[START DATE]` and `[END DATE]`, inclusive.
4. Add every accessible in-scope meeting to the private channel.
5. Include recurring-meeting instances only when their individual meeting date falls in the
   window.
6. Do not add meetings dated before `[START DATE]` or after `[END DATE]`.

### C. Handle meetings that remain private

Fireflies administrators can search publicly accessible workspace meetings, but a private meeting
may remain invisible unless the administrator participated in it or belongs to its private channel.
For each in-scope meeting that the administrator cannot add:

1. Ask the meeting owner to open the meeting recap from their Fireflies feed or Notebook.
2. Select **Share**.
3. Enter `[YOUR WORK EMAIL]` under **Specific People** and select **Invite**, or add the meeting to
   the private three-month channel if Fireflies offers that option to the owner.
4. Repeat for every private meeting in the date window.
5. Record any in-scope meeting the owner or administrator cannot recover, including its title,
   date, owner, and reason.

Do not change a meeting to **Teammates & Anyone with the link**. That option can expose it outside
the company and is unnecessary for this request.

### D. Confirm Fireflies access

1. While signed in as `[YOUR WORK EMAIL]`, open the private three-month channel.
2. Open one meeting near the beginning of the date window and one near the end.
3. For each meeting, confirm access to:
   - transcript;
   - summary and notes;
   - action items; and
   - audio or video recording, when one exists.
4. Download a transcript and summary as a test.
5. Confirm that meetings outside the date window are not in the private collection.
6. If opening works but downloading does not, enable transcript and recording downloads for my
   role or assign the minimum Fireflies role that provides them.

## Completion checklist to send back

Please reply with this checklist. Do not include passwords, cookies, API keys, or access tokens.

```text
Scope
[ ] Meeting-date window is [START DATE] through [END DATE], inclusive

Google Workspace
[ ] [YOUR WORK EMAIL] is a Viewer of the dedicated three-month collection
[ ] In-scope Gemini notes were collected across all organizer accounts
[ ] In-scope Google Meet transcripts were collected
[ ] In-scope departed-user records were included
[ ] Beginning-of-window and end-of-window access tests passed
[ ] An out-of-window record was confirmed absent

Fireflies
[ ] [YOUR WORK EMAIL] joined each workspace containing in-scope records
[ ] The private three-month channel was created and shared
[ ] All accessible in-scope meetings were added
[ ] In-scope private meetings were shared directly or their exclusions were documented
[ ] Transcript and summary download tests passed
[ ] An out-of-window meeting was confirmed absent

Exceptions
[ ] No exceptions
or
[ ] Exceptions are listed by meeting title, date, owner, system, and reason
```

## Official references

- [Google Workspace Admin: Let Google Meet AI take notes for my users](https://knowledge.workspace.google.com/admin/meet/let-google-meet-ai-take-notes-for-my-users)
- [Google Meet Help: “Take notes for me”](https://support.google.com/meet/answer/14754931)
- [Google Workspace Admin: Turn meeting transcription on or off](https://knowledge.workspace.google.com/admin/meet/turn-meeting-transcription-on-or-off)
- [Fireflies: Invite teammates](https://guide.fireflies.ai/articles/1728995515-invite-teammates-using-an-invite-link)
- [Fireflies: Configure meeting recap privacy](https://guide.fireflies.ai/articles/5319481450-how-to-configure-privacy-settings-for-your-meeting-recaps)
- [Fireflies: Post-meeting admin controls](https://guide.fireflies.ai/articles/6920296475-learn-about-post-meeting-admin-controls-for-team-meetings)
