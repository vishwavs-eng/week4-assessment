"""Generate the SAMPLE product manual used by the RAG assistant (Task 4).

No product manual was provided with this assignment, so this script creates a
sample manual for a fictional software product, "TaskFlow Pro". Replace
``examples/product_manual.pdf`` with the provided manual when one is available
(or point MANUAL_PATH at it); the RAG code reads whatever PDF is configured.

Run:  python examples/make_manual_pdf.py
"""
from pathlib import Path

import pymupdf

OUTPUT_PATH = Path(__file__).resolve().parent / "product_manual.pdf"

# Each entry becomes one page: (heading, [paragraph, ...]).
PAGES = [
    (
        "TaskFlow Pro - Getting Started and System Requirements",
        [
            "Welcome to TaskFlow Pro, a project management application for small "
            "and medium sized teams. After you sign up, the setup wizard asks "
            "for your workspace name, your team size and your time zone, and it "
            "creates your first workspace automatically. Most teams finish the "
            "setup wizard in about 15 minutes. Your workspace address follows "
            "the pattern yourteam.taskflowpro.example, and every member signs "
            "in at that same address with their own email and password.",
            "System requirements: TaskFlow Pro runs in a web browser and needs "
            "Windows 11 or macOS 13 Ventura or later. Your computer should have "
            "at least 8 GB of RAM and 2 GB of free disk space. Supported "
            "browsers are Google Chrome version 120 or later, Microsoft Edge "
            "version 120 or later, and Mozilla Firefox version 121 or later. A "
            "stable internet connection of at least 10 Mbps is recommended for "
            "file uploads and real-time board updates.",
            "To invite your team, open Settings, choose Members, and enter the "
            "email addresses of the people you want to add. Invitation emails "
            "expire after 7 days, and you can resend an invitation from the "
            "same Members page. New members choose their own password when "
            "they accept the invitation, so you never need to share passwords "
            "with your team. The first person who creates the workspace "
            "becomes its Owner automatically.",
        ],
    ),
    (
        "Creating Projects",
        [
            "To create a project, click the New Project button at the top of "
            "the dashboard. Give the project a name of up to 80 characters and "
            "choose a project code of 3 to 10 uppercase letters, for example "
            "WEB or MKT. The project code appears in every task ID, so a task "
            "in the WEB project might be numbered WEB-104. Project names can be "
            "changed later, but the project code cannot be changed after the "
            "first task is created.",
            "When creating a project you can start from one of four templates: "
            "Blank, Kanban, Sprint, or Marketing Campaign. The Kanban template "
            "creates the columns To Do, In Progress, Review and Done. The "
            "Sprint template adds a two-week sprint board with story points. "
            "The Marketing Campaign template includes columns for Draft, "
            "Design, Approval and Published, plus a content calendar view.",
            "Inside a project, click Add Task to create a task with a title, an "
            "assignee, a due date and a priority of Low, Medium, High or "
            "Urgent. Tasks can have subtasks, attachments of up to 25 MB each, "
            "and comments with @mentions. When a project is finished, an Admin "
            "or the Owner can archive it from Project Settings; archived "
            "projects become read-only and no longer count towards your plan "
            "limit. Archived projects can be restored at any time.",
        ],
    ),
    (
        "User Roles and Permissions",
        [
            "TaskFlow Pro has four user roles: Owner, Admin, Member and Viewer. "
            "Every workspace has exactly one Owner. Only the Owner can delete "
            "the workspace, transfer ownership to another person, or change "
            "the billing plan. The Owner also has every permission that an "
            "Admin has. Ownership can only be transferred to an existing Admin "
            "of the same workspace.",
            "Admins can invite and remove members, create and archive projects, "
            "change project settings and manage integrations. Admins cannot "
            "delete the workspace and cannot change the billing plan. Members "
            "can create, edit and complete tasks, comment on tasks, and upload "
            "attachments, but Members cannot invite new people or change "
            "project settings. Viewers have read-only access: a Viewer can see "
            "boards and tasks and can add comments, but a Viewer cannot create "
            "or edit tasks.",
            "To change a person's role, the Owner or an Admin opens Settings, "
            "chooses Members, and selects the new role next to the person's "
            "name. Role changes take effect immediately, and the person does "
            "not need to sign in again. If you remove a member, their tasks "
            "stay in the project and become unassigned, and their comments "
            "remain visible with the label Former Member.",
        ],
    ),
    (
        "Notifications",
        [
            "TaskFlow Pro sends instant notifications when someone @mentions "
            "you in a comment, assigns a task to you, or changes the due date "
            "of a task you follow. Instant notifications appear in the bell "
            "menu inside the app and can also be delivered by email or mobile "
            "push, depending on your notification settings. You are never "
            "notified about changes you make yourself.",
            "The daily email digest is sent at 8:00 AM in your local time zone "
            "and summarises tasks due today, overdue tasks, and new comments "
            "on tasks you follow. A due date reminder is sent 24 hours before "
            "a task is due, and a second reminder is sent 1 hour before the "
            "deadline for Urgent tasks only. You can turn the daily digest off "
            "in Settings under Notifications.",
            "If a project is too noisy, open the project menu and choose Mute "
            "Project to silence its notifications for 7 days; mentions of your "
            "name still come through while a project is muted. Do Not Disturb "
            "mode pauses all push notifications between 10 PM and 7 AM local "
            "time. Notification settings are personal and do not affect other "
            "members of your workspace.",
        ],
    ),
    (
        "Integrations",
        [
            "TaskFlow Pro integrates with Slack, GitHub, Google Drive, "
            "Microsoft Teams and Zapier. To connect an integration, an Admin "
            "opens Settings, chooses Integrations, and authorises the external "
            "service. The Slack integration posts a message to a chosen Slack "
            "channel whenever a task is completed or marked Urgent. The Google "
            "Drive integration lets you attach Drive files to tasks without "
            "uploading copies.",
            "The GitHub integration links commits and pull requests to tasks "
            "when the commit message contains a task ID such as WEB-104. GitHub "
            "data syncs every 5 minutes, so a new pull request appears on the "
            "task within about five minutes. Closing a pull request can "
            "automatically move the linked task to the Review column if you "
            "enable that option in the integration settings.",
            "Developers can use the TaskFlow Pro REST API with a personal "
            "access token created in Settings under API Tokens. The API rate "
            "limit is 1000 requests per hour per workspace. Webhooks notify "
            "your server when tasks are created, completed or deleted, and a "
            "failed webhook delivery is retried 3 times with increasing delays "
            "before it is marked as failed in the webhook log.",
        ],
    ),
    (
        "Billing Plans",
        [
            "TaskFlow Pro has four billing plans. The Starter plan is free for "
            "up to 5 users and includes 3 active projects and 100 MB of file "
            "storage. The Pro plan costs $12 per user per month when billed "
            "annually, or $15 per user per month when billed monthly, and "
            "includes unlimited projects and 100 GB of storage. The Business "
            "plan costs $24 per user per month billed annually and adds guest "
            "users, advanced permissions and priority support. The Enterprise "
            "plan has custom pricing with single sign-on and a dedicated "
            "account manager.",
            "Every paid plan starts with a 14-day free trial and no credit "
            "card is required to begin the trial. When the trial ends without "
            "a payment method, the workspace moves to the free Starter plan "
            "and extra projects become read-only until you upgrade. You can "
            "cancel a paid plan at any time, and the plan stays active until "
            "the end of the current billing period.",
            "We accept Visa, Mastercard and American Express cards. Invoices "
            "are emailed to the workspace Owner and can also be downloaded as "
            "PDF files from Settings under Billing. If you cancel within 30 "
            "days of your first payment, you can request a full refund by "
            "contacting support. Changing from monthly to annual billing "
            "applies a credit for the unused part of the current month.",
        ],
    ),
    (
        "Keyboard Shortcuts",
        [
            "Keyboard shortcuts help you move around TaskFlow Pro without the "
            "mouse. Press Ctrl+K (Cmd+K on a Mac) to open the command palette "
            "and search for projects, tasks and people from anywhere in the "
            "app. Press Ctrl+N to create a new task, and Ctrl+Shift+P to "
            "create a new project. Press Ctrl+/ to see the full list of "
            "keyboard shortcuts on screen.",
            "On a board, use the arrow keys to move between task cards and "
            "press Enter to open the selected task. Press E to edit the open "
            "task, A to change its assignee, and D to change its due date. "
            "Pressing G then D goes to the dashboard, and pressing G then B "
            "goes to the current board. Press Esc to close any dialog without "
            "saving.",
            "Shortcuts are disabled while you are typing in a text field, "
            "except for Ctrl+K and Esc, which always work. If a shortcut "
            "conflicts with your browser or operating system, the browser "
            "shortcut wins; for example, Ctrl+N may open a new browser window "
            "in some browsers, in which case use the New Task button instead. "
            "Keyboard shortcuts cannot be customised in the current version.",
        ],
    ),
    (
        "Troubleshooting",
        [
            "If you see error TF-401, your sign-in session has expired; sign "
            "in again to continue. Error TF-503 means the sync service is "
            "temporarily unavailable, and your changes are saved locally and "
            "sync automatically when the service returns. If a board looks "
            "out of date, refresh the page first, then check the status banner "
            "at the top of the dashboard for known incidents.",
            "If you forget your password, use the Forgot Password link on the "
            "sign-in page. The password reset link sent by email expires after "
            "60 minutes, and requesting a new link cancels the previous one. "
            "After 5 failed sign-in attempts, your account is locked for 15 "
            "minutes to protect it from guessing attacks. If you use single "
            "sign-on, password resets are handled by your identity provider "
            "instead.",
            "File uploads fail when a file is larger than 25 MB or when the "
            "file type is blocked for security reasons, such as .exe or .bat "
            "files. If notifications stop arriving, check that the daily "
            "digest is enabled, that the project is not muted, and that "
            "TaskFlow Pro emails are not in your spam folder. Clearing your "
            "browser cache fixes most problems where buttons stop responding "
            "after an update.",
        ],
    ),
    (
        "Data Export, Backup and Support",
        [
            "You can export your data at any time. From Settings under Data, "
            "choose Export Workspace to download all projects and tasks as a "
            "CSV file or a JSON file. A single project can be exported from "
            "Project Settings. Exports of large workspaces are prepared in the "
            "background and a download link is emailed to you, usually within "
            "10 minutes. Export files do not include attachments; attachments "
            "are downloaded separately as a ZIP archive.",
            "TaskFlow Pro backs up every workspace automatically once a day. "
            "Daily backups are retained for 30 days, so the Owner can ask "
            "support to restore the workspace to any day within the last "
            "30 days. Restoring a backup replaces the current workspace data, "
            "so support always confirms with the Owner before starting a "
            "restore. Deleted tasks are kept in the trash for 30 days and can "
            "be restored by an Admin during that period.",
            "Support hours are Monday to Friday, 9 AM to 6 PM IST, excluding "
            "public holidays. You can reach the support team by email at "
            "support@taskflowpro.example or through the live chat inside the "
            "app during support hours. Email requests receive a first "
            "response within 1 business day. Business and Enterprise plans "
            "include priority support with a first response within 4 working "
            "hours.",
        ],
    ),
]


def build_manual(output_path: Path = OUTPUT_PATH) -> Path:
    """Write the sample manual PDF and return its path."""
    doc = pymupdf.open()
    for page_number, (heading, paragraphs) in enumerate(PAGES, start=1):
        page = doc.new_page(width=595, height=842)  # A4
        page.insert_textbox(
            pymupdf.Rect(56, 48, 539, 110), heading,
            fontsize=17, fontname="hebo",
        )
        y = 120
        for paragraph in paragraphs:
            rect = pymupdf.Rect(56, y, 539, 760)
            # insert_textbox returns unused height; shrink the next block.
            unused = page.insert_textbox(rect, paragraph, fontsize=11.5,
                                         fontname="helv", lineheight=1.35)
            used = (760 - y) - unused
            y += used + 16
        page.insert_textbox(
            pymupdf.Rect(56, 790, 539, 820),
            f"TaskFlow Pro Sample Manual - page {page_number}",
            fontsize=9, fontname="heit",
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    doc.close()
    return output_path


if __name__ == "__main__":
    path = build_manual()
    print(f"Wrote {path}")
