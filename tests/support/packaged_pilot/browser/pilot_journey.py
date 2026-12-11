"""One signed-in browser journey across the release's Ask, Goal and Work surfaces."""

from urllib.parse import unquote, urlencode


def click(name, exact=True):
    return {"do": "click", "name": name, "exact": exact}


def contains(value):
    return {"do": "contains", "value": value}


def open_url(url):
    return {"do": "open", "url": url}


def route(**params):
    return "/?" + urlencode(params)


def posted(observation, suffix, kind=None):
    rows = [
        row
        for row in observation["wires"]
        if row["method"] == "POST"
        and row["path"].endswith(suffix)
        and row["code"] < 300
        and (kind is None or row["input"].get("kind") == kind)
    ]
    assert len(rows) == 1, (suffix, kind, [row["path"] for row in rows])
    return rows[0]


class PilotJourney:
    def __init__(self, browser, release_id=None):
        self.browser = browser
        self.release_id = release_id
        self.turns = []
        self.draft_conflicts = []
        self.sessions = {}

    def phase(self, name, steps, *, role="operator"):
        observed = self.browser.perform(
            name, steps, same_width=True, role=role, release_id=self.release_id, timeout=95
        )
        assert not observed["errors"], observed["errors"]
        failed = [row for row in observed["network"] if row["code"] >= 500]
        assert not failed, failed
        if "Another tab saved a different draft" in observed["body"]:
            self.draft_conflicts.append(name)
        return observed

    def sign_in(self):
        for role in ("operator", "reviewer"):
            observed = self.phase("sign-in-" + role, [{"do": "login"}, contains("Home")], role=role)
            self.sessions[role] = observed["session"]
        assert all(s and s["principal"] for s in self.sessions.values()), self.sessions
        assert self.sessions["operator"]["principal"] != self.sessions["reviewer"]["principal"]

    def turn(self, name, text, expected):
        steps = [
            {"do": "type", "role": "textbox", "name": "Ask Fyralis", "value": text},
            click("Send to Fyralis"),
            {"do": "answer", "message": text},
            *(contains(phrase) for phrase in expected),
        ]
        observation = self.phase(name, steps)
        native = posted(observation, "/api/ask")
        payload = native["input"]
        assert (
            payload["goal_id"] == self.goal_id and payload["goal_version_id"] == self.version_id
        ), payload
        assert payload["message_text"] == text
        settled = next(
            row["receipt"]
            for row in observation["wires"]
            if row["receipt"].get("conversation_id") == native["receipt"]["conversation_id"]
            and row["receipt"]["status"] not in ("pending", "running")
        )
        if self.turns:
            assert payload["thread_id"] == self.turns[0]["request"]["thread_id"]
            assert payload["parent_request_id"] == self.turns[-1]["receipt"]["conversation_id"]
        self.turns.append({"request": payload, "receipt": settled})
        return settled

    def ask(
        self,
        *,
        goal_id,
        goal_version,
        title,
        question,
        correction,
        delegate,
        earlier_source,
        corrected_source,
    ):
        self.sign_in()
        resources = self.phase(
            "work-resources",
            [
                click("Work"),
                {"do": "visible", "role": "link", "name": "Work resources", "exact": False},
                {"do": "click", "role": "link", "name": "Work resources", "exact": False},
                {"do": "click", "role": "link", "name": "Run a tool"},
                {"do": "identity", "params": {"view": "work", "resource": "tools"}},
                {"do": "visible", "role": "combobox", "name": "Operation"},
            ],
        )
        assert any(
            row["method"] == "GET"
            and row["path"] == "/api/work/tools"
            and row["code"] == 200
            and row["contextSent"]
            for row in resources["network"]
        ), resources["network"]
        self.phase(
            "work-resources-return",
            [
                {"do": "size", "width": 375, "height": 812},
                {"do": "click", "role": "link", "name": "Back to work"},
                {"do": "identity", "params": {"view": "work"}},
                {"do": "visible", "role": "heading", "name": "Work"},
                {"do": "size", "width": 1440, "height": 900},
                open_url("/"),
            ],
        )
        self.goal_id, self.version_id = str(goal_id), str(goal_version)
        self.goal_url = route(view="company", goal=self.goal_id)
        input_box = {"name": "Ask Fyralis", "role": "textbox"}
        title_prefix = " ".join(title.split()[:6])
        trigger = {"name": "Ask Fyralis about " + title_prefix, "exact": False}
        draft = "Check the receiving record — 東京."
        self.phase(
            "home-to-company-goals",
            [
                {
                    "do": "first-offered",
                    "choices": [{"name": "Review company goals"}, {"name": "Company goals"}],
                },
                {"do": "visible", "role": "combobox", "name": "Filter company goals"},
                contains(title_prefix),
                click("Open goal: " + title_prefix, False),
                contains("Where things stand"),
                {"do": "identity", "params": {"goal": self.goal_id}},
            ],
        )
        self.phase("desktop-goal", [{"do": "goal-typography"}])
        self.phase(
            "mobile-goal", [{"do": "size", "width": 375, "height": 812}, {"do": "goal-typography"}]
        )
        self.phase(
            "goal-dock-private-draft",
            [
                {"do": "click", **trigger},
                {"do": "type", **input_box, "value": draft},
                contains("Where things stand"),
                {"do": "press", **input_box, "key": "Escape"},
                {"do": "focused", **trigger},
                {"do": "click", **trigger},
                {"do": "value", **input_box, "value": draft},
            ],
        )
        self.turn("ask-original", question, ["16 tons"])
        self.phase("read-first-cited-original", [{"do": "original", "value": earlier_source}])
        self.phase("return-from-first-source", [click("Close source"), contains(question)])
        self.turn(
            "ask-correction",
            correction,
            ["15.5 metric tonnes", "17.0 metric tonnes", "bill hold", "incident line", "Noora"],
        )
        self.phase("read-corrected-cited-original", [{"do": "original", "value": corrected_source}])
        self.phase("return-from-correction", [click("Close source"), contains(correction)])
        final = self.turn("ask-delegate", delegate, [])
        self.thread = self.turns[0]["request"]["thread_id"]
        self.conversation = final["conversation_id"]
        self.ask_url = route(thread=self.thread)
        self.assignment = final["message_receipt"]["goal_pursuit"]["pursuit_id"]
        self.work_url = route(view="work", work=self.assignment)
        return {
            "conversation_id": self.conversation,
            "thread_id": self.thread,
            "turns": self.turns,
            "conversation_ids": [turn["receipt"]["conversation_id"] for turn in self.turns],
            "assignment_id": self.assignment,
            "receipt": final,
        }

    def work(
        self, checkpoint, *, goal_id, thread_id, assignment_id, latest_turn, exact_text, title
    ):
        assert (str(goal_id), str(thread_id), str(assignment_id), str(latest_turn)) == (
            self.goal_id,
            self.thread,
            self.assignment,
            self.conversation,
        )
        exact_comment = exact_text

        def work():
            return [
                open_url(self.work_url),
                {"do": "identity", "params": {"view": "work", "work": self.assignment}},
            ]

        attention = "The approved change is saved. Verification was interrupted."
        if checkpoint == "accepted":
            self.phase(
                "accepted-ask-to-work",
                [
                    {
                        "do": "first-offered",
                        "choices": [{"name": "View work"}, {"name": "Open work"}],
                    },
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                    contains("Current step"),
                ],
            )
            returned = self.phase(
                "return-to-same-conversation",
                [
                    click("Return to conversation"),
                    {"do": "identity", "params": {"thread": self.thread}},
                    contains(self.turns[-1]["request"]["message_text"]),
                ],
            )
            assert not [
                r for r in returned["wires"] if r["method"] == "POST" and r["path"] == "/api/ask"
            ]
            self.phase(
                "accepted-goal-to-work",
                [
                    open_url(self.goal_url),
                    contains("Where things stand"),
                    {
                        "do": "first-offered",
                        "choices": [{"name": "Open work"}, {"name": "View work"}],
                    },
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                ],
            )
        elif checkpoint == "waiting-for-reply":
            self.phase(
                "waiting-work", [*work(), contains("Waiting for a reply"), contains("Remaining")]
            )
            self.phase("waiting-ask", [open_url(self.ask_url), contains("Waiting for a reply")])
            self.phase(
                "waiting-goal",
                [
                    open_url(self.goal_url),
                    contains("Waiting for a reply"),
                    {"do": "goal-typography"},
                ],
            )
        elif checkpoint == "steering":
            observed = self.phase(
                "steer-active-step",
                [
                    *work(),
                    contains("Current step"),
                    {
                        "do": "steer-if-offered",
                        "value": "Keep the bill hold open pending reconciliation.",
                    },
                ],
            )
            assert observed["details"][-1]["steering"]["submitted"], observed["details"]
            return posted(observed, "/control", "steer")["input"]
        elif checkpoint == "paused-with-reply":
            self.phase(
                "paused-with-reply", [*work(), {"do": "visible", "name": "Resume assignment"}]
            )
        elif checkpoint in ("pause-assignment", "resume-assignment"):
            pause = checkpoint == "pause-assignment"
            kind = "pause" if pause else "resume"
            observed = self.phase(
                checkpoint,
                [
                    *work(),
                    click("Pause assignment" if pause else "Resume assignment"),
                    {"do": "submitted", "path": "/commands", "kind": kind},
                ],
            )
            return posted(observed, "/commands", kind)["input"]
        elif checkpoint == "approval":
            self.phase(
                "approval-goal",
                [
                    open_url(self.goal_url),
                    contains("Waiting for approval"),
                    {"do": "goal-typography"},
                    {"do": "visible", "name": "Open work"},
                    {"do": "absent", "name": "Approve change"},
                ],
            )
            self.phase(
                "approval-goal-opens-issued-work",
                [
                    {"do": "reload"},
                    contains("Waiting for approval"),
                    click("Open work"),
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                    contains(exact_comment),
                    {"do": "absent", "name": "Approve change"},
                ],
            )
            self.phase("approval-ask", [open_url(self.ask_url), contains("Waiting for approval")])
            self.phase(
                "approval-work-operator",
                [*work(), contains(exact_comment), {"do": "absent", "name": "Approve change"}],
            )
            reviewed = self.phase(
                "reviewer-opens-exact-change",
                [
                    open_url("/"),
                    contains("jira comment create"),
                    click("jira comment create", False),
                    contains(exact_comment),
                    {"do": "visible", "name": "Approve change"},
                    {"do": "absent", "name": "Work"},
                    {"do": "absent", "role": "link", "name": "Work"},
                ],
                role="reviewer",
            )
            detail_paths = {
                row["path"]
                for row in reviewed["network"]
                if row["method"] == "GET"
                and row["code"] == 200
                and row["path"].startswith("/api/decisions/")
            }
            assert len(detail_paths) == 1, detail_paths
            decision = unquote(next(iter(detail_paths)).rsplit("/", 1)[-1])
            exact = self.phase(
                "reviewer-reopens-issued-decision",
                [
                    open_url(route(home="decisions", approval=decision)),
                    contains(exact_comment),
                    {"do": "visible", "name": "Approve change"},
                    {"do": "absent", "name": "Work"},
                    {"do": "absent", "role": "link", "name": "Work"},
                ],
                role="reviewer",
            )
            assert {
                row["path"] for row in exact["network"] if row["path"].startswith("/api/decisions/")
            } == detail_paths
        elif checkpoint == "commit-approval":
            result = self.phase(
                "reviewer-approves-exact-change",
                [
                    click("Approve change"),
                    click("Confirm approval"),
                    {"do": "submitted", "path": "/commit"},
                ],
                role="reviewer",
            )
            assert posted(result, "/commit")["input"]["chosen_option_id"] == "approve"
            return True
        elif checkpoint == "approved":
            self.phase("approved-ask", [open_url(self.ask_url), contains("Approval recorded")])
            self.phase("approved-goal", [open_url(self.goal_url), contains("Approval recorded")])
        elif checkpoint == "interrupted":
            self.phase(
                "interrupted-ask", [open_url(self.ask_url), contains("Verification interrupted")]
            )
            self.phase(
                "interrupted-goal", [open_url(self.goal_url), contains("Verification interrupted")]
            )
            self.phase(
                "interrupted-home-to-work",
                [
                    open_url("/"),
                    contains(attention),
                    click(attention, False),
                    {"do": "visible", "name": "Resume verification"},
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                ],
            )
        elif checkpoint == "revoked":
            self.phase(
                "revoked-work",
                [
                    *work(),
                    contains("Needs attention"),
                    {"do": "absent", "name": "Resume verification"},
                ],
            )
        elif checkpoint == "restored":
            self.phase(
                "restored-home-to-work",
                [
                    open_url("/"),
                    contains(attention),
                    click(attention, False),
                    {"do": "visible", "name": "Resume verification"},
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                ],
            )
        elif checkpoint == "resume-verification":
            observed = self.phase(
                "resume-verification",
                [
                    click("Resume verification"),
                    {"do": "submitted", "path": "/commands", "kind": "resume_verification"},
                ],
            )
            return posted(observed, "/commands", "resume_verification")["input"]
        elif checkpoint == "resuming":
            self.phase(
                "resuming-original-work",
                [
                    *work(),
                    contains("Current step"),
                    {"do": "absent", "name": "Resume verification"},
                ],
            )
        elif checkpoint == "achieved":
            self.phase(
                "achieved-ask",
                [
                    open_url(self.ask_url),
                    contains("Goal achieved"),
                    {
                        "do": "first-offered",
                        "choices": [{"name": "View work"}, {"name": "Open work"}],
                    },
                    {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                ],
            )
            self.phase(
                "achieved-work-mobile",
                [
                    *work(),
                    contains("Goal achieved"),
                    contains("Verified result"),
                    contains("Work history"),
                ],
            )
            self.phase(
                "independent-readback",
                [
                    {"do": "size", "width": 1440, "height": 900},
                    {"do": "click", "text": "How this was verified"},
                    click("Open independent readback"),
                    contains("native_verification"),
                    contains(exact_comment),
                ],
            )
            self.phase(
                "achieved-goal",
                [
                    open_url(self.goal_url),
                    contains("What was achieved"),
                    {"do": "goal-achievement-layout"},
                    {"do": "size", "width": 375, "height": 812},
                    {"do": "goal-achievement-layout"},
                    {"do": "size", "width": 1440, "height": 900},
                ],
            )
            self.phase(
                "achieved-home",
                [open_url("/"), contains("Your priorities"), {"do": "home-attention-cleared"}],
            )
            self.phase(
                "cold-original-work",
                [
                    *work(),
                    contains("Verified result"),
                    {"do": "reload"},
                    contains("Goal achieved"),
                    contains("Verified result"),
                ],
            )
        else:
            raise ValueError("Unsupported checkpoint " + checkpoint)

    def cold(self, *, goal_id, thread_id, assignment_id, latest_turn, title, exact_text):
        assert (str(goal_id), str(thread_id), str(assignment_id), str(latest_turn)) == (
            self.goal_id,
            self.thread,
            self.assignment,
            self.conversation,
        )
        prior = self.sessions.copy()
        self.sign_in()
        assert self.sessions == prior
        self.phase(
            "after-restart-home",
            [open_url("/"), contains("Your priorities"), {"do": "home-attention-cleared"}],
        )
        self.phase(
            "after-restart-goal",
            [
                open_url(self.goal_url),
                contains("What was achieved"),
                {"do": "goal-achievement-layout"},
            ],
        )
        self.phase(
            "after-restart-thread",
            [open_url(self.ask_url), contains("Goal achieved"), contains("15.5 metric tonnes")],
        )
        self.phase(
            "after-restart-work",
            [
                open_url(self.work_url),
                contains("Goal achieved"),
                contains("Verified result"),
                {"do": "identity", "params": {"view": "work", "work": self.assignment}},
                {"do": "click", "text": "How this was verified"},
                click("Open independent readback"),
                contains(exact_text),
            ],
        )
        assert not self.draft_conflicts, (
            "Single-tab private writing conflict",
            self.draft_conflicts,
        )
